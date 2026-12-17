# Sentinel — Incident Response with Operational Memory

Sentinel is a memory-backed incident-response prototype. It helps responders investigate an unfamiliar production issue by retrieving relevant historical incidents, comparing evidence, and retaining verified resolutions for future investigations.

> **Prototype scope:** Sentinel is decision support for human responders. It does not execute remediation or replace an incident commander. The included postmortems are synthetic demonstration data.

## Why memory matters

A conventional incident chatbot starts each investigation without the organisation's accumulated incident experience. Sentinel uses [Hindsight](https://github.com/hindsightai/hindsight) as its long-term operational memory:

- **Retain:** store incident postmortems, verified root causes, resolution steps and runbook guidance.
- **Recall:** retrieve historical incidents relevant to current symptoms, dependencies and service context.
- **Reflect:** reason over stored experience and the new incident, distinguishing historical evidence from current hypotheses.

Sentinel shows raw Recall results and Reflect's cited sources so engineers can inspect why a precedent was considered relevant.

## Architecture

```text
Engineer describes incident
          |
          v
     Sentinel UI
          |
          +---- Hindsight Recall ----> Visible historical evidence
          |
          +---- Hindsight Reflect --> Evidence-led incident brief
          |
          v
Engineer verifies the resolution
          |
          v
     Hindsight Retain -----------> Persistent operational memory
```

Reflect performs its own memory retrieval and reasoning. Sentinel also calls Recall separately so responders can inspect the raw retrieved memories alongside the synthesised assessment.

## Run locally (macOS)

Requires Python 3.10+, a Hindsight Cloud API key and a Groq API key. Sentinel uses Groq for agent reasoning and Hindsight for persistent memory.

```bash
git clone https://github.com/srisivakrishnamalladi/sentinel.git
cd sentinel
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Open `.env` in a text editor and set both `HINDSIGHT_API_KEY` and `GROQ_API_KEY`. Keep both keys private and local; never paste them into source code or commit `.env`. The default bank ID is `sentinel`, matching the bank created in Hindsight Cloud. The default reasoning model is `openai/gpt-oss-120b`; you can override it with `GROQ_MODEL`.

On some macOS Python installations, point Python's TLS stack at the installed certificate bundle before starting the app:

```bash
export SSL_CERT_FILE="$(python -m certifi)"
export REQUESTS_CA_BUNDLE="$SSL_CERT_FILE"
```

Then launch:

```bash
streamlit run app.py
```

Never commit `.env`, paste the API key into source code, or submit credentials and sensitive production data to a demo memory bank.

## Demonstration flow

1. Open Sentinel and confirm the sidebar says **Hindsight connected**.
2. Select **Retain demo incident history** once. Sentinel stores four synthetic postmortems in the Hindsight bank.
3. Open **Investigate**. Use service `checkout-api`, severity `SEV-2`, and symptoms: `Checkout requests are returning HTTP 502/503. Database connection acquisition is timing out shortly after the latest deployment.`
4. Select **Investigate with operational memory**. Inspect the raw Recall results and the Reflect incident brief.
5. Change the symptoms to mention payment-provider 429 responses and worker saturation. Compare the evidence: the demo history contains a different checkout 503 incident with a different root cause.
6. Open **Record verified resolution**. Enter a human-confirmed cause, fix and verification evidence. Confirm the verification checkbox and retain the postmortem.
7. Investigate again to show that the new resolution is available as future operational experience.

See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for the narrated walkthrough.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `HINDSIGHT_API_KEY` | Hindsight Cloud API key | Required |
| `HINDSIGHT_BASE_URL` | Hindsight API endpoint | `https://api.hindsight.ai` |
| `HINDSIGHT_BANK_ID` | Hindsight memory bank ID | `sentinel` |\n| `GROQ_API_KEY` | Groq API key for the reasoning model | Required |\n| `GROQ_MODEL` | Groq model ID | `openai/gpt-oss-120b` |

## Tests

Run the prompt and synthetic-data tests:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Safety and limitations

- Use synthetic or sanitised incident details. Never submit credentials, tokens, customer records or other sensitive production data.
- Historical similarity is not proof of the current root cause.
- Recommendations are hypotheses until validated against telemetry and approved runbooks.
- Sentinel does not integrate with live observability, ticketing, paging or deployment systems.
- Sentinel never executes remediation commands.

## Built with

- Python and Streamlit
- Hindsight Python SDK (`hindsight-client`)

## References

- [Hindsight Python SDK](https://docs.hindsight.ai/cloud/python-sdk/)
- [Hindsight API integration](https://docs.hindsight.ai/cloud/api-integration/)
- [Hindsight Retain](https://docs.hindsight.ai/cloud/retain/)
- [Hindsight Reflect](https://docs.hindsight.ai/cloud/reflect/)
