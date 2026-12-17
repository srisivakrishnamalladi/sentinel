# Sentinel — Incident Response with Operational Memory

Sentinel is an AI incident-response agent for production engineering teams. It combines an LLM reasoning engine with persistent operational memory so investigations can learn from previous incidents instead of starting from zero.

> **Prototype scope:** Sentinel is decision support for human responders. It does not execute remediation or replace an incident commander. The included postmortems are synthetic demonstration data.

## Why memory matters

A conventional incident chatbot starts each investigation without the organisation's accumulated incident experience. Sentinel combines Groq as its reasoning engine with [Hindsight](https://github.com/vectorize-io/hindsight) as its persistent operational memory.

- **Groq reasoning model:** interprets the incident report, decides what information it needs, chooses memory searches and evaluates the evidence.
- **Hindsight Retain:** stores incident postmortems, verified root causes, resolution steps and runbook guidance.
- **Hindsight Recall:** retrieves relevant historical experience from natural-language queries about symptoms, failure mechanisms, dependencies and context.
- **Hindsight Reflect:** can synthesise stored experience and supporting sources when the agent decides deeper comparison is useful.
- **Verified learning:** responders confirm a root cause and resolution, then Sentinel retains that experience for future investigations.

The LLM controls a bounded tool-use loop. It chooses what to ask memory, inspects results and decides whether another search or Reflect synthesis is useful. Sentinel exposes those tool calls and retrieved evidence so engineers can inspect how the agent reached its brief.

## Architecture

```text
Engineer describes incident
          |
          v
   Groq reasoning model <----> Sentinel agent loop
          |                         |
          | decides what to ask     +--> Hindsight Recall
          |                         +--> Hindsight Reflect (when useful)
          |                                  |
          +<------ evidence + source context-+
          |
          v
Evidence-led incident brief for human review
          |
          v
Responder verifies the resolution
          |
          v
Hindsight Retain -----------------> Persistent operational memory
```

The agent loop is limited to five tool rounds per investigation. Hindsight remains the memory layer; Groq is the reasoning layer.

## Run locally (macOS)

Requires Python 3.10+, a Hindsight Cloud API key and a Groq API key.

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

Never commit `.env`, paste API keys into source code, or submit credentials and sensitive production data to a demo memory bank.

## Demonstration flow

1. Open Sentinel and confirm the sidebar says **Hindsight memory connected** and **Groq reasoning engine configured**.
2. In a fresh Hindsight bank, select **Retain demo incident history** once. The prepared demo bank is already seeded; do not click again in that bank.
3. Open **Investigate**. Use service `checkout-api`, severity `SEV-2`, and symptoms: `Checkout requests are returning HTTP 502/503. Database connection acquisition is timing out shortly after the latest deployment.`
4. Select **Launch Sentinel investigation**. Watch the agent activity panel: the model chooses a semantic memory query, reviews the returned precedents and may request further synthesis before writing its brief.
5. Change the symptoms to mention payment-provider 429 responses and worker saturation. Compare the evidence: the demo history contains a different checkout failure mode with a different root cause.
6. Open **Record verified resolution**. Enter a human-confirmed cause, fix and verification evidence. Confirm the verification checkbox and retain the postmortem.
7. Investigate again to show that the new resolution is available as future operational experience.

See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for the narrated walkthrough.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `HINDSIGHT_API_KEY` | Hindsight Cloud API key | Required |
| `HINDSIGHT_BASE_URL` | Hindsight API endpoint | `https://api.hindsight.ai` |
| `HINDSIGHT_BANK_ID` | Hindsight memory bank ID | `sentinel` |
| `GROQ_API_KEY` | Groq API key for the reasoning model | Required |
| `GROQ_MODEL` | Groq model ID | `openai/gpt-oss-120b` |

## Tests

Run the prompt, agent contract and synthetic-data tests:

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
- Groq Python SDK (`groq`) for LLM reasoning and tool calling
- Hindsight Python SDK (`hindsight-client`) for persistent operational memory

## References

- [Hindsight documentation](https://hindsight.vectorize.io/)
- [Hindsight GitHub](https://github.com/vectorize-io/hindsight)
- [Groq GPT-OSS 120B model](https://console.groq.com/docs/model/openai/gpt-oss-120b)
- [Groq tool-use documentation](https://console.groq.com/docs/tool-use/overview)
