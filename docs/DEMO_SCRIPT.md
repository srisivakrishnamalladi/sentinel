# Sentinel — 3-minute demo walkthrough

## Before recording

- Start Sentinel locally and confirm **Hindsight memory connected** and **Groq reasoning engine configured**.
- Ensure the Hindsight bank ID is `sentinel`.
- The current demo bank has already been seeded. Do **not** click **Retain demo incident history** again in that bank; for a completely fresh bank, click it once and wait for success.
- Keep the browser at a readable zoom and close unrelated tabs.
- Use only the fictional demonstration data included in this repository.

## 0:00–0:30 — The problem

**Say:** "When production breaks, the same failure patterns often come back. The knowledge from the last incident is usually buried in old tickets, chat threads or someone's memory. A generic chatbot starts with no operational history. Sentinel uses an AI reasoning engine that can consult the team's persistent incident memory and learn from verified resolutions."

**Show:** Sentinel's Hindsight and Groq connection states, model name and memory bank ID.

## 0:30–1:00 — Give the agent operational experience

**Say:** "First, we give Sentinel operational experience. These are four synthetic postmortems: a database connection-pool leak, payment-provider retry amplification, a cache stampede and a poison queue message. Hindsight Retain turns the narratives into persistent, searchable memory."

**Show:** The seeded memory bank. In a fresh bank only, click **Retain demo incident history** once. Explain that the 39 memory records shown in the prepared bank are extracted memory records, not 39 separate incidents.

## 1:00–2:10 — Let the agent investigate

**Say:** "Now let's investigate a checkout outage. We provide the service, severity, symptoms and recent change. The model is not following a fixed keyword lookup. It decides what it needs to ask the memory system, calls the appropriate tool, reviews what comes back, and can request further synthesis if that would help."

**Show:** In **Investigate**, use:
- Service: `checkout-api`
- Severity: `SEV-2`
- Symptoms: `Checkout requests are returning HTTP 502/503. Database connection acquisition is timing out shortly after the latest deployment.`
- Recent changes: `Release 2.8.4 was deployed 15 minutes ago.`

Click **Launch Sentinel investigation**.

**Say:** "The activity panel shows the memory tools the model chose and why. The retrieved records are shown beside the AI-generated incident brief. Sentinel distinguishes what the historical records actually say from what is only a hypothesis about today's outage."

**Show:** The agent activity trace, Recall memory items and final incident brief. If the model chooses Hindsight Reflect, open its synthesis and source references.

## 2:10–2:40 — Show why similarity is not enough

**Say:** "We deliberately retained two checkout failure modes with similar 503 symptoms but different causes. One involved database connection-pool exhaustion. The other involved payment-provider rate limiting and retry amplification. Sentinel should compare the wider failure pattern instead of assuming every 503 has the same cause."

**Show:** Change symptoms to mention provider 429s and worker saturation, run a second investigation, and compare the agent's selected memory query and returned precedent.

## 2:40–3:00 — Learn from the resolution

**Say:** "When responders verify the actual root cause and recovery, they can record the resolution. Sentinel sends that verified postmortem to Hindsight Retain. A future investigation can then benefit from what the team learned today."

**Show:** Open **Record verified resolution**. Explain the verification checkbox and human approval boundary.

## Closing line

"Sentinel does not replace incident responders. It gives them an AI investigator that can reason over the organisation's operational memory, use previous incidents as evidence, and retain what the team learns from the next incident."
