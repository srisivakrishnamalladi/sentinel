# Sentinel — 3-minute demo walkthrough

## Before recording

- Start the Ollama app and confirm the local model is loaded.
- Start Sentinel and confirm **Hindsight memory connected** and **Ollama local model ready**.
- Ensure the Hindsight bank ID is `sentinel`.
- The prepared demo bank is already seeded. Do **not** click **Retain demo incident history** again.
- Use only the fictional demonstration data included in this repository.

## 0:00–0:30 — The problem

**Say:** "When production breaks, the same failure patterns often come back. The knowledge from the last incident is usually buried in old tickets, chat threads or someone's memory. A generic chatbot starts with no operational history. Sentinel is an AI investigator that reasons locally and consults the team's persistent incident memory."

**Show:** Sentinel's Hindsight connection, local Ollama model name and Hindsight memory bank.

## 0:30–1:00 — Give the agent operational experience

**Say:** "First, we give Sentinel operational experience. These are four synthetic postmortems: a database connection-pool leak, payment-provider retry amplification, a cache stampede and a poison queue message. Hindsight Retain stores them as persistent, searchable memories."

**Show:** The seeded Hindsight bank. Explain that the displayed memory records are extracted memory records, not separate incidents.

## 1:00–2:10 — Let the agent investigate

**Say:** "Now let's investigate a checkout outage. We provide the service, severity, symptoms and recent change. The local reasoning model chooses a semantic query, searches Hindsight and inspects the returned precedents. It can ask a narrower follow-up question if the first results leave an important uncertainty."

**Show:** In **Investigate**, use:
- Service: `checkout-api`
- Severity: `SEV-2`
- Symptoms: `Checkout requests are returning HTTP 502/503. Database connection acquisition is timing out shortly after the latest deployment.`
- Recent changes: `Release 2.8.4 was deployed 15 minutes ago.`

Click **Launch Sentinel investigation**.

**Say:** "The activity panel shows the search questions chosen by the local AI, and the retrieved records are visible beside its incident brief. Sentinel distinguishes what the historical records establish from hypotheses about today's outage."

**Show:** Agent activity trace, retrieved memory items and final incident brief.

## 2:10–2:40 — Show why similarity is not enough

**Say:** "We deliberately retained two checkout failure modes with similar 503 symptoms but different causes. One involved database connection-pool exhaustion. The other involved payment-provider rate limiting and retry amplification. Sentinel should compare the wider failure pattern instead of assuming every 503 has the same cause."

**Show:** Change symptoms to mention provider 429s and worker saturation, run another investigation and compare the model's selected query and returned precedent.

## 2:40–3:00 — Learn from the resolution

**Say:** "When responders verify the actual root cause and recovery, they can record the resolution. Sentinel sends that verified postmortem to Hindsight Retain. A future investigation can then benefit from what the team learned today."

**Show:** Open **Record verified resolution**. Explain the verification checkbox and human approval boundary.

## Closing line

"Sentinel combines local AI reasoning with persistent operational memory. It helps incident responders use experience their teams have already earned — and retain what they learn from the next incident."
