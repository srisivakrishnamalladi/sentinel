from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import streamlit as st
from dotenv import load_dotenv
from hindsight_client import Hindsight

from sentinel.prompts import build_analysis_query, build_recall_query, format_incident
from sentinel.sample_data import DEMO_INCIDENTS

load_dotenv()

BASE_URL = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.ai").strip()
BANK_ID = os.getenv("HINDSIGHT_BANK_ID", "sentinel").strip()


def value_of(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


@st.cache_resource(show_spinner=False)
def connect_hindsight(api_key: str, base_url: str) -> Hindsight:
    return Hindsight(base_url=base_url, api_key=api_key, timeout=60.0)


def ensure_bank(client: Hindsight) -> None:
    """Ensure the configured bank exists; leave an existing bank intact."""
    try:
        client.create_bank(
            bank_id=BANK_ID,
            name="Sentinel",
            background=(
                "Operational memory for production incidents: symptoms, affected services, "
                "dependencies, verified root causes, mitigations, runbooks and prevention."
            ),
            disposition={"skepticism": 4, "literalism": 5},
        )
    except Exception as exc:
        message = str(exc).lower()
        if not any(token in message for token in ("already exists", "409", "conflict")):
            raise


def initialise() -> tuple[Hindsight | None, str | None]:
    api_key = os.getenv("HINDSIGHT_API_KEY", "").strip()
    if not api_key:
        return None, "HINDSIGHT_API_KEY is missing. Add it to your local .env file."
    try:
        client = connect_hindsight(api_key, BASE_URL)
        ensure_bank(client)
        return client, None
    except Exception as exc:
        return None, f"Hindsight connection failed: {exc}"


def memory_count(client: Hindsight) -> int | None:
    try:
        result = client.list_memories(bank_id=BANK_ID, limit=100, offset=0)
        return int(value_of(result, "total", 0))
    except Exception:
        return None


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
    .block-container {max-width: 1380px; padding-top: 1.6rem; padding-bottom: 3rem;}
    .hero {padding: 1.45rem 1.65rem; border: 1px solid rgba(148,163,184,.23);
           border-radius: 18px; margin-bottom: 1.1rem;
           background: linear-gradient(120deg, rgba(30,64,105,.35), rgba(15,23,42,.15));}
    .eyebrow {text-transform: uppercase; letter-spacing: .18em; font-size: .70rem;
              opacity: .72; font-weight: 750;}
    .hero h1 {margin: .35rem 0 .2rem 0; font-size: 2.5rem; font-weight: 800;}
    .hero p {margin: 0; opacity: .82; font-size: 1.02rem;}
    div[data-testid="stMetric"] {border: 1px solid rgba(148,163,184,.19);
        border-radius: 14px; padding: 13px 16px; background: rgba(148,163,184,.045);}
    div.stButton > button[kind="primary"] {font-weight: 700;}
    .small-muted {opacity: .68; font-size: .85rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

client, connection_error = initialise()
count = memory_count(client) if client else None

with st.sidebar:
    st.markdown("## 🛡️ Sentinel")
    st.caption("Incident operations · Operational memory")
    if client:
        st.success("Hindsight connected")
    else:
        st.error("Hindsight disconnected")
        st.caption(connection_error or "Check your local configuration.")
    st.divider()
    st.markdown("**Memory bank**")
    st.code(BANK_ID, language=None)
    st.caption(BASE_URL)
    if count is not None:
        st.metric("Stored memories", count)
    st.divider()
    st.markdown("**Investigation cycle**")
    st.markdown(
        "1. **Retain** verified incident history\n"
        "2. **Recall** relevant precedents\n"
        "3. **Reflect** over evidence\n"
        "4. **Learn** from verified resolutions"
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

if not client:
    st.error(connection_error or "Unable to connect to Hindsight.")
    st.info(
        "Check HINDSIGHT_API_KEY, HINDSIGHT_BASE_URL and HINDSIGHT_BANK_ID in your local .env file. "
        "Never commit .env or share the API key."
    )

k1, k2, k3 = st.columns(3)
k1.metric("Memory engine", "Hindsight" if client else "Unavailable")
k2.metric("Memory bank", BANK_ID)
k3.metric("Memory records", count if count is not None else "—")

if client:
    with st.container(border=True):
        st.markdown("### Initialise Sentinel's incident knowledge")
        st.write(
            "Load four fictional postmortems into your Hindsight bank. They cover database "
            "pool exhaustion, upstream payment rate limiting, cache stampedes and queue poison messages."
        )
        already_seeded = st.session_state.get("demo_seeded_this_session", False)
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
                "Synthetic data only. Run this once for the demo; repeated retention can create duplicates."
            )
        if seed_clicked:
            try:
                progress = st.progress(0, text="Retaining incident postmortems in Hindsight…")
                for index, incident in enumerate(DEMO_INCIDENTS, start=1):
                    client.retain(
                        bank_id=BANK_ID,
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
                    progress.progress(
                        index / len(DEMO_INCIDENTS),
                        text=f"Retained {index} of {len(DEMO_INCIDENTS)} incidents",
                    )
                st.session_state["demo_seeded_this_session"] = True
                progress.empty()
                st.success("Four synthetic postmortems were submitted to Hindsight.")
                st.rerun()
            except Exception as exc:
                st.error(f"Incident retention failed: {exc}")

    st.write("")

analysis_tab, resolution_tab, architecture_tab = st.tabs(
    ["🔎 Investigate", "🧠 Record verified resolution", "⚙️ Architecture"]
)

with analysis_tab:
    st.markdown("### Open an incident")
    st.caption("Describe the current symptoms. Sentinel will search past incidents and build an evidence-led brief.")
    with st.form("incident_form"):
        top_a, top_b, top_c = st.columns([1.5, 1, 1])
        with top_a:
            service = st.text_input("Affected service", placeholder="checkout-api")
        with top_b:
            severity = st.selectbox("Severity", ["SEV-1", "SEV-2", "SEV-3", "SEV-4"], index=1)
        with top_c:
            incident_reference = st.text_input("Incident reference (optional)", placeholder="INC-2026-001")
        symptoms = st.text_area(
            "Symptoms and observed evidence",
            height=135,
            placeholder=(
                "Checkout requests are returning HTTP 502/503. Database connection acquisition "
                "is timing out shortly after the latest deployment."
            ),
        )
        recent_changes = st.text_input(
            "Recent changes (optional)",
            placeholder="Release 2.8.4 deployed 15 minutes before the errors began",
        )
        submitted = st.form_submit_button(
            "Investigate with operational memory",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        if not client:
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
            try:
                with st.status("Step 1/2 · Recalling relevant incident history…", expanded=True) as status:
                    recall_result = client.recall(
                        bank_id=BANK_ID,
                        query=build_recall_query(incident),
                        budget="mid",
                        max_tokens=4096,
                    )
                    memories = list(value_of(recall_result, "results", []) or [])
                    status.update(
                        label=f"Step 1/2 · Recall complete — {len(memories)} memory result(s)",
                        state="complete",
                    )

                with st.status("Step 2/2 · Reflecting over the incident and memory…", expanded=True) as status:
                    reflection = client.reflect(
                        bank_id=BANK_ID,
                        query=build_analysis_query(incident),
                        context=(
                            f"Incident reference: {incident['incident_reference']}\n"
                            f"Service: {incident['service']}\n"
                            f"Severity: {incident['severity']}\n"
                            f"Symptoms: {incident['symptoms']}\n"
                            f"Recent changes: {incident['recent_changes']}\n"
                            "Use historical memories as evidence. Separate what the memories establish "
                            "from hypotheses that require present-day telemetry."
                        ),
                        budget="mid",
                        max_tokens=2200,
                    )
                    status.update(label="Step 2/2 · Reflect complete", state="complete")

                st.session_state["last_incident"] = incident
                st.session_state["last_investigation"] = {
                    "memories": memories,
                    "reflection": reflection,
                }
            except Exception as exc:
                st.error(f"Investigation failed: {exc}")

    investigation = st.session_state.get("last_investigation")
    if investigation:
        st.divider()
        st.markdown("### Investigation brief")
        memories = investigation["memories"]
        reflection = investigation["reflection"]
        evidence_col, analysis_col = st.columns([0.95, 1.25], gap="large")
        with evidence_col:
            st.markdown("#### Retrieved memory evidence")
            if memories:
                st.success(f"Hindsight Recall returned {len(memories)} relevant result(s).")
                for index, memory in enumerate(memories, start=1):
                    show_memory_item(memory, index)
            else:
                st.info("Recall returned no matching memory items. Sentinel should treat this as a knowledge gap.")
        with analysis_col:
            st.markdown("#### Hindsight Reflect")
            response_text = value_of(reflection, "text", str(reflection))
            st.markdown(response_text)
            based_on = value_of(reflection, "based_on", []) or []
            mental_models = value_of(reflection, "mental_models", []) or []
            if based_on:
                with st.expander(f"Reflect source citations ({len(based_on)})"):
                    for source in based_on:
                        st.write(source)
            if mental_models:
                with st.expander(f"Mental models used ({len(mental_models)})"):
                    for model in mental_models:
                        st.write(value_of(model, "text", str(model)))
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
        if not client:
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
                client.retain(
                    bank_id=BANK_ID,
                    content=narrative,
                    context=(
                        "Human-verified incident postmortem submitted through Sentinel. "
                        "This is operational experience for future incident investigations."
                    ),
                    metadata={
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
    st.markdown("### How Sentinel uses Hindsight")
    st.markdown(
        """
        **Retain** — ingest a postmortem or verified resolution. Hindsight processes the narrative
        and stores searchable memories in the Sentinel bank.

        **Recall** — retrieve raw memory items relevant to the new incident. Sentinel displays these
        results so responders can inspect the historical evidence.

        **Reflect** — ask Hindsight to reason over the current incident and the bank's relevant
        memories. Reflect performs its own memory retrieval and returns a synthesised response with
        source references.

        **Learn** — once the response team verifies a fix, Sentinel retains the resolution so future
        investigations can use that experience.
        """
    )
    st.code(
        "Responder → Sentinel → Hindsight Recall → Retrieved precedents\n"
        "                         └→ Hindsight Reflect → Evidence-led incident brief\n"
        "Verified postmortem ───────→ Hindsight Retain → Operational memory",
        language="text",
    )
    st.info(
        "Prototype boundary: no live monitoring, paging, ticketing or deployment integrations. "
        "No remediation commands are executed. Demo postmortems are synthetic."
    )

st.divider()
st.caption("SENTINEL · Incident response with operational memory · Prototype")
