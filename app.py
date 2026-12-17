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
from sentinel.sample_data import DEMO_INCIDENTS

load_dotenv()

BASE_URL = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.ai").strip()
BANK_ID = os.getenv("HINDSIGHT_BANK_ID", "sentinel").strip()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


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
    with st.expander(f"Memory {index} · {memory_type}", expanded=(index == 1)):
        st.write(memory_text)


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
      --fluent-violet: #6264A7;
      --fluent-violet-hover: #53558F;
      --fluent-canvas: #F5F5F5;
      --fluent-surface: #FFFFFF;
      --fluent-surface-2: #FAFAFA;
      --fluent-text: #292929;
      --fluent-muted: #666666;
      --fluent-border: #E1E1E1;
      --fluent-coral: #C04B3E;
      --fluent-amber: #A66A14;
      --fluent-green: #357A52;
    }
    body {
      font-family: "Segoe UI Variable", "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif;
    }
    /* Let Streamlit's Material icon elements keep their own icon font. */
    .stMarkdown, .stText, .stCaption, label, input, textarea, button {
      font-family: "Segoe UI Variable", "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .stApp, [data-testid="stAppViewContainer"] {
      background: var(--fluent-canvas) !important;
      color: var(--fluent-text) !important;
    }
    [data-testid="stHeader"] {
      background: rgba(245,245,245,.92) !important;
    }
    [data-testid="stSidebar"] {
      background: #F0F0F0 !important;
      border-right: 1px solid var(--fluent-border);
      /* Keep the existing smooth collapse timing. */
      transition:
        width 620ms cubic-bezier(.22, 1, .36, 1),
        min-width 620ms cubic-bezier(.22, 1, .36, 1),
        max-width 620ms cubic-bezier(.22, 1, .36, 1);
      will-change: width;
    }
    /* Streamlit slides the sidebar with transform. Ease only the opening
       state more gently; the collapsed state keeps the original timing. */
    [data-testid="stSidebar"][data-collapsed="false"] {
      transition:
        transform 760ms cubic-bezier(.16, 1, .3, 1),
        width 620ms cubic-bezier(.22, 1, .36, 1),
        min-width 620ms cubic-bezier(.22, 1, .36, 1),
        max-width 620ms cubic-bezier(.22, 1, .36, 1);
      will-change: transform, width;
    }
    [data-testid="stSidebar"] > div {
      transition: opacity 260ms ease-out;
    }
    [data-testid="stSidebarCollapsedControl"] {
      transition:
        opacity 220ms ease-out,
        transform 420ms cubic-bezier(.22, 1, .36, 1);
    }
    @media (prefers-reduced-motion: reduce) {
      [data-testid="stSidebar"],
      [data-testid="stSidebar"] > div,
      [data-testid="stSidebarCollapsedControl"] {
        transition: none !important;
      }
    }
    [data-testid="stSidebar"] {
      color: var(--fluent-text);
    }
    .block-container {
      max-width: 1380px;
      padding-top: 1.45rem;
      padding-bottom: 3rem;
    }
    .hero {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 24px;
      padding: 1.45rem 1.7rem;
      background: var(--fluent-surface);
      border: 1px solid var(--fluent-border);
      border-radius: 12px;
      margin-bottom: 1.15rem;
      box-shadow: 0 2px 5px rgba(0,0,0,.035);
    }
    .hero-copy { min-width: 0; }
    .eyebrow {
      text-transform: uppercase;
      letter-spacing: .13em;
      font-size: .69rem;
      color: var(--fluent-violet) !important;
      font-weight: 700;
    }
    .hero h1 {
      margin: .28rem 0 .2rem 0;
      font-size: 2.15rem;
      line-height: 1.2;
      font-weight: 650;
      letter-spacing: -.025em;
      color: var(--fluent-text) !important;
    }
    .hero p {
      margin: 0;
      color: var(--fluent-muted) !important;
      font-size: .98rem;
    }
    .hero-mark {
      display: flex;
      flex: 0 0 78px;
      height: 78px;
      align-items: center;
      justify-content: center;
      border-radius: 18px;
      color: #FFFFFF;
      font-size: 2rem;
      font-weight: 700;
      background: linear-gradient(145deg, #7779B8, #56588E);
      box-shadow: 0 3px 8px rgba(98,100,167,.18);
    }
    div[data-testid="stMetric"] {
      background: var(--fluent-surface);
      border: 1px solid var(--fluent-border);
      border-radius: 10px;
      padding: 13px 16px;
      box-shadow: 0 1px 3px rgba(0,0,0,.025);
    }
    div[data-testid="stMetric"] label {
      color: var(--fluent-muted) !important;
      font-size: .8rem;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
      color: var(--fluent-text) !important;
      font-weight: 650;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] > div {
      border-color: var(--fluent-border) !important;
      border-radius: 12px !important;
      background: var(--fluent-surface) !important;
    }
    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div,
    div[data-baseweb="textarea"] textarea {
      background: #FFFFFF !important;
      color: var(--fluent-text) !important;
      border: 1px solid #D1D1D1 !important;
      border-radius: 6px !important;
    }
    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within,
    div[data-baseweb="textarea"] textarea:focus {
      border: 2px solid var(--fluent-violet) !important;
      box-shadow: none !important;
    }
    div[data-baseweb="input"] input,
    div[data-baseweb="textarea"] textarea {
      color: var(--fluent-text) !important;
    }
    div.stButton > button,
    div.stFormSubmitButton > button {
      border-radius: 6px !important;
      min-height: 2.55rem;
      font-weight: 600 !important;
      border: 1px solid #D1D1D1 !important;
      transition: background .12s ease, border-color .12s ease;
    }
    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button[kind="primary"] {
      background: var(--fluent-violet) !important;
      color: #FFFFFF !important;
      border-color: var(--fluent-violet) !important;
    }
    div.stButton > button[kind="primary"]:hover,
    div.stFormSubmitButton > button[kind="primary"]:hover {
      background: var(--fluent-violet-hover) !important;
      border-color: var(--fluent-violet-hover) !important;
    }
    div.stButton > button[kind="secondary"] {
      background: #FFFFFF !important;
      color: var(--fluent-text) !important;
    }
    div.stButton > button[kind="secondary"]:hover {
      background: #F3F3F3 !important;
      border-color: #B7B7B7 !important;
    }
    div[data-testid="stTabs"] button {
      font-weight: 600 !important;
      color: #555555 !important;
    }
    div[data-testid="stTabs"] button[aria-selected="true"] {
      color: var(--fluent-violet) !important;
    }
    div[data-testid="stTabs"] button[aria-selected="true"] p {
      color: var(--fluent-violet) !important;
    }
    [data-testid="stAlert"] {
      border-radius: 8px !important;
    }
    [data-testid="stExpander"] {
      background: #FFFFFF;
      border: 1px solid var(--fluent-border);
      border-radius: 8px;
    }
    [data-testid="stCaptionContainer"] p {
      color: var(--fluent-muted) !important;
    }
    h1, h2, h3, h4, p, label, span, li {
      color: var(--fluent-text);
    }
    hr { border-color: var(--fluent-border) !important; }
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
      <div class="eyebrow">Operational memory · Incident response</div>
      <h1>Sentinel</h1>
      <p>Every incident leaves evidence. Sentinel helps your team put that experience to work.</p>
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
        st.markdown("### Initialise Sentinel's incident knowledge")
        st.write(
            "Load four fictional postmortems into your Hindsight bank. They cover database "
            "pool exhaustion, upstream payment rate limiting, cache stampedes and queue poison messages."
        )
        already_seeded = st.session_state.get("demo_seeded_this_session", False) or (memory_total is not None and memory_total > 0)
        seed_col, seed_note = st.columns([1, 2], vertical_alignment="center")
        with seed_col:
            seed_clicked = st.button(
                "Retain demo incident history",
                type="secondary",
                disabled=already_seeded,
                use_container_width=True,
            )
        with seed_note:
            st.caption(
                "Synthetic data only. A non-empty bank is protected from repeat seeding; use a fresh bank ID to initialise a new demo dataset."
            )
        if seed_clicked:
            try:
                with st.spinner("Retaining incident postmortems in Hindsight…"):
                    retained = run_async(
                        _retain_demo_incidents, api_key, BASE_URL, BANK_ID
                    )
                st.session_state["demo_seeded_this_session"] = True
                st.success(f"{retained} synthetic incident postmortems retained in Hindsight.")
                st.rerun()
            except Exception as exc:
                st.error(
                    f"Incident retention failed: {exc}. Check the Hindsight bank before retrying "
                    "to avoid duplicate memories if the request partially completed."
                )

    st.write("")

analysis_tab, resolution_tab, architecture_tab = st.tabs(
    ["🔎 Investigate", "🧠 Record verified resolution", "⚙️ Architecture"]
)

with analysis_tab:
    st.markdown("### Open an incident")
    st.caption("Describe the incident. The local reasoning model chooses what to retrieve from persistent operational memory, then evaluates the evidence.")
    with st.form("incident_form"):
        top_a, top_b, top_c = st.columns([1.5, 1, 1])
        with top_a:
            service = st.text_input("Affected service", value="checkout-api")
        with top_b:
            severity = st.selectbox("Severity", ["SEV-1", "SEV-2", "SEV-3", "SEV-4"], index=1)
        with top_c:
            incident_reference = st.text_input("Incident reference (optional)", value="INC-2026-001")
        symptoms = st.text_area(
            "Symptoms and observed evidence",
            value=(
                "Checkout requests are returning HTTP 502/503. Database connection acquisition "
                "is timing out shortly after the latest deployment."
            ),
            height=135,
        )
        recent_changes = st.text_input(
            "Recent changes (optional)",
            value="Release 2.8.4 deployed 15 minutes before the errors began",
        )
        submitted = st.form_submit_button(
            "Launch Sentinel investigation",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        if not connected:
            st.error("Hindsight is not connected.")
        elif not service.strip() or not symptoms.strip():
            st.error("Affected service and symptoms are required.")
        else:
            incident = {
                "service": service.strip(),
                "severity": severity,
                "symptoms": symptoms.strip(),
                "recent_changes": recent_changes.strip() or "Not provided",
                "incident_reference": incident_reference.strip() or "Not provided",
            }
            if not ollama_ready:
                st.error(ollama_error or "Ollama is not ready. Start Ollama and install the configured model.")
            else:
                try:
                    with st.status("Sentinel is investigating with its local reasoning model and Hindsight memory…", expanded=True) as status:
                        result = run_async(
                            run_investigation_agent,
                            api_key,
                            BASE_URL,
                            BANK_ID,
                            OLLAMA_BASE_URL,
                            OLLAMA_MODEL,
                            incident,
                        )
                        status.update(
                            label=(
                                f"Investigation complete — {len(result.get('memories', []))} recalled "
                                f"memory result(s), {len(result.get('trace', []))} agent tool call(s)"
                            ),
                            state="complete",
                        )
                    st.session_state["last_incident"] = incident
                    st.session_state["last_investigation"] = result
                except Exception as exc:
                    st.error(f"Investigation failed: {exc}")

    investigation = st.session_state.get("last_investigation")
    if investigation:
        st.divider()
        st.markdown("### Sentinel investigation")
        st.caption(f"Local reasoning model: {investigation.get('model', OLLAMA_MODEL)}")

        trace = investigation.get("trace", [])
        if trace:
            with st.expander(f"Agent activity · {len(trace)} tool call(s)", expanded=True):
                for step, item in enumerate(trace, start=1):
                    st.markdown(f"**{step}. {item.get('tool', 'Memory operation')}**")
                    if item.get("reason"):
                        st.caption(item["reason"])
                    st.write(item.get("query", ""))
                    st.caption(f"Results: {item.get('result_count', 0)}")

        memories = investigation.get("memories", [])
        answer = investigation.get("answer", "")
        evidence_col, analysis_col = st.columns([0.95, 1.25], gap="large")
        with evidence_col:
            st.markdown("#### Retrieved memory evidence")
            if memories:
                unique_memories = []
                seen = set()
                for memory in memories:
                    key = (memory.get("id"), memory.get("text"))
                    if key not in seen:
                        seen.add(key)
                        unique_memories.append(memory)
                st.success(f"Hindsight Recall returned {len(unique_memories)} unique memory result(s).")
                for index, memory in enumerate(unique_memories, start=1):
                    show_memory_item(memory, index)
            else:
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
    st.markdown("### Add verified operational knowledge")
    st.caption("Only record a root cause after responders have confirmed it.")
    last = st.session_state.get("last_incident", {})
    with st.form("resolution_form"):
        resolved_service = st.text_input("Affected service", value=last.get("service", ""))
        incident_id = st.text_input(
            "Incident ID",
            value=last.get("incident_reference", "")
            if last.get("incident_reference", "") != "Not provided"
            else f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}",
        )
        incident_symptoms = st.text_area(
            "Observed symptoms",
            value=last.get("symptoms", ""),
            height=80,
        )
        root_cause = st.text_area("Verified root cause", height=90)
        resolution = st.text_area("Resolution performed", height=90)
        validation = st.text_area("How was recovery verified?", height=70)
        prevention = st.text_area("Prevention / follow-up", height=70)
        verified = st.checkbox("I confirm this root cause and resolution have been verified by the response team.")
        save = st.form_submit_button(
            "Retain verified resolution in Hindsight",
            type="primary",
            use_container_width=True,
        )
    if save:
        required = (resolved_service, incident_id, incident_symptoms, root_cause, resolution, validation)
        if not connected:
            st.error("Hindsight is not connected.")
        elif not all(item.strip() for item in required):
            st.error("Complete the service, incident ID, symptoms, root cause, resolution and verification fields.")
        elif not verified:
            st.error("Please confirm that the root cause and resolution are verified before retaining them.")
        else:
            narrative = (
                f"Resolved production incident {incident_id} affecting {resolved_service}. "
                f"Symptoms: {incident_symptoms}. Verified root cause: {root_cause}. "
                f"Resolution performed: {resolution}. Recovery verification: {validation}. "
                f"Prevention and follow-up: {prevention or 'Not documented'}."
            )
            try:
                run_async(
                    _retain_resolution,
                    api_key,
                    BASE_URL,
                    BANK_ID,
                    narrative,
                    {
                        "incident_id": incident_id,
                        "service": resolved_service,
                        "status": "resolved",
                        "source": "sentinel_verified_resolution",
                    },
                )
                st.success(f"{incident_id} retained successfully in Hindsight.")
                st.session_state.pop("last_investigation", None)
                st.rerun()
            except Exception as exc:
                st.error(f"Resolution retention failed: {exc}")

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

        **Learn** — once responders verify a fix, Sentinel retains the resolution so future
        investigations can use that operational experience.
        """
    )
    st.code(
        "Incident report → Local Ollama reasoning agent → selects memory searches\n"
        "                         └→ Hindsight Recall → Retrieved precedents\n"
        "Local model compares evidence → incident brief for human responders\n"
        "Verified postmortem ───────→ Hindsight Retain → Operational memory",
        language="text",
    )
    st.info(
        "Prototype boundary: no live monitoring, paging, ticketing or deployment integrations. "
        "No remediation commands are executed. Demo postmortems are synthetic."
    )

st.divider()
st.caption("SENTINEL · Incident response with operational memory · Prototype")
