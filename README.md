# Sentinel — Incident Response with Operational Memory

Sentinel is a memory-backed incident-response prototype. It helps responders investigate a new production issue by retrieving relevant historical incidents, synthesising a cautious assessment, and retaining verified resolutions for future investigations.

> **Prototype scope:** Sentinel assists human responders. It does not execute remediation commands or replace an incident commander. Included incidents are synthetic demonstration data.

## Why memory matters

A conventional incident chatbot starts each conversation without the team's accumulated incident experience. Sentinel uses [Hindsight](https://github.com/hindsightai/hindsight) as its long-term memory layer:

- **Retain:** store incident postmortems and verified resolutions.
- **Recall:** retrieve prior incidents relevant to the current symptoms and service context.
- **Reflect:** reason over the incident and available memories, distinguishing evidence from hypotheses.

Sentinel displays recalled memory items alongside the generated assessment so responders can inspect the historical evidence.

## Architecture

```text
Responder
   |
   v
Streamlit UI (app.py)
   |
   +---- Incident analysis ----> Hindsight Recall ----> Retrieved memories
   |                                  |
   |                                  v
   |                            Hindsight Reflect ----> Triage assessment
   |
   +---- Verified postmortem --> Hindsight Retain ----> Incident memory bank
```

Hindsight Cloud handles the memory operations. The app does not contain a separate local incident-memory database or a hard-coded diagnosis engine.

## Run locally

Requires Python 3.10+ and a Hindsight Cloud API key.

```bash
git clone https://github.com/srisivakrishnamalladi/sentinel.git
cd sentinel
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `HINDSIGHT_API_KEY` to your key. Do not commit `.env` or paste the key into source code. The default API URL is `https://api.hindsight.ai`; the memory bank defaults to `sentinel-incident-memory`.

Start the app:

```bash
streamlit run app.py
```

## Demonstration flow

1. Select **Load demo incident history**. Sentinel submits three synthetic postmortems to Hindsight.
2. Open **Analyse an incident**. Try service `checkout-api` and symptoms such as: `Checkout requests are returning 502/503. Database connection acquisition is timing out after the latest deployment.`
3. Select **Analyse with incident memory**. Inspect the actual memories returned by Hindsight Recall, then read the Hindsight Reflect assessment.
4. Open **Record a resolution**. Enter the verified root cause and fix. Sentinel retains the resolution in the same Hindsight bank.
5. Re-run an investigation and show that the newly retained operational knowledge can be retrieved.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `HINDSIGHT_API_KEY` | Hindsight Cloud API key | Required |
| `HINDSIGHT_BASE_URL` | Hindsight API endpoint | `https://api.hindsight.ai` |
| `HINDSIGHT_BANK_ID` | Dedicated Sentinel memory bank | `sentinel-incident-memory` |

## Safety and limitations

- Use synthetic or sanitised incident details. Never submit credentials, tokens, customer records or other sensitive production data.
- Treat recommendations as hypotheses until validated against telemetry and approved runbooks.
- This prototype provides memory-backed investigation and postmortem retention; it does not integrate with live observability, ticketing, paging or deployment systems.
- Hindsight API availability, account configuration and usage limits apply.

## Built with

- Python
- Streamlit
- Hindsight Python SDK (`hindsight-client`)

## References

- [Hindsight Python SDK](https://docs.hindsight.ai/cloud/python-sdk/)
- [Hindsight API integration](https://docs.hindsight.ai/cloud/api-integration/)
- [Hindsight Retain](https://docs.hindsight.ai/cloud/retain/)
- [Hindsight Reflect](https://hindsight.ai/oss/developer/api/reflect)
