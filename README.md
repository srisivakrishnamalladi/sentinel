# Sentinel — Incident Response with Operational Memory

Sentinel is an AI incident-response agent for production engineering teams. It combines a local LLM reasoning engine with persistent operational memory so investigations can learn from previous incidents instead of starting from zero.

> **Prototype scope:** Sentinel is decision support for human responders. It does not execute remediation or replace an incident commander. The included postmortems are synthetic demonstration data.

## Why memory matters

A conventional incident chatbot starts each investigation without the organisation's accumulated incident experience. Sentinel combines [Ollama](https://ollama.com/) for local reasoning with [Hindsight](https://github.com/vectorize-io/hindsight) as its persistent operational memory.

- **Ollama + Qwen3 8B:** interprets the incident report, chooses what to ask memory and evaluates the returned evidence locally.
- **Hindsight Retain:** stores incident postmortems, verified root causes, resolution steps and runbook guidance.
- **Hindsight Recall:** retrieves relevant historical experience from natural-language queries about symptoms, failure mechanisms, dependencies and context.
- **Agentic investigation:** the model can request up to three distinct memory searches, inspect the results and decide whether a narrower query is needed.
- **Verified learning:** responders confirm a root cause and resolution, then Sentinel retains that experience for future investigations.

The LLM controls a bounded tool-use loop. It chooses focused natural-language memory queries, inspects the records and can ask narrower follow-up questions before producing its brief. If the model answers before searching, Sentinel performs a mandatory incident-specific initial recall rather than accepting an ungrounded first response. Search attempts are capped across the entire investigation, duplicate memory records are removed, and the UI reports whether memory was recalled, empty, or unavailable. Sentinel exposes the search trace and retrieved evidence so engineers can inspect how the agent reached its conclusions.

## Architecture

```text
Responder describes the problem in everyday language
          |
          v
    Local Ollama model
          |
          | chooses semantic query
          v
   Hindsight Recall ---------> Historical incident evidence
          |                               |
          +<----- model evaluates --------+
          |
          v
Evidence-led incident brief for human review
          |
          v
Responder verifies the resolution
          |
          v
Hindsight Retain ------------> Persistent operational memory
```

The application uses an 8K context window and a maximum of three memory-tool rounds to balance reasoning quality and local resource use. The installed `qwen3:8b` model is a Q4_K_M quantisation of roughly 5.2 GB. Ollama marks the Qwen 3 family as supporting tool calling and thinking; Sentinel uses the tool-calling path for memory search.

## Run locally (macOS)

Requires Python 3.10+, Ollama for macOS, and a Hindsight Cloud API key.

1. Install Ollama from [ollama.com/download](https://ollama.com/download) and open the Ollama app.
2. In Terminal, download the local model:

```bash
ollama pull qwen3:8b
```

3. Set up Sentinel:

```bash
git clone https://github.com/srisivakrishnamalladi/sentinel.git
cd sentinel
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

4. Open `.env` in a text editor and set `HINDSIGHT_API_KEY` to your Hindsight Cloud key. Keep it private and local; never paste it into source code or commit `.env`. The local Ollama defaults are `OLLAMA_BASE_URL=http://localhost:11434` and `OLLAMA_MODEL=qwen3:8b`.

On some macOS Python installations, point Python's TLS stack at the installed certificate bundle before starting the app:

```bash
export SSL_CERT_FILE="$(python -m certifi)"
export REQUESTS_CA_BUNDLE="$SSL_CERT_FILE"
```

Then launch:

```bash
streamlit run app.py
```

Ollama must be running locally while Sentinel is investigating. No Groq API key is required. The model runs on your Mac; Hindsight remains the remote memory service. Optional GitHub source inspection also requires a local read-only GITHUB_TOKEN.

Never commit `.env` or submit credentials and sensitive production data to the demo memory bank.

## Demonstration flow

1. Open Sentinel and confirm **Hindsight memory connected** and **Ollama local model ready** in the sidebar.
2. The prepared Hindsight bank contains four starter examples. The **Sample incident history** panel can add eight more fictional examples; the additional set uses stable document IDs so it can be safely refreshed.
3. Open **Investigate**. Describe the problem in everyday language, for example: `Customers can add items to their basket, but checkout sometimes fails when they try to pay. The problem began shortly after the latest update.` Choose the closest severity description. You do not need to know an internal service name.
4. Select **Launch Sentinel investigation**. Watch the agent activity panel: the local model chooses a semantic memory query, inspects historical precedents and can ask a narrower follow-up search before writing its brief.
5. Change the symptoms to mention payment-provider 429 responses and worker saturation. Compare the agent's selected query and the retrieved incident with the first investigation.
6. Open **Record verified resolution**. Enter a human-confirmed cause, fix and verification evidence. Confirm the verification checkbox and retain the postmortem.
7. Investigate again to show that the new resolution is available as future operational experience.

See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for the narrated walkthrough.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `HINDSIGHT_API_KEY` | Hindsight Cloud API key | Required |
| `HINDSIGHT_BASE_URL` | Hindsight API endpoint | `https://api.hindsight.ai` |
| `HINDSIGHT_BANK_ID` | Hindsight memory bank ID | `sentinel` |
| `OLLAMA_BASE_URL` | Local Ollama API endpoint | `http://localhost:11434` |
| `OLLAMA_MODEL` | Local reasoning model | `qwen3:8b` |

## Product inventory and service mapping

Sentinel groups services under products/applications rather than treating service names as a global list. In **Software connections**, connect a repository, give the application a product name, select its discovered components, and add it to the local product inventory. During an investigation, select the product first; the service selector then shows only services belonging to that product.

Product inventory is stored locally in `.sentinel/products.json`. Existing flat mappings in `.sentinel/services.json` are automatically grouped by repository on load, so earlier service mappings are preserved. The inventory remains local and is excluded from Git.

## Connect a software repository

Sentinel can inspect a confirmed component directory in a connected product's GitHub repository. This is read-only source discovery and inspection; it does not execute repository code or tests.

1. In **Software connections**, enter a public repository as owner/repository and select **Discover repository components**. Public repositories can be inspected without a token.
2. Give the application a product name, select its components, and choose **Add product to inventory**.
3. For private repositories only, create a fine-grained token limited to that repository with **Metadata: read-only** and **Contents: read-only**, then add it locally as GITHUB_TOKEN=... in .env. Never commit the token.
4. During an investigation, select the product and then one of its mapped services. Sentinel fetches a small, filtered source snapshot and supplies it to local Ollama after the Hindsight recall phase.

Mappings are stored locally in .sentinel/products.json (with backwards-compatible loading of .sentinel/services.json), both ignored by Git. Sentinel displays the branch and commit inspected because the repository's default branch may differ from the deployed version. Verify the deployed revision before attributing an incident to a code change.

**Current boundary:** this version discovers and inspects source files but does not run tests, execute commands, modify repositories or deploy fixes. A separately isolated, approval-gated test runner is required for test execution.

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
- Incident reports sent to the model stay on the local Ollama service; Hindsight Recall queries and retained memory still go to the configured Hindsight service.

## Built with

- Python and Streamlit
- Ollama Python SDK for local model inference and tool calling
- Qwen3 8B local reasoning model
- Hindsight Python SDK (`hindsight-client`) for persistent operational memory

## References

- [Ollama macOS download](https://ollama.com/download)
- [Ollama tool-calling documentation](https://docs.ollama.com/capabilities/tool-calling)
- [Qwen3 model library](https://ollama.com/library/qwen3)
- [Hindsight documentation](https://hindsight.vectorize.io/)
- [Hindsight GitHub](https://github.com/vectorize-io/hindsight)
