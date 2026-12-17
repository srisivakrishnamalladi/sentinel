from __future__ import annotations

import os
from datetime import datetime, timezone

import streamlit as st
from dotenv import load_dotenv
from hindsight_client import Hindsight

from sentinel.prompts import build_analysis_query, build_recall_query, format_incident
from sentinel.sample_data import DEMO_INCIDENTS

load_dotenv()

BASE_URL = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.ai")
BANK_ID = os.getenv("HINDSIGHT_BANK_ID", "sentinel")


@st.cache_resource(show_spinner=False)
def hindsight_client(api_key: str, base_url: str) -> Hindsight:
    return Hindsight(base_url=base_url, api_key=api_key, timeout=60.0)


def ensure_bank(client: Hindsight) -> None:
    """Create the bank if needed; reuse the existing bank when it already exists."""
    try:
        client.create_bank(
            bank_id=BANK_ID,
            name="Sentinel",
            background=(
                "Operational memory for production incidents: symptoms, affected services, "
                "dependencies, verified root causes, mitigations and prevention."
            ),
            disposition={"skepticism": 4, "literalism": 5},
        )
    except Exception as exc:
        message = str(exc).lower()
        if not any(token in message for token in ("already exists", "409", "conflict")):
            raise


def get_client() -> tuple[Hindsight | None, str | None]:
    api_key = os.getenv("HINDSIGHT_API_KEY", "").strip()
    if not api_key:
        return None, "HINDSIGHT_API_KEY is missing. Add it to your local .env file."
    try:
        client = hindsight_client(api_key, BASE_URL)
        ensure_bank(client)
        return client, None
    except Exception as exc:
        return None, f"Could not connect to Hindsight or open bank '{BANK_ID}': {exc}"


