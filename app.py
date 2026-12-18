from __future__ import annotations

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import streamlit as st
from dotenv import load_dotenv
from hindsight_client import Hindsight
from ollama import AsyncClient

from sentinel.agent import DEFAULT_MODEL, run_investigation_agent
from sentinel.prompts import format_incident
from sentinel.sample_data import ADDITIONAL_DEMO_INCIDENTS, DEMO_INCIDENTS
from sentinel.integrations.github import GitHubIntegrationError, GitHubRepositoryClient
from sentinel.software_catalog import (
    get_product_service_mapping,
    load_products,
    save_product,
    suggest_product_name,
    validate_product_service_selection,
)
from sentinel.report_generator import generate_incident_report
from sentinel.memory import ensure_investigation_document_id

load_dotenv()

BASE_URL = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.ai").strip()
BANK_ID = os.getenv("HINDSIGHT_BANK_ID", "sentinel").strip()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()

SEVERITY_LABELS = {
    "SEV-1": "Critical — the application is unavailable for most people",
    "SEV-2": "High — an important feature is broken for many people",
    "SEV-3": "Moderate — some people or features are affected",
    "SEV-4": "Low — a minor issue; most work can continue",
}


def value_of(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def run_async(async_function, *args, **kwargs):
    """Run one SDK coroutine safely from Streamlit's synchronous script thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(async_function(*args, **kwargs))

    # If the caller already has an event loop, use a separate thread and loop.
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(asyncio.run, async_function(*args, **kwargs))
        return future.result()


async def _probe_hindsight(api_key: str, base_url: str, bank_id: str) -> int | None:
    client = Hindsight(base_url=base_url, api_key=api_key, timeout=60.0)
    try:
        result = await client.alist_memories(bank_id=bank_id, limit=1, offset=0)
        total = value_of(result, "total", None)
        if total is not None:
            return int(total)
        items = value_of(result, "items", []) or []
        return len(items)
    finally:
        await client.aclose()


async def _probe_ollama(base_url: str, model: str) -> tuple[bool, list[str]]:
    client = AsyncClient(host=base_url, timeout=5.0)
    try:
        result = await client.list()
        models = list(value_of(result, "models", []) or [])
        names = []
        for item in models:
            name = value_of(item, "model", None) or value_of(item, "name", None)
            if name:
                names.append(str(name))
        return model in names, names
    finally:
        await client.close()


async def _retain_demo_incidents(api_key: str, base_url: str, bank_id: str) -> int:
    client = Hindsight(base_url=base_url, api_key=api_key, timeout=90.0)
    retained = 0
    try:
        for incident in DEMO_INCIDENTS:
            await client.aretain(
                bank_id=bank_id,
                content=format_incident(incident),
                context=(
                    "Synthetic, resolved production incident postmortem for the Sentinel "
                    "prototype. Includes verified fictional root cause, resolution, prevention "
                    "and diagnostic runbook guidance."
                ),
                metadata={
                    "incident_id": incident["incident_id"],
                    "service": incident["service"],
                    "severity": incident["severity"],
                    "status": "resolved",
                    "source": "sentinel_synthetic_demo",
                },
            )
            retained += 1
    finally:
        await client.aclose()
    return retained


async def _retain_additional_demo_incidents(api_key: str, base_url: str, bank_id: str) -> int:
    """Add the expanded fictional sample set using stable, replaceable document IDs."""
    client = Hindsight(base_url=base_url, api_key=api_key, timeout=90.0)
    retained = 0
    try:
        for incident in ADDITIONAL_DEMO_INCIDENTS:
            incident_id = str(incident["incident_id"])
            await client.aretain(
                bank_id=bank_id,
                content=format_incident(incident),
                context=(
                    "Fictional Sentinel demonstration postmortem. The initial description is "
                    "written in everyday language, while the confirmed cause, resolution and "
                    "diagnostic checks preserve the technical detail of the synthetic example."
                ),
                document_id=f"sentinel-demo-v2-{incident_id.lower()}",
                metadata={
                    "incident_id": incident_id,
                    "service": incident["service"],
                    "severity": incident["severity"],
                    "status": "resolved",
                    "source": "sentinel_synthetic_demo_v2",
                },
                tags=["sentinel:synthetic-demo", "sentinel:synthetic-demo:v2", f"sentinel:incident:{incident_id.lower()}"],
                update_mode="replace",
            )
            retained += 1
    finally:
        await client.aclose()
    return retained


async def _retain_investigation(
    api_key: str,
    base_url: str,
    bank_id: str,
    document_id: str,
    narrative: str,
    metadata: dict[str, str],
) -> None:
    """Retain an investigated incident as provisional, explicitly unverified memory."""
    client = Hindsight(base_url=base_url, api_key=api_key, timeout=90.0)
    try:
        await client.aretain(
            bank_id=bank_id,
            content=narrative,
            context=(
                "Sentinel incident investigation record. This captures responder observations, "
                "AI analysis and historical evidence for future recall. The active incident's "
                "root cause and resolution are NOT verified unless explicitly stated otherwise."
            ),
            document_id=document_id,
            update_mode="replace",
            metadata=metadata,
        )
    finally:
        await client.aclose()


async def _retain_resolution(
    api_key: str,
    base_url: str,
    bank_id: str,
    narrative: str,
    metadata: dict[str, str],
) -> None:
    client = Hindsight(base_url=base_url, api_key=api_key, timeout=90.0)
    try:
        await client.aretain(
            bank_id=bank_id,
            content=narrative,
            context=(
                "Human-verified incident postmortem submitted through Sentinel. "
                "This is operational experience for future incident investigations."
            ),
            metadata=metadata,
        )
    finally:
        await client.aclose()


def show_memory_item(memory: Any, index: int) -> None:
    memory_type = value_of(memory, "type", "memory")
    memory_text = value_of(memory, "text", str(memory))
    memory_id = value_of(memory, "id", None)
    memory_label = f"Memory {index} · {memory_type}"
    if memory_id:
        memory_label += f" · {str(memory_id)[:12]}"
    with st.expander(memory_label, expanded=(index == 1)):
        st.write(memory_text)
        matched_queries = value_of(memory, "matched_queries", []) or []
        if matched_queries:
            st.caption("Retrieved by: " + " · ".join(matched_queries))


st.set_page_config(
    page_title="Sentinel | Incident Operations",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root {
      color-scheme: dark;
      --canvas: #0B1020;
      --surface: rgba(25, 33, 52, .60);
      --surface-strong: rgba(31, 41, 63, .78);
      --surface-hover: rgba(67, 82, 115, .54);
      --text: #F4F7FC;
      --muted: #AAB6CA;
      --border: rgba(207, 220, 255, .16);
      --border-highlight: rgba(238, 244, 255, .28);
      --accent: #AAB9FF;
      --accent-strong: #8297FF;
      --green: #8DE0C5;
      --amber: #F4CB83;
      --red: #FFA49F;
      --glass-shadow: 0 18px 48px rgba(0, 0, 0, .22);
    }
    /* Native Apple system typography: SF Pro on macOS and iOS. */
    html, body, .stApp, [data-testid="stAppViewContainer"],
    [data-testid="stSidebar"],
    .stMarkdown, .stMarkdown p, .stMarkdown li,
    .stText, .stCaption, label,
    input, textarea, select, button,
    [data-baseweb="input"], [data-baseweb="select"],
    [data-testid="stMetric"], [data-testid="stAlert"],
    [data-testid="stExpander"] {
      font-family: -apple-system, BlinkMacSystemFont,
        "SF Pro Text", "SF Pro Display", "Helvetica Neue", sans-serif !important;
      font-synthesis: none;
      font-kerning: normal;
      -webkit-font-smoothing: antialiased;
      text-rendering: optimizeLegibility;
    }
    /* Keep Streamlit's icon glyphs on their original icon fonts. */
    [data-testid="stIconMaterial"],
    .material-icons, .material-symbols-rounded,
    [data-testid="stSidebar"] [data-testid="stIconMaterial"] {
      font-family: "Material Symbols Rounded", "Material Icons" !important;
      -webkit-font-smoothing: auto;
    }
    h1, h2, h3, h4, h5, h6 {
      font-family: -apple-system, BlinkMacSystemFont,
        "SF Pro Display", "SF Pro Text", "Helvetica Neue", sans-serif !important;
      letter-spacing: -.035em;
      font-synthesis: none;
      -webkit-font-smoothing: antialiased;
    }
    .stApp, [data-testid="stAppViewContainer"] {
      color: var(--text) !important;
      background:
        radial-gradient(ellipse at 8% 4%, rgba(91, 107, 255, .20), transparent 34%),
        radial-gradient(ellipse at 92% 10%, rgba(73, 190, 194, .12), transparent 28%),
        radial-gradient(ellipse at 50% 100%, rgba(69, 91, 153, .13), transparent 42%),
        linear-gradient(145deg, #0A1020 0%, #10192B 52%, #0B1220 100%) !important;
    }
    [data-testid="stHeader"] {
      background: rgba(10, 16, 31, .38) !important;
      backdrop-filter: blur(24px) saturate(160%);
      -webkit-backdrop-filter: blur(24px) saturate(160%);
      border-bottom: 1px solid rgba(255, 255, 255, .06);
    }
    [data-testid="stSidebar"] {
      background: rgba(15, 22, 37, .72) !important;
      backdrop-filter: blur(30px) saturate(170%);
      -webkit-backdrop-filter: blur(30px) saturate(170%);
      border-right: 1px solid var(--border);
      color: var(--text) !important;
      transition:
        transform 620ms cubic-bezier(.22, 1, .36, 1),
        width 620ms cubic-bezier(.22, 1, .36, 1),
        min-width 620ms cubic-bezier(.22, 1, .36, 1),
        max-width 620ms cubic-bezier(.22, 1, .36, 1);
      will-change: transform, width;
    }
    [data-testid="stSidebar"] > div {
      background: transparent !important;
      transition: opacity 260ms ease-out;
    }
    [data-testid="stSidebar"] h2 {
      font-size: 1.22rem;
      letter-spacing: -.035em;
      color: var(--text) !important;
    }
    [data-testid="stSidebar"] hr {
      border-color: var(--border) !important;
    }
    [data-testid="stSidebarCollapsedControl"] {
      transition: opacity 220ms ease-out, transform 420ms cubic-bezier(.22, 1, .36, 1);
    }
    @media (prefers-reduced-motion: reduce) {
      [data-testid="stSidebar"],
      [data-testid="stSidebar"] > div,
      [data-testid="stSidebarCollapsedControl"] {
        transition: none !important;
      }
    }
    .block-container {
      max-width: 1440px;
      padding-top: 1.55rem;
      padding-bottom: 3.5rem;
    }
    .hero {
      position: relative;
      isolation: isolate;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 24px;
      overflow: hidden;
      padding: 1.8rem 2rem;
      background:
        linear-gradient(118deg, rgba(83, 102, 157, .28), rgba(38, 52, 80, .46) 48%, rgba(36, 72, 91, .28)),
        rgba(28, 38, 59, .42);
      border: 1px solid var(--border-highlight);
      border-radius: 26px;
      margin-bottom: 1.35rem;
      box-shadow: var(--glass-shadow), inset 0 1px 0 rgba(255, 255, 255, .18);
      backdrop-filter: blur(30px) saturate(165%);
      -webkit-backdrop-filter: blur(30px) saturate(165%);
    }
    .hero::before {
      content: "";
      position: absolute;
      z-index: -1;
      width: 360px;
      height: 220px;
      right: 5%;
      top: -145px;
      border-radius: 50%;
      background: rgba(176, 197, 255, .18);
      filter: blur(52px);
      pointer-events: none;
    }
    .hero-copy { min-width: 0; }
    .eyebrow {
      text-transform: uppercase;
      letter-spacing: .16em;
      font-size: .68rem;
      color: var(--accent) !important;
      font-weight: 700;
    }
    .hero h1 {
      margin: .32rem 0 .22rem;
      font-size: clamp(2.35rem, 4vw, 3.15rem);
      line-height: 1.04;
      font-weight: 690;
      letter-spacing: -.065em;
      color: var(--text) !important;
    }
    .hero p {
      margin: 0;
      max-width: 660px;
      color: #C0CBDE !important;
      font-size: 1rem;
      line-height: 1.55;
    }
    .hero-mark {
      display: flex;
      flex: 0 0 68px;
      height: 68px;
      align-items: center;
      justify-content: center;
      border-radius: 21px;
      color: #FFFFFF;
      font-size: 1.8rem;
      font-weight: 720;
      letter-spacing: -.06em;
      background: linear-gradient(145deg, rgba(157, 174, 255, .96), rgba(84, 111, 218, .92) 58%, rgba(79, 184, 190, .88));
      border: 1px solid rgba(255, 255, 255, .42);
      box-shadow: 0 12px 32px rgba(89, 112, 220, .30), inset 0 1px 0 rgba(255, 255, 255, .55);
    }
    div[data-testid="stMetric"] {
      background: linear-gradient(145deg, rgba(48, 61, 88, .58), rgba(25, 34, 52, .56)) !important;
      border: 1px solid var(--border) !important;
      border-radius: 19px !important;
      padding: 15px 17px !important;
      box-shadow: 0 12px 30px rgba(0, 0, 0, .12), inset 0 1px 0 rgba(255, 255, 255, .08);
      backdrop-filter: blur(22px) saturate(150%);
      -webkit-backdrop-filter: blur(22px) saturate(150%);
    }
    div[data-testid="stMetric"] label,
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] {
      color: var(--muted) !important;
      font-size: .78rem !important;
      letter-spacing: .015em;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
      color: var(--text) !important;
      font-weight: 680;
      letter-spacing: -.035em;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] > div {
      border-color: var(--border) !important;
      border-radius: 20px !important;
      background: linear-gradient(145deg, rgba(42, 54, 79, .56), rgba(22, 31, 49, .60)) !important;
      box-shadow: 0 12px 34px rgba(0, 0, 0, .12), inset 0 1px 0 rgba(255, 255, 255, .08);
      backdrop-filter: blur(24px) saturate(150%);
      -webkit-backdrop-filter: blur(24px) saturate(150%);
    }
    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div,
    div[data-baseweb="textarea"] textarea {
      background: rgba(10, 16, 29, .48) !important;
      color: var(--text) !important;
      border: 1px solid rgba(204, 218, 255, .18) !important;
      border-radius: 13px !important;
      box-shadow: inset 0 1px 2px rgba(0, 0, 0, .12);
    }
    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within,
    div[data-baseweb="textarea"] textarea:focus {
      border: 1px solid rgba(157, 177, 255, .78) !important;
      box-shadow: 0 0 0 3px rgba(126, 151, 255, .16) !important;
    }
    div[data-baseweb="input"] input,
    div[data-baseweb="textarea"] textarea,
    div[data-baseweb="select"] input {
      color: var(--text) !important;
      caret-color: var(--accent);
    }
    div[data-baseweb="input"] input::placeholder,
    div[data-baseweb="textarea"] textarea::placeholder {
      color: #8290A8 !important;
    }
    div[data-baseweb="select"] svg {
      fill: #AAB9D4 !important;
    }
    div.stButton > button,
    div.stFormSubmitButton > button {
      border-radius: 13px !important;
      min-height: 2.65rem;
      padding: .45rem 1.05rem !important;
      font-weight: 620 !important;
      border: 1px solid rgba(216, 227, 255, .20) !important;
      color: var(--text) !important;
      background: rgba(55, 68, 96, .52) !important;
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, .09);
      transition: transform .18s ease, background .18s ease, border-color .18s ease, box-shadow .18s ease;
    }
    div.stButton > button:hover,
    div.stFormSubmitButton > button:hover {
      transform: translateY(-1px);
      background: rgba(78, 94, 129, .66) !important;
      border-color: rgba(220, 231, 255, .34) !important;
      box-shadow: 0 8px 22px rgba(0, 0, 0, .16), inset 0 1px 0 rgba(255, 255, 255, .13);
    }
    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button[kind="primary"] {
      background: linear-gradient(135deg, #8298FF, #647FE9 58%, #5B9EA8) !important;
      color: #FFFFFF !important;
      border-color: rgba(202, 215, 255, .42) !important;
      box-shadow: 0 8px 22px rgba(91, 119, 226, .24), inset 0 1px 0 rgba(255, 255, 255, .34);
    }
    div.stButton > button[kind="primary"]:hover,
    div.stFormSubmitButton > button[kind="primary"]:hover {
      background: linear-gradient(135deg, #94A7FF, #718AF0 58%, #68ACB6) !important;
      box-shadow: 0 11px 28px rgba(91, 119, 226, .34), inset 0 1px 0 rgba(255, 255, 255, .40);
    }
    div.stButton > button:disabled,
    div.stFormSubmitButton > button:disabled {
      opacity: .48 !important;
      transform: none !important;
    }
    div[data-testid="stTabs"] [role="tablist"] {
      gap: .35rem;
      padding: .38rem;
      border: 1px solid var(--border);
      border-radius: 17px;
      background: rgba(21, 29, 46, .58);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, .07);
      backdrop-filter: blur(24px) saturate(150%);
      -webkit-backdrop-filter: blur(24px) saturate(150%);
    }
    div[data-testid="stTabs"] button[role="tab"] {
      border-radius: 12px !important;
      color: var(--muted) !important;
      font-weight: 600 !important;
      padding: .56rem .9rem !important;
      transition: background .18s ease, color .18s ease;
    }
    div[data-testid="stTabs"] button[aria-selected="true"] {
      color: #F5F7FF !important;
      background: rgba(138, 157, 226, .20) !important;
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, .14), 0 3px 12px rgba(0, 0, 0, .12);
    }
    div[data-testid="stTabs"] button[aria-selected="true"] p {
      color: #F5F7FF !important;
    }
    div[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
      background: transparent !important;
    }
    [data-testid="stAlert"] {
      border-radius: 15px !important;
      border: 1px solid var(--border) !important;
      background: rgba(39, 51, 75, .58) !important;
      color: var(--text) !important;
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
    }
    [data-testid="stExpander"] {
      background: rgba(30, 40, 61, .52) !important;
      border: 1px solid var(--border) !important;
      border-radius: 15px !important;
      overflow: hidden;
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
    }
    [data-testid="stExpander"] summary {
      color: var(--text) !important;
    }
    [data-testid="stCaptionContainer"] p,
    .stCaption, small {
      color: var(--muted) !important;
    }
    .stMarkdown, .stMarkdown p, .stMarkdown li,
    .stText, label, h1, h2, h3, h4, h5, p, li {
      color: var(--text);
    }
    .stMarkdown a {
      color: #B8C6FF !important;
      text-decoration-color: rgba(184, 198, 255, .48);
    }
    [data-testid="stCodeBlock"] pre,
    .stCode, pre {
      background: rgba(8, 13, 25, .72) !important;
      color: #DCE6FA !important;
      border: 1px solid rgba(200, 216, 255, .14) !important;
      border-radius: 13px !important;
    }
    [data-testid="stDataFrame"], [data-testid="stTable"] {
      border: 1px solid var(--border);
      border-radius: 14px;
      overflow: hidden;
    }
    hr {
      border-color: var(--border) !important;
    }
    /* Contrast pass: Streamlit/BaseWeb elements need explicit dark surfaces. */
    [data-testid="stAlert"],
    [data-testid="stAlert"] > div,
    [data-testid="stAlert"] [data-testid="stMarkdownContainer"] {
      background: rgba(39, 53, 79, .72) !important;
      color: #EEF3FF !important;
      border-color: rgba(205, 220, 255, .20) !important;
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, .07);
    }
    [data-testid="stAlert"] * {
      color: #EEF3FF !important;
    }
    [data-testid="stAlert"] svg {
      fill: #B9C8FF !important;
    }
    [data-testid="stTextInput"] [data-baseweb="input"] > div,
    [data-testid="stNumberInput"] [data-baseweb="input"] > div,
    [data-testid="stDateInput"] [data-baseweb="input"] > div,
    [data-testid="stTimeInput"] [data-baseweb="input"] > div,
    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div {
      background: rgba(8, 15, 29, .76) !important;
      background-color: rgba(8, 15, 29, .76) !important;
      border: 1px solid rgba(201, 216, 255, .22) !important;
      border-radius: 13px !important;
      box-shadow: inset 0 1px 2px rgba(0, 0, 0, .18) !important;
    }
    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input,
    [data-testid="stDateInput"] input,
    [data-testid="stTimeInput"] input,
    [data-testid="stTextArea"] textarea,
    div[data-baseweb="input"] input,
    div[data-baseweb="textarea"] textarea,
    div[data-baseweb="select"] input {
      background: transparent !important;
      background-color: transparent !important;
      color: #F4F7FF !important;
      -webkit-text-fill-color: #F4F7FF !important;
      caret-color: #B7C5FF !important;
    }
    [data-testid="stTextArea"] textarea,
    div[data-baseweb="textarea"] textarea {
      background: rgba(8, 15, 29, .76) !important;
      background-color: rgba(8, 15, 29, .76) !important;
      border: 1px solid rgba(201, 216, 255, .22) !important;
      border-radius: 13px !important;
    }
    [data-testid="stTextInput"] input::placeholder,
    [data-testid="stTextArea"] textarea::placeholder,
    div[data-baseweb="input"] input::placeholder,
    div[data-baseweb="textarea"] textarea::placeholder {
      color: #8E9DB7 !important;
      -webkit-text-fill-color: #8E9DB7 !important;
      opacity: 1 !important;
    }
    [data-testid="stTextInput"] [data-baseweb="input"] > div:focus-within,
    [data-testid="stNumberInput"] [data-baseweb="input"] > div:focus-within,
    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within {
      border-color: rgba(164, 184, 255, .84) !important;
      box-shadow: 0 0 0 3px rgba(126, 151, 255, .18) !important;
    }
    [data-baseweb="popover"],
    [data-baseweb="menu"],
    [role="listbox"] {
      background: rgba(22, 31, 49, .96) !important;
      color: #F4F7FF !important;
      border: 1px solid rgba(205, 220, 255, .20) !important;
      backdrop-filter: blur(24px) saturate(160%);
      -webkit-backdrop-filter: blur(24px) saturate(160%);
    }
    [role="option"] {
      color: #EAF0FF !important;
      background: transparent !important;
    }
    [role="option"]:hover,
    [role="option"][aria-selected="true"] {
      background: rgba(132, 153, 234, .22) !important;
      color: #FFFFFF !important;
    }
    [data-testid="stCheckbox"] label,
    [data-testid="stRadio"] label {
      color: #E7EDFB !important;
    }
    [data-testid="stCheckbox"] svg,
    [data-testid="stRadio"] svg {
      color: #B6C4FF !important;
      fill: #B6C4FF !important;
    }
    @media (max-width: 768px) {
      .hero { padding: 1.35rem 1.25rem; border-radius: 20px; }
      .hero-mark { flex-basis: 54px; height: 54px; border-radius: 17px; }
      .block-container { padding-left: 1rem; padding-right: 1rem; }
      div[data-testid="stTabs"] [role="tablist"] { overflow-x: auto; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { transition-duration: .01ms !important; }
    }

    /* High-contrast text inputs: use a light field with dark, readable text.
       Target the native input itself because BaseWeb may paint its own white surface. */
    [data-testid="stTextInput"] [data-baseweb="input"],
    [data-testid="stTextInput"] [data-baseweb="input"] > div,
    [data-testid="stTextInput"] input,
    [data-testid="stTextInput"] input:focus,
    [data-testid="stTextInput"] input:hover {
      background: #FFFFFF !important;
      background-color: #FFFFFF !important;
      color: #202A3A !important;
      -webkit-text-fill-color: #202A3A !important;
      caret-color: #344D86 !important;
      opacity: 1 !important;
      border-radius: 10px !important;
    }
    [data-testid="stTextInput"] input::placeholder {
      color: #68758A !important;
      -webkit-text-fill-color: #68758A !important;
      opacity: 1 !important;
    }
    [data-testid="stTextInput"] [data-baseweb="input"] > div {
      border: 1px solid rgba(201, 216, 255, .55) !important;
      box-shadow: none !important;
    }
    [data-testid="stTextInput"] [data-baseweb="input"] > div:focus-within {
      border-color: #647FE9 !important;
      box-shadow: 0 0 0 3px rgba(100, 127, 233, .20) !important;
    }

    /* Download buttons use a separate Streamlit component from regular buttons. */
    [data-testid="stDownloadButton"] button {
      min-height: 2.65rem !important;
      border-radius: 13px !important;
      border: 1px solid rgba(202, 215, 255, .48) !important;
      background: linear-gradient(135deg, #8298FF, #647FE9 58%, #5B9EA8) !important;
      color: #FFFFFF !important;
      -webkit-text-fill-color: #FFFFFF !important;
      opacity: 1 !important;
      box-shadow: 0 8px 22px rgba(91, 119, 226, .28), inset 0 1px 0 rgba(255, 255, 255, .34) !important;
    }
    [data-testid="stDownloadButton"] button *,
    [data-testid="stDownloadButton"] button p,
    [data-testid="stDownloadButton"] button span {
      color: #FFFFFF !important;
      -webkit-text-fill-color: #FFFFFF !important;
      opacity: 1 !important;
    }
    [data-testid="stDownloadButton"] button:hover {
      background: linear-gradient(135deg, #94A7FF, #718AF0 58%, #68ACB6) !important;
      transform: translateY(-1px);
      box-shadow: 0 11px 28px rgba(91, 119, 226, .36), inset 0 1px 0 rgba(255, 255, 255, .40) !important;
    }

    /* Sentinel Trace brand theme — warm cream, royal blue and charcoal. */
    :root {
      color-scheme: light !important;
      --canvas: #FDF9F4;
      --surface: #FFFCF8;
      --surface-strong: #F7F2EB;
      --surface-hover: #EEF2FA;
      --text: #17191D;
      --muted: #706B65;
      --border: #E7E0D7;
      --border-highlight: rgba(36, 86, 184, .20);
      --accent: #2456B8;
      --accent-strong: #1D489B;
      --green: #27734F;
      --amber: #94600F;
      --red: #B33E36;
      --glass-shadow: 0 14px 36px rgba(40, 35, 28, .07);
    }

    html, body, .stApp, [data-testid="stAppViewContainer"] {
      background: #FDF9F4 !important;
      color: #17191D !important;
    }
    .stApp, [data-testid="stAppViewContainer"] {
      background:
        radial-gradient(ellipse at 5% 0%, rgba(36, 86, 184, .045), transparent 34%),
        linear-gradient(180deg, #FDF9F4 0%, #FAF6F0 100%) !important;
    }
    [data-testid="stHeader"] {
      background: rgba(253, 249, 244, .88) !important;
      border-bottom: 1px solid #E7E0D7 !important;
      box-shadow: none !important;
      backdrop-filter: blur(18px) saturate(120%);
      -webkit-backdrop-filter: blur(18px) saturate(120%);
    }
    [data-testid="stSidebar"] {
      background: #F6F1EA !important;
      color: #17191D !important;
      border-right: 1px solid #E7E0D7 !important;
      box-shadow: none !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
    }
    [data-testid="stSidebar"] > div {
      background: transparent !important;
    }
    [data-testid="stSidebar"] *,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] li {
      color: #292B30 !important;
    }
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
    [data-testid="stSidebar"] .stCaption {
      color: #706B65 !important;
    }
    [data-testid="stSidebar"] hr,
    hr {
      border-color: #E7E0D7 !important;
    }

    .hero {
      background: #F8F4EE !important;
      border: 1px solid #E5DED4 !important;
      box-shadow: 0 12px 30px rgba(40, 35, 28, .06) !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
    }
    .hero::before { display: none !important; }
    .eyebrow { color: #2456B8 !important; }
    .hero h1 { color: #17191D !important; }
    .hero p { color: #706B65 !important; }
    .hero-mark {
      background: #EAF0FA !important;
      color: #2456B8 !important;
      border: 1px solid rgba(36, 86, 184, .16) !important;
      box-shadow: none !important;
    }

    div[data-testid="stMetric"],
    div[data-testid="stVerticalBlockBorderWrapper"] > div {
      background: #FFFCF8 !important;
      border: 1px solid #E7E0D7 !important;
      color: #17191D !important;
      box-shadow: 0 8px 22px rgba(40, 35, 28, .045) !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
    }
    div[data-testid="stMetric"] label,
    div[data-testid="stMetric"] [data-testid="stMetricLabel"] {
      color: #706B65 !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
      color: #17191D !important;
    }

    .stMarkdown, .stMarkdown p, .stMarkdown li,
    .stText, label, h1, h2, h3, h4, h5, h6, p, li,
    [data-testid="stMarkdownContainer"] {
      color: #292B30;
    }
    [data-testid="stCaptionContainer"] p,
    .stCaption, small {
      color: #706B65 !important;
    }
    .stMarkdown a {
      color: #2456B8 !important;
      text-decoration-color: rgba(36, 86, 184, .36) !important;
    }

    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div,
    div[data-baseweb="textarea"] textarea,
    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input,
    [data-testid="stDateInput"] input,
    [data-testid="stTimeInput"] input,
    [data-testid="stTextArea"] textarea {
      background: #FFFFFF !important;
      background-color: #FFFFFF !important;
      color: #20242B !important;
      -webkit-text-fill-color: #20242B !important;
      border: 1px solid #DCD5CB !important;
      border-radius: 11px !important;
      box-shadow: none !important;
      caret-color: #2456B8 !important;
    }
    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within,
    div[data-baseweb="textarea"] textarea:focus,
    [data-testid="stTextInput"] [data-baseweb="input"] > div:focus-within {
      border-color: #2456B8 !important;
      box-shadow: 0 0 0 3px rgba(36, 86, 184, .12) !important;
    }
    div[data-baseweb="input"] input::placeholder,
    div[data-baseweb="textarea"] textarea::placeholder,
    [data-testid="stTextInput"] input::placeholder,
    [data-testid="stTextArea"] textarea::placeholder {
      color: #89837B !important;
      -webkit-text-fill-color: #89837B !important;
      opacity: 1 !important;
    }
    div[data-baseweb="select"] svg { fill: #625E58 !important; }

    div.stButton > button,
    div.stFormSubmitButton > button,
    [data-testid="stDownloadButton"] button {
      background: #F0EBE4 !important;
      color: #25282E !important;
      -webkit-text-fill-color: #25282E !important;
      border: 1px solid #DED7CD !important;
      border-radius: 12px !important;
      box-shadow: none !important;
      font-weight: 620 !important;
    }
    div.stButton > button:hover,
    div.stFormSubmitButton > button:hover,
    [data-testid="stDownloadButton"] button:hover {
      background: #E9E2D8 !important;
      border-color: #CFC5B8 !important;
      transform: translateY(-1px);
      box-shadow: 0 5px 14px rgba(40, 35, 28, .07) !important;
    }
    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button[kind="primary"],
    [data-testid="stDownloadButton"] button {
      background: #2456B8 !important;
      color: #FFFFFF !important;
      -webkit-text-fill-color: #FFFFFF !important;
      border: 1px solid #2456B8 !important;
      box-shadow: 0 5px 13px rgba(36, 86, 184, .16) !important;
    }
    div.stButton > button[kind="primary"] *,
    div.stFormSubmitButton > button[kind="primary"] *,
    [data-testid="stDownloadButton"] button * {
      color: #FFFFFF !important;
      -webkit-text-fill-color: #FFFFFF !important;
    }
    div.stButton > button[kind="primary"]:hover,
    div.stFormSubmitButton > button[kind="primary"]:hover,
    [data-testid="stDownloadButton"] button:hover {
      background: #1D489B !important;
      border-color: #1D489B !important;
    }
    div.stButton > button:disabled,
    div.stFormSubmitButton > button:disabled {
      opacity: .48 !important;
      transform: none !important;
    }

    div[data-testid="stTabs"] [role="tablist"] {
      background: #F5F0E9 !important;
      border: 1px solid #E7E0D7 !important;
      box-shadow: none !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
    }
    div[data-testid="stTabs"] button[role="tab"] {
      color: #706B65 !important;
    }
    div[data-testid="stTabs"] button[aria-selected="true"],
    div[data-testid="stTabs"] button[aria-selected="true"] p {
      color: #1D489B !important;
      background: #E7EDF8 !important;
      box-shadow: inset 0 -2px 0 #2456B8 !important;
    }

    [data-testid="stAlert"] {
      background: #F1F4FA !important;
      color: #292B30 !important;
      border: 1px solid #DCE4F2 !important;
      box-shadow: none !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
    }
    [data-testid="stAlert"] *,
    [data-testid="stAlert"] [data-testid="stMarkdownContainer"] {
      background: transparent !important;
      color: #292B30 !important;
    }
    [data-testid="stAlert"] svg { fill: #2456B8 !important; }
    [data-testid="stExpander"] {
      background: #FFFCF8 !important;
      border: 1px solid #E7E0D7 !important;
      border-radius: 14px !important;
      box-shadow: none !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
    }
    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] summary * {
      color: #292B30 !important;
    }
    [data-baseweb="popover"], [data-baseweb="menu"], [role="listbox"] {
      background: #FFFCF8 !important;
      color: #292B30 !important;
      border: 1px solid #DED7CD !important;
      box-shadow: 0 10px 26px rgba(40, 35, 28, .10) !important;
    }
    [role="option"] { color: #292B30 !important; background: transparent !important; }
    [role="option"]:hover, [role="option"][aria-selected="true"] {
      background: #EAF0FA !important;
      color: #1D489B !important;
    }
    [data-testid="stCheckbox"] label,
    [data-testid="stRadio"] label { color: #292B30 !important; }
    [data-testid="stCheckbox"] svg,
    [data-testid="stRadio"] svg { color: #2456B8 !important; fill: #2456B8 !important; }

    [data-testid="stCodeBlock"] pre, .stCode, pre {
      background: #F1EEE8 !important;
      color: #292B30 !important;
      border: 1px solid #E2DBD1 !important;
      border-radius: 12px !important;
    }
    [data-testid="stDataFrame"], [data-testid="stTable"] {
      border: 1px solid #E7E0D7 !important;
      border-radius: 12px !important;
      overflow: hidden;
    }
    [data-testid="stProgressBar"] > div > div {
      background: #2456B8 !important;
    }
    [data-testid="stSpinner"] { color: #2456B8 !important; }
    

    /* Remove inherited inset highlight rules that render as stray horizontal lines. */
    [data-testid="stAlert"],
    [data-testid="stAlert"] > div,
    [data-testid="stAlert"] [data-testid="stMarkdownContainer"],
    [data-testid="stAlert"] * {
      box-shadow: none !important;
    }
    [data-testid="stAlert"] hr,
    [data-testid="stAlert"] [role="separator"] {
      display: none !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

api_key = os.getenv("HINDSIGHT_API_KEY", "").strip()
connection_error: str | None = None
memory_total: int | None = None

if not api_key:
    connection_error = "HINDSIGHT_API_KEY is missing. Add it to your local .env file."
else:
    try:
        # Use an async probe because the SDK's aiohttp operations must execute
        # inside an active asyncio task. This also verifies the bank and API key.
        memory_total = run_async(_probe_hindsight, api_key, BASE_URL, BANK_ID)
    except Exception as exc:
        connection_error = f"Hindsight connection failed: {exc}"

connected = connection_error is None
ollama_ready = False
ollama_error: str | None = None
try:
    ollama_ready, installed_models = run_async(_probe_ollama, OLLAMA_BASE_URL, OLLAMA_MODEL)
    if not ollama_ready:
        ollama_error = (
            f"Ollama is running, but {OLLAMA_MODEL} is not installed. "
            f"Run: ollama pull {OLLAMA_MODEL}"
        )
except Exception as exc:
    installed_models = []
    ollama_error = (
        f"Cannot reach Ollama at {OLLAMA_BASE_URL}. Open the Ollama app and make sure its local "
        f"service is running. Details: {exc}"
    )

with st.sidebar:
    st.markdown("## 🛡️ Sentinel")
    st.caption("Incident operations · Operational memory")
    if connected:
        st.success("Hindsight memory connected")
    else:
        st.error("Hindsight disconnected")
        st.caption(connection_error)
    if ollama_ready:
        st.success("Ollama local model ready")
    else:
        st.warning("Ollama model unavailable")
        st.caption(ollama_error)
    if GITHUB_TOKEN:
        st.success("GitHub read-only integration configured")
    else:
        st.caption("Public GitHub repository inspection available")
    st.divider()
    st.markdown("**Memory bank**")
    st.code(BANK_ID, language=None)
    st.caption(BASE_URL)
    st.markdown("**Reasoning model**")
    st.code(OLLAMA_MODEL, language=None)
    if memory_total is not None:
        st.metric("Stored memories", memory_total)
    st.divider()
    st.markdown("**Investigation cycle**")
    st.markdown(
        "1. **Reason** about the incident\n"
        "2. **Recall** relevant precedents\n"
        "3. **Reflect** when synthesis helps\n"
        "4. **Retain** verified resolutions"
    )
    st.divider()
    st.caption("Decision support only · No automated remediation")

st.markdown(
    """
    <div class="hero">
      <div class="hero-copy">
        <div class="eyebrow">Operational memory · Incident response</div>
        <h1>Sentinel</h1>
        <p>Every incident leaves evidence. Sentinel helps your team put that experience to work.</p>
      </div>
      <div class="hero-mark" aria-hidden="true">S</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not connected:
    st.error(connection_error)
    st.info(
        "Check HINDSIGHT_API_KEY, HINDSIGHT_BASE_URL and HINDSIGHT_BANK_ID in your local .env file. "
        "Never commit .env or share the API key."
    )

k1, k2, k3 = st.columns(3)
k1.metric("Memory engine", "Hindsight" if connected else "Unavailable")
k2.metric("Memory bank", BANK_ID)
k3.metric("Memory records", memory_total if memory_total is not None else "—")

if connected:
    with st.container(border=True):
        st.markdown("### Sample incident history")
        st.write(
            "Sentinel uses fictional past incidents to demonstrate how it learns from previous problems. "
            "The starter set contains four examples. You can add eight more written in everyday language."
        )
        already_seeded = st.session_state.get("demo_seeded_this_session", False) or (
            memory_total is not None and memory_total > 0
        )
        seed_col, seed_note = st.columns([1, 2], vertical_alignment="center")
        with seed_col:
            seed_clicked = st.button(
                "Load 4 starter examples",
                type="secondary",
                disabled=already_seeded,
                use_container_width=True,
            )
        with seed_note:
            st.caption(
                "Use this only for a new, empty memory bank. Your existing memories are left untouched."
            )
        if seed_clicked:
            try:
                with st.spinner("Adding the starter examples to Sentinel's memory…"):
                    retained = run_async(_retain_demo_incidents, api_key, BASE_URL, BANK_ID)
                st.session_state["demo_seeded_this_session"] = True
                st.success(f"Added {retained} fictional starter examples.")
                st.rerun()
            except Exception as exc:
                st.error(
                    f"Could not add the starter examples: {exc}. Check the memory bank before retrying."
                )

        more_col, more_note = st.columns([1, 2], vertical_alignment="center")
        with more_col:
            more_clicked = st.button(
                "Add 8 more examples",
                type="primary",
                disabled=st.session_state.get("demo_v2_seeded_this_session", False),
                use_container_width=True,
            )
        with more_note:
            st.caption(
                "These examples describe problems in everyday language. Re-running this action "
                "updates the same sample records rather than creating new copies."
            )
        if more_clicked:
            try:
                with st.spinner("Adding eight more fictional incident examples…"):
                    retained = run_async(
                        _retain_additional_demo_incidents, api_key, BASE_URL, BANK_ID
                    )
                st.session_state["demo_v2_seeded_this_session"] = True
                st.success(f"Added or refreshed {retained} additional fictional examples.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not add the additional examples: {exc}. You can safely retry.")


software_tab, analysis_tab, resolution_tab, architecture_tab = st.tabs(
    ["🧩 Software connections", "🔎 Investigate", "🧠 Incident knowledge", "⚙️ Architecture"]
)

with software_tab:
    st.markdown("### Connect a company's software")
    st.caption(
        "Add an application once, then keep all its discovered services grouped under that product."
    )
    if not GITHUB_TOKEN:
        st.info(
            "Public GitHub repositories can be inspected without a token. "
            "A read-only token is needed only for private repositories."
        )
    repository_input = st.text_input(
        "GitHub repository (owner/repository)",
        placeholder="company/commerce-platform",
        help="Connect the repository containing this application. Public repositories need no token.",
    )
    discover_clicked = st.button(
        "Discover repository components",
        type="primary",
        disabled=not repository_input.strip(),
    )
    if discover_clicked:
        try:
            with st.spinner("Inspecting repository structure and project manifests…"):
                discovery = GitHubRepositoryClient(GITHUB_TOKEN).discover_repository(repository_input)
            st.session_state["software_discovery"] = discovery
            st.session_state["software_discovery_error"] = None
        except (GitHubIntegrationError, ValueError) as exc:
            st.session_state["software_discovery_error"] = str(exc)
            st.session_state.pop("software_discovery", None)
        except Exception as exc:
            st.session_state["software_discovery_error"] = f"Repository discovery failed: {exc}"
            st.session_state.pop("software_discovery", None)

    if st.session_state.get("software_discovery_error"):
        st.error(st.session_state["software_discovery_error"])

    discovery = st.session_state.get("software_discovery")
    if discovery:
        st.success(
            f"Repository discovered: {discovery['full_name']} · branch {discovery['default_branch']} · "
            f"revision {discovery['commit_sha'][:10]}"
        )
        if discovery.get("description"):
            st.write(discovery["description"])
        if discovery.get("tree_truncated"):
            st.warning("GitHub truncated this repository tree response. Component discovery may be incomplete.")
        components = discovery.get("components", [])
        if components:
            product_name = st.text_input(
                "Product / application name",
                value=suggest_product_name(discovery["full_name"]),
                help="This is the product users will select before choosing an affected service.",
            )
            component_by_path = {item["path"]: item for item in components}
            selected_paths = st.multiselect(
                "Services to include in this product",
                options=list(component_by_path),
                default=list(component_by_path),
                format_func=lambda path: (
                    f"{path} · {component_by_path[path]['role']} · "
                    f"{', '.join(component_by_path[path]['technologies']) or 'stack unknown'}"
                ),
                help="Select the components that belong to this application. You can add more later.",
            )
            if selected_paths:
                st.caption(
                    f"{len(selected_paths)} component(s) selected. Incident service identifiers will use "
                    "the discovered component names; you can rename them in the inventory later."
                )
            if st.button("Add product to inventory", type="primary", disabled=not selected_paths):
                try:
                    selected_services = []
                    for component_path in selected_paths:
                        component = component_by_path[component_path]
                        selected_services.append(
                            {
                                "service_name": component["suggested_service"],
                                "component_path": component["path"],
                                "role": component["role"],
                                "technologies": component["technologies"],
                                "has_tests": component["has_tests"],
                            }
                        )
                    product_id = save_product(
                        product_name,
                        discovery["full_name"],
                        discovery["default_branch"],
                        selected_services,
                    )
                    st.session_state["software_discovery"] = None
                    st.success(f"Added {product_name} to the product inventory with {len(selected_services)} service(s).")
                    st.rerun()
                except (ValueError, RuntimeError) as exc:
                    st.error(str(exc))
        else:
            st.warning(
                "No supported project manifests were found. Sentinel has not guessed any service mappings."
            )

    st.divider()
    st.markdown("### Product inventory")
    try:
        saved_products = load_products()
    except RuntimeError as exc:
        saved_products = {}
        st.error(str(exc))
    if saved_products:
        st.caption(f"{len(saved_products)} connected product(s)")
        for product_id, product in sorted(saved_products.items(), key=lambda item: item[1].get("name", "").casefold()):
            services = product.get("services", {})
            with st.container(border=True):
                header_col, meta_col = st.columns([3, 1])
                with header_col:
                    st.markdown(f"**{product.get('name', product_id)}**")
                    st.caption(product.get("repository", "Repository not recorded"))
                with meta_col:
                    st.metric("Services", len(services))
                if services:
                    for service_name, mapping in sorted(services.items()):
                        st.markdown(
                            f"- **{service_name}** · {mapping.get('component_path', 'path unknown')} · "
                            f"{mapping.get('role', 'application')}"
                        )
                else:
                    st.info("No services have been mapped to this product yet.")
    else:
        st.info("No products connected yet. Discover a repository and add its application to the inventory.")

    st.caption(
        "Product inventory and service mappings are stored locally in .sentinel/products.json. "
        "Older service mappings are automatically grouped under their repository. "
        "Repository access is read-only; source inspection does not execute code or tests."
    )
    st.info(
        "During an investigation, select a product first, then choose one of its services. "
        "Each product keeps its own repository and component mappings."
    )

with analysis_tab:
    st.markdown("### Describe a problem")
    st.caption(
        "Tell Sentinel what people are experiencing. Everyday language is fine; technical details are welcome "
        "but you do not need to know the cause."
    )
    try:
        available_products = load_products()
    except RuntimeError as exc:
        available_products = {}
        st.error(str(exc))

    selected_product_id = None
    selected_product_name = "Not selected"
    service_options = []
    service = ""
    if available_products:
        product_ids = sorted(
            available_products,
            key=lambda product_id: available_products[product_id].get("name", product_id).casefold(),
        )
        selected_product_id = st.selectbox(
            "Which application is affected?",
            product_ids,
            format_func=lambda product_id: available_products[product_id].get("name", product_id),
            key="incident_product",
        )
        selected_product = available_products[selected_product_id]
        selected_product_name = selected_product.get("name", selected_product_id)
        service_options = sorted((selected_product.get("services") or {}).keys())
        if service_options:
            service_choice = st.selectbox(
                "Which service is affected?",
                ["Select a service"] + service_options,
                key=f"incident_service_{selected_product_id}",
                help="Choose the service experiencing the problem. Only services mapped to this application are listed.",
            )
            service = service_choice if service_choice in service_options else ""
        else:
            st.warning(
                f"No services are mapped to {selected_product_name}. Add at least one service "
                "in Software connections before starting an investigation."
            )
    else:
        st.info(
            "No applications are connected yet. Open Software connections, add an application "
            "and map its services before starting an investigation."
        )

    service_selection_error = validate_product_service_selection(
        available_products, selected_product_id, service
    )
    if available_products and service_selection_error and service_options:
        st.caption(service_selection_error)

    with st.form("incident_form"):
        top_b, top_c = st.columns([1, 1])
        with top_b:
            severity = st.selectbox(
                "How serious is the problem?",
                ["SEV-1", "SEV-2", "SEV-3", "SEV-4"],
                index=1,
                format_func=lambda value: SEVERITY_LABELS[value],
                help="Choose the closest description. Sentinel keeps the standard severity level internally.",
            )
        with top_c:
            incident_reference = st.text_input(
                "Ticket or incident number (optional)",
                value="",
                placeholder="e.g. INC-2026-001",
            )
        symptoms = st.text_area(
            "What is happening?",
            value=(
                "Customers can add items to their basket, but checkout sometimes fails when they try to pay. "
                "The problem began shortly after the latest update."
            ),
            height=135,
            help="Describe what a person using the application would notice. You do not need to guess the technical cause.",
        )
        recent_changes = st.text_input(
            "Did anything change shortly before this started? (optional)",
            value="We released an update about 15 minutes before the failures began.",
            placeholder="e.g. We released an update, changed a setting, or connected a new service",
        )
        submitted = st.form_submit_button(
            "Investigate this problem",
            type="primary",
            use_container_width=True,
            disabled=service_selection_error is not None,
        )

    if submitted:
        service_selection_error = validate_product_service_selection(
            available_products, selected_product_id, service
        )
        if service_selection_error:
            st.error(service_selection_error)
        elif not connected:
            st.error("Hindsight is not connected.")
        elif not symptoms.strip():
            st.error("Please describe what is happening before starting the investigation.")
        else:
            incident = {
                "product": selected_product_name,
                "service": service,
                "severity": severity,
                "symptoms": symptoms.strip(),
                "recent_changes": recent_changes.strip() or "Not provided",
                "incident_reference": incident_reference.strip() or "Not provided",
            }
            if not ollama_ready:
                st.error(ollama_error or "Ollama is not ready. Start Ollama and install the configured model.")
            else:
                try:
                    with st.status("Sentinel is reviewing the problem and checking previous incidents…", expanded=True) as status:
                        repository_context = ""
                        repository_inspection = None
                        repository_inspection_error = None
                        service_mapping = get_product_service_mapping(
                            selected_product_id, incident["service"]
                        )
                        if service_mapping:
                            try:
                                status.write(
                                    f"Inspecting mapped source: {service_mapping['repository']}:"
                                    f"{service_mapping['component_path']} (read-only)…"
                                )
                                repository_inspection = GitHubRepositoryClient(
                                    GITHUB_TOKEN
                                ).build_service_context(service_mapping)
                                repository_context = repository_inspection["text"]
                                status.write(
                                    f"Read {len(repository_inspection['files'])} source/project file(s) "
                                    f"from commit {repository_inspection['commit_sha'][:10]}."
                                )
                            except (GitHubIntegrationError, ValueError) as exc:
                                repository_inspection_error = str(exc)
                            except Exception as exc:
                                repository_inspection_error = f"Source inspection failed: {exc}"

                        result = run_async(
                            run_investigation_agent,
                            api_key,
                            BASE_URL,
                            BANK_ID,
                            OLLAMA_BASE_URL,
                            OLLAMA_MODEL,
                            incident,
                            repository_context,
                        )
                        result["repository_inspection"] = (
                            {
                                "repository": repository_inspection["repository"],
                                "branch": repository_inspection["branch"],
                                "commit_sha": repository_inspection["commit_sha"],
                                "files": repository_inspection["files"],
                            }
                            if repository_inspection
                            else None
                        )
                        result["repository_inspection_error"] = repository_inspection_error
                        status.update(
                            label=(
                                f"Investigation complete — {len(result.get('memories', []))} recalled "
                                f"memory result(s), {len(result.get('trace', []))} agent tool call(s)"
                            ),
                            state="complete",
                        )
                    st.session_state["last_incident"] = incident
                    st.session_state["last_investigation"] = result
                    st.session_state.pop("last_investigation_commit", None)
                except Exception as exc:
                    st.error(f"Investigation failed: {exc}")

    investigation = st.session_state.get("last_investigation")
    if investigation:
        st.divider()
        st.markdown("### Investigation findings")

        report_incident = st.session_state.get("last_incident", {})
        try:
            report_pdf = generate_incident_report(report_incident, investigation)
            st.download_button(
                label="Download investigation report (PDF)",
                data=report_pdf,
                file_name="sentinel_incident_report.pdf",
                mime="application/pdf",
                use_container_width=True,
                key="download_sentinel_incident_report",
            )
        except Exception as exc:
            st.error(f"Could not generate the investigation PDF: {exc}")

        commit_status = st.session_state.get("last_investigation_commit")
        if commit_status == "committed":
            st.success("Incident committed to Hindsight as provisional, unverified operational memory.")
        else:
            if st.button(
                "Save this investigation to memory",
                type="primary",
                use_container_width=True,
                key="commit_incident_to_memory",
                disabled=not connected,
            ):
                incident_record = st.session_state.get("last_incident", {})
                recalled = investigation.get("memories", []) or []
                memory_evidence = "\n".join(
                    f"- {item.get('text', '')}" for item in recalled
                ) or "- No historical memories were recalled."
                narrative = (
                    "SENTINEL INCIDENT INVESTIGATION — PROVISIONAL / UNVERIFIED\n\n"
                    f"Incident reference: {incident_record.get('incident_reference', 'Not provided')}\n"
                    f"Product: {incident_record.get('product', 'Not specified')}\n"
                    f"Service: {incident_record.get('service', 'Not specified')}\n"
                    f"Severity: {incident_record.get('severity', 'Not specified')}\n"
                    f"Observed symptoms: {incident_record.get('symptoms', 'Not provided')}\n"
                    f"Recent changes: {incident_record.get('recent_changes', 'Not provided')}\n\n"
                    "Sentinel investigation brief:\n"
                    f"{investigation.get('answer', 'No investigation brief was produced.')}\n\n"
                    "Historical memory evidence recalled during this investigation:\n"
                    f"{memory_evidence}\n\n"
                    "Verification status: UNVERIFIED. This record contains an investigation and "
                    "hypotheses, not a confirmed root cause or proven resolution. Update the "
                    "operational record only after recovery and root cause are verified."
                )
                incident_ref = str(incident_record.get("incident_reference", "Not provided"))
                metadata = {
                    "incident_id": incident_ref,
                    "product": str(incident_record.get("product", "Not specified")),
                    "service": str(incident_record.get("service", "Not specified")),
                    "severity": str(incident_record.get("severity", "Not specified")),
                    "status": "investigated_unverified",
                    "root_cause_status": "unverified",
                    "source": "sentinel_incident_commit",
                    "memory_status": str(investigation.get("memory_status", "unknown")),
                }
                try:
                    # Keep the same ID on this session's investigation so retries
                    # replace its Hindsight document instead of creating duplicates.
                    document_id = ensure_investigation_document_id(investigation)
                    with st.spinner("Saving this investigation for future reference…"):
                        run_async(
                            _retain_investigation,
                            api_key,
                            BASE_URL,
                            BANK_ID,
                            document_id,
                            narrative,
                            metadata,
                        )
                    st.session_state["last_investigation_commit"] = "committed"
                    st.success("Saved. Sentinel can use this investigation as unverified context in future investigations.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not save this investigation: {exc}")

        st.caption(
            "Saving stores this report and the historical evidence for future reference. "
            "It does not mark a suspected cause or fix as confirmed."
        )
        st.caption(f"Local reasoning model: {investigation.get('model', OLLAMA_MODEL)}")
        repository_inspection = investigation.get("repository_inspection")
        if repository_inspection:
            st.success(
                f"Read-only source inspection: {repository_inspection['repository']} "
                f"({repository_inspection['branch']} @ {repository_inspection['commit_sha'][:10]}) · "
                f"{len(repository_inspection['files'])} file(s) supplied to local reasoning."
            )
            with st.expander("Inspected repository files"):
                for source_path in repository_inspection["files"]:
                    st.code(source_path, language=None)
        elif investigation.get("repository_inspection_error"):
            st.warning(
                f"Repository source was not inspected: {investigation['repository_inspection_error']} "
                "The investigation used the incident report and Hindsight memory only."
            )

        trace = investigation.get("trace", [])
        performance = investigation.get("performance", {})
        if performance:
            total_seconds = performance.get("total_ms", 0) / 1000
            model_seconds = performance.get("ollama_total_wall_ms", 0) / 1000
            memory_seconds = performance.get("hindsight_total_ms", 0) / 1000
            perf_cols = st.columns(3)
            perf_cols[0].metric("Investigation time", f"{total_seconds:.1f}s")
            perf_cols[1].metric("Local model time", f"{model_seconds:.1f}s")
            perf_cols[2].metric("Hindsight recall time", f"{memory_seconds:.1f}s")
            with st.expander("Latency breakdown"):
                for call in performance.get("ollama_calls", []):
                    st.caption(
                        f"Ollama · {call.get('phase', 'model call')} · "
                        f"{call.get('wall_ms', 0):.0f} ms"
                        + (
                            f" · {call.get('generated_tokens')} generated tokens"
                            if call.get("generated_tokens") is not None else ""
                        )
                    )
                for item in trace:
                    if item.get("tool") == "search_operational_memory":
                        st.caption(
                            f"Hindsight · {item.get('status', 'unknown')} · "
                            f"{item.get('latency_ms', 0):.0f} ms"
                        )

        if trace:
            with st.expander(f"Agent activity · {len(trace)} tool call(s)", expanded=True):
                for step, item in enumerate(trace, start=1):
                    st.markdown(f"**{step}. {item.get('tool', 'Memory operation')}**")
                    if item.get("reason"):
                        st.caption(item["reason"])
                    if item.get("query"):
                        st.write(item["query"])
                    st.caption(
                        f"Status: {item.get('status', 'completed')} · "
                        f"Results: {item.get('result_count', 0)} · "
                        f"New: {item.get('unique_result_count', item.get('result_count', 0))} · "
                        f"Duplicates: {item.get('duplicate_count', 0)} · "
                        f"Latency: {item.get('latency_ms', 0):.0f} ms"
                    )
                    if item.get("error"):
                        st.warning(item["error"])

        memories = investigation.get("memories", [])
        answer = investigation.get("answer", "")
        evidence_col, analysis_col = st.columns([0.95, 1.25], gap="large")
        with evidence_col:
            st.markdown("#### Retrieved memory evidence")
            memory_status = investigation.get("memory_status", "unknown")
            search_count = investigation.get("memory_search_count", len(trace))
            successful_searches = investigation.get("memory_successful_searches", 0)
            if memory_status == "unavailable":
                st.error(
                    "Hindsight memory could not be searched successfully. "
                    "Treat any generated hypotheses as ungrounded until memory connectivity is restored."
                )
            elif memory_status == "empty":
                st.info(
                    f"Hindsight completed {successful_searches} search(es), but returned no matching memories. "
                    "This is a knowledge gap, not evidence that no prior incident exists."
                )
            elif memory_status == "recalled":
                st.success(
                    f"Recalled {len(memories)} unique memory result(s) across "
                    f"{search_count} search attempt(s)."
                )
            if investigation.get("memory_errors", 0) and memory_status != "unavailable":
                st.warning(
                    f"{investigation['memory_errors']} memory search attempt(s) failed. "
                    "Review the agent activity trace before relying on the recalled evidence."
                )
            if investigation.get("memory_truncated", 0):
                st.caption(
                    f"{investigation['memory_truncated']} additional recalled record(s) were omitted "
                    "to keep the model context bounded."
                )
            if memories:
                for index, memory in enumerate(memories, start=1):
                    show_memory_item(memory, index)
            elif memory_status == "unknown":
                st.info("No historical memory was returned. Sentinel should treat this as a knowledge gap.")

        with analysis_col:
            st.markdown("#### AI-generated incident brief")
            st.markdown(answer)

        reflection = investigation.get("reflection")
        if reflection:
            with st.expander("Hindsight Reflect · Memory synthesis and citations"):
                st.markdown(reflection.get("text", ""))
                based_on = reflection.get("based_on", [])
                mental_models = reflection.get("mental_models", [])
                if based_on:
                    st.markdown("**Source references**")
                    for source in based_on:
                        st.write(source)
                if mental_models:
                    st.markdown("**Mental models**")
                    for mental_model in mental_models:
                        st.write(value_of(mental_model, "text", str(mental_model)))

        st.warning(
            "Human review required. Validate findings against current telemetry and approved runbooks. "
            "Sentinel does not execute commands or perform remediation."
        )

with resolution_tab:
    st.markdown("### Incident knowledge lifecycle")
    st.caption("Incident investigations are committed from the Investigate tab with one click.")
    st.info(
        "Committed investigations are stored as provisional, unverified memories. "
        "A verified root cause and resolution can only be recorded when Sentinel receives "
        "reliable recovery evidence from an authorised source."
    )
    st.markdown(
        """
        **Current prototype boundary**

        - Commit incident: stores the incident report, Sentinel's investigation and recalled historical evidence.
        - Verification: remains explicitly unverified; an AI hypothesis is never promoted to fact.
        - Future automation: connect an incident-management or monitoring system to supply an authorised
          resolution and recovery signal, then Sentinel can promote the record to verified operational knowledge.
        """
    )

with architecture_tab:
    st.markdown("### How Sentinel combines local reasoning and Hindsight memory")
    st.markdown(
        """
        **Retain** — ingest a postmortem or verified resolution. Hindsight processes the narrative
        and stores searchable memories in the Sentinel bank.

        **Reason** — Ollama runs Sentinel's local reasoning model. It interprets the incident,
        chooses semantic memory searches, inspects the results and can request narrower searches.

        **Recall** — each agent search is sent to Hindsight, which retrieves relevant stored
        experience using the meaning and context of the query, not just exact service-name matches.

        **Compare** — the local model evaluates the recalled incidents against the active report,
        explaining similarities, differences and hypotheses that still need current telemetry.

        **Commit** — responders can commit a completed investigation with one click. Sentinel
        retains the incident report, local analysis and recalled evidence as provisional,
        explicitly unverified operational memory. A verified resolution requires a trusted
        recovery signal; the prototype does not infer verification from the model's answer.

        **Discover** — connect a GitHub repository with read-only access. Sentinel inspects project
        manifests, proposes component directories, and waits for an engineer to confirm the mapping
        between an incident service name and its repository path.

        **Inspect** — when an incident names a mapped service, Sentinel fetches a bounded set of
        relevant source and project files from that repository's default branch. The source snapshot
        is supplied to local Ollama only after Hindsight recall is complete. This prototype does not
        execute repository code or tests.
        """
    )
    st.code(
        "Incident report → Local Ollama reasoning agent → selects memory searches\n"
        "                         └→ Hindsight Recall → Retrieved precedents\n"
        "Local model compares evidence → incident brief for human responders\n"
        "Commit incident ──────────→ Hindsight Retain → Provisional memory (unverified)",
        language="text",
    )
    st.info(
        "Prototype boundary: no live monitoring, paging, ticketing or deployment integrations. "
        "No remediation commands are executed. Demo postmortems are synthetic."
    )

st.divider()
st.caption("SENTINEL · Incident response with operational memory · Prototype")