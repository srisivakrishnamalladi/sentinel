# Sentinel — 3-minute demo walkthrough

## Before recording

- Start Sentinel locally and confirm **Hindsight connected**.
- Ensure the Hindsight bank ID is `sentinel`.
- Click **Retain demo incident history** once and wait for success.
- Keep the browser at a readable zoom and close unrelated tabs.
- Use only the fictional demonstration data included in this repository.

## 0:00–0:30 — The problem

**Say:** "When production breaks, the same failure patterns often come back. The knowledge from the last incident is usually buried in old tickets, chat threads or someone's memory. A generic chatbot starts with no operational history. Sentinel is designed to investigate with the organisation's past incidents in context."

**Show:** Sentinel's Hindsight connection status and the memory bank ID.

## 0:30–1:00 — Retain previous incidents

**Say:** "First, we give Sentinel operational experience. These are four synthetic postmortems: a database connection-pool leak, payment-provider retry amplification, a cache stampede and a poison queue message."

**Show:** Click **Retain demo incident history**. Explain that Sentinel submits the postmortem narratives to Hindsight Retain, where they are processed into searchable memories.

## 1:00–2:10 — Investigate a new outage

**Say:** "Now let's investigate a checkout outage. Notice that we are not asking for a general answer. We provide the service, severity, symptoms and recent change."

**Show:** In **Investigate**, use:
- Service: `checkout-api`
- Severity: `SEV-2`
- Symptoms: `Checkout requests are returning HTTP 502/503. Database connection acquisition is timing out shortly after the latest deployment.`
- Recent changes: `Release 2.8.4 was deployed 15 minutes ago.`

Click **Investigate with operational memory**.

**Say:** "Sentinel first calls Hindsight Recall. The raw retrieved memories are visible here. Then it calls Hindsight Reflect, which performs its own memory retrieval and reasons over the incident and stored experience. The answer separates historical evidence from hypotheses that still need live telemetry."

**Show:** The Recall memory items, the Reflect brief and its source citations.

## 2:10–2:40 — Show why similarity is not enough

**Say:** "We deliberately retained two checkout incidents with 503 errors but different causes. One involved database connection-pool exhaustion. The other involved payment-provider rate limiting and an aggressive retry policy. Sentinel must compare the surrounding evidence instead of assuming every 503 has the same cause."

**Show:** Change symptoms to mention provider 429s and worker saturation, run the investigation, and compare the recalled precedent.

## 2:40–3:00 — Learn from the resolution

**Say:** "When the responders verify the actual root cause and recovery, they can record the resolution. Sentinel sends that verified postmortem to Hindsight Retain. A future investigation can then benefit from what the team learned today."

**Show:** Open **Record verified resolution**. Explain the verification checkbox and human approval boundary.

## Closing line

"Sentinel does not replace incident responders. It helps them make use of the operational experience their teams have already earned — and retain what they learn from the next incident."