st.set_page_config(
    page_title="Sentinel | Incident Response",
    page_icon="🛡️",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container {max-width: 1240px; padding-top: 2rem; padding-bottom: 3rem;}
    .hero {padding: 1.35rem 1.5rem; border: 1px solid rgba(128,128,128,.28);
           border-radius: 16px; margin-bottom: 1rem;}
    .eyebrow {text-transform: uppercase; letter-spacing: .16em; font-size: .72rem;
              opacity: .7; font-weight: 700;}
    .hero h1 {margin: .35rem 0 .2rem 0; font-size: 2.4rem;}
    .hero p {margin: 0; opacity: .78; font-size: 1.02rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

client, connection_error = get_client()

with st.sidebar:
    st.markdown("## 🛡️ Sentinel")
    st.caption("Incident response with operational memory")
    if client:
        st.success("Hindsight connected")
    else:
        st.error("Hindsight disconnected")
    st.caption(f"Memory bank: `{BANK_ID}`")
    st.caption(f"Endpoint: `{BASE_URL}`")
    st.divider()
    st.markdown("**Memory cycle**")
    st.markdown("1. Retain incident history\n2. Recall relevant precedents\n3. Reflect over evidence\n4. Retain verified resolution")

st.markdown(
    """
    <div class="hero">
      <div class="eyebrow">Operational memory · Incident response</div>
      <h1>Sentinel</h1>
      <p>An incident-response agent that learns from what your systems have already survived.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

if connection_error:
    st.warning(connection_error)
    st.info(
        "Create a local .env file from .env.example and add your Hindsight API key. "
        "Never commit .env or share the key in chat."
    )

col1, col2, col3 = st.columns(3)
col1.metric("Memory engine", "Hindsight" if client else "Not connected")
col2.metric("Memory bank", BANK_ID)
col3.metric("Operations", "Retain · Recall · Reflect")

if client:
    st.markdown("### Give Sentinel some incident history")
    st.write(
        "Load three synthetic postmortems into the Hindsight bank. This creates the prior "
        "experience Sentinel will search during the investigation."
    )
    if st.button("Retain demo incident history", type="secondary"):
        try:
            progress = st.progress(0, text="Retaining incidents…")
            for i, incident in enumerate(DEMO_INCIDENTS, start=1):
                client.retain(
                    bank_id=BANK_ID,
                    content=format_incident(incident),
                    context="Synthetic historical incident postmortem for Sentinel prototype.",
                    metadata={
                        "incident_id": incident["incident_id"],
                        "service": incident["service"],
                        "severity": incident["severity"],
                        "status": "resolved",
                        "source": "sentinel_demo_seed",
                    },
                )
                progress.progress(i / len(DEMO_INCIDENTS), text=f"Retained {i}/{len(DEMO_INCIDENTS)}")
            progress.empty()
            st.success("Demo postmortems submitted to Hindsight.")
        except Exception as exc:
            st.error(f"Could not retain demo incidents: {exc}")

st.divider()

analyse_tab, resolve_tab, about_tab = st.tabs(
    ["🔎 Analyse an incident", "🧠 Record a resolution", "⚙️ How it works"]
)

with analyse_tab:
    st.markdown("### Describe the active incident")
    with st.form("incident_form"):
        c1, c2 = st.columns([2, 1])
        with c1:
            service = st.text_input("Affected service", placeholder="checkout-api")
        with c2:
            severity = st.selectbox("Severity", ["SEV-1", "SEV-2", "SEV-3", "SEV-4"], index=1)
        symptoms = st.text_area(
            "Symptoms and observed evidence",
            height=140,
            placeholder=(
                "Checkout requests are returning 502/503. Database connection acquisition "
                "is timing out shortly after the latest deployment."
            ),
        )
        recent_changes = st.text_input(
            "Recent changes (optional)",
            placeholder="Deployment 2.8.4 was rolled out 15 minutes ago",
        )
        submitted = st.form_submit_button(
            "Investigate with Hindsight memory", type="primary", use_container_width=True
        )

    if submitted:
        if not client:
            st.error("Connect Hindsight before investigating.")
        elif not service.strip() or not symptoms.strip():
            st.error("Affected service and symptoms are required.")
        else:
            incident = {
                "service": service.strip(),
                "severity": severity,
                "symptoms": symptoms.strip(),
                "recent_changes": recent_changes.strip() or "Not provided",
            }
            try:
                with st.spinner("Recalling relevant incident history…"):
                    recall_result = client.recall(
                        bank_id=BANK_ID,
                        query=build_recall_query(incident),
                        budget="mid",
                    )
                memories = list(getattr(recall_result, "results", []) or [])
                st.session_state["last_incident"] = incident

                with st.spinner("Reflecting over current symptoms and historical evidence…"):
                    reflection = client.reflect(
                        bank_id=BANK_ID,
                        query=build_analysis_query(incident),
                        context=(
                            f"Current service: {incident['service']}\n"
                            f"Severity: {incident['severity']}\n"
                            f"Symptoms: {incident['symptoms']}\n"
                            f"Recent changes: {incident['recent_changes']}\n"
                            "Use relevant historical memories as evidence. Separate facts from hypotheses."
                        ),
                        budget="mid",
                    )

                st.markdown("### Sentinel investigation")
                evidence_col, assessment_col = st.columns([1, 1])
                with evidence_col:
                    st.markdown("#### Recalled incident memories")
                    if memories:
                        st.success(f"Hindsight returned {len(memories)} memory item(s).")
                        for i, memory in enumerate(memories, 1):
                            with st.expander(
                                f"Memory {i} · {getattr(memory, 'type', 'memory')}",
                                expanded=(i == 1),
                            ):
                                st.write(getattr(memory, "text", str(memory)))
                    else:
                        st.info("No relevant prior incidents were recalled.")
                with assessment_col:
                    st.markdown("#### Reflect assessment")
                    st.markdown(getattr(reflection, "text", str(reflection)))
                    sources = getattr(reflection, "based_on", None)
                    if sources:
                        with st.expander("Reflection source references"):
                            for source in sources:
                                st.write(str(source))

                st.caption(
                    "Validate every suggested action against telemetry and approved runbooks. "
                    "Sentinel does not execute remediation."
                )
            except Exception as exc:
                st.error(f"Investigation failed: {exc}")

with resolve_tab:
    st.markdown("### Retain a verified postmortem")
    st.write(
        "After responders verify the root cause and fix, save the incident to Hindsight. "
        "Future investigations can retrieve this experience."
    )
    last = st.session_state.get("last_incident", {})
    if last:
        st.info(f"Last investigated: {last.get('service')} · {last.get('severity')}")
    with st.form("resolution_form"):
        resolved_service = st.text_input("Service", value=last.get("service", ""))
        incident_id = st.text_input(
            "Incident ID", value=f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
        )
        root_cause = st.text_area("Verified root cause", height=90)
        resolution = st.text_area("Resolution steps", height=90)
        prevention = st.text_area("Prevention / follow-up", height=70)
        save = st.form_submit_button(
            "Retain resolved incident", type="primary", use_container_width=True
        )

    if save:
        required = (resolved_service, incident_id, root_cause, resolution)
        if not client:
            st.error("Connect Hindsight before saving a resolution.")
        elif not all(value.strip() for value in required):
            st.error("Service, incident ID, verified root cause and resolution are required.")
        else:
            text = (
                f"Resolved production incident {incident_id}. Service: {resolved_service}. "
                f"Verified root cause: {root_cause}. Resolution: {resolution}. "
                f"Prevention and follow-up: {prevention or 'Not documented'}."
            )
            try:
                client.retain(
                    bank_id=BANK_ID,
                    content=text,
                    context="Verified incident resolution recorded by a responder in Sentinel.",
                    metadata={
                        "incident_id": incident_id,
                        "service": resolved_service,
                        "status": "resolved",
                        "source": "sentinel_resolution_form",
                    },
                )
                st.success(f"{incident_id} retained in Hindsight memory.")
            except Exception as exc:
                st.error(f"Could not retain the resolution: {exc}")

with about_tab:
    st.markdown(
        """
        **Retain** — store prior incidents and verified postmortems.

        **Recall** — retrieve historical incidents relevant to the current symptoms and service.

        **Reflect** — reason over the current incident and stored memories, producing a structured
        assessment while distinguishing evidence from hypotheses.

        **Learn** — after a human verifies the fix, retain the resolution so it can inform future
        investigations.
        """
    )
    st.info(
        "Sentinel is a decision-support prototype. It does not connect to live monitoring, "
        "ticketing or deployment systems, and it never runs remediation commands."
    )

st.divider()
st.caption("Sentinel prototype · Streamlit + Hindsight · Synthetic incident data")
