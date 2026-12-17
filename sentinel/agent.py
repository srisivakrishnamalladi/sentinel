from __future__ import annotations

import json
from typing import Any

from groq import AsyncGroq
from hindsight_client import Hindsight

DEFAULT_MODEL = "openai/gpt-oss-120b"
MAX_TOOL_ROUNDS = 5

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_operational_memory",
            "description": (
                "Search Sentinel's persistent Hindsight memory for historical incidents. "
                "Search by the meaning and mechanism of the failure pattern: symptoms, "
                "dependencies, error behaviour, resource saturation, retry patterns and timeline. "
                "Do not rely on exact service names or keyword overlap."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "A detailed natural-language query describing the failure pattern to find.",
                    },
                    "reason": {
                        "type": "string",
                        "description": "What uncertainty this search should resolve.",
                    },
                },
                "required": ["query", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reflect_on_operational_memory",
            "description": (
                "Ask Hindsight to synthesise and compare stored incident experience, including "
                "relevant supporting sources. Use after Recall when the agent needs deeper "
                "comparison, causal patterns or a synthesis across multiple incidents."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "A focused question about what the stored experience establishes.",
                    },
                    "reason": {
                        "type": "string",
                        "description": "Why this additional synthesis is needed.",
                    },
                },
                "required": ["question", "reason"],
            },
        },
    },
]

SYSTEM_PROMPT = """You are Sentinel, an AI incident-response investigator for production engineering teams.

You are an agent, not a keyword matcher or passive FAQ. You have tools connected to the team's
persistent Hindsight operational memory. Decide what you need to learn, search by the meaning
and mechanics of a failure, inspect the retrieved experience, then decide whether a narrower
search or deeper memory synthesis is needed.

MANDATORY INVESTIGATION PROCESS
1. Before proposing a diagnosis, call search_operational_memory at least once. Search by symptoms,
   error patterns, dependencies, resource behaviour, recent changes and timeline. Do not require
   exact service-name or keyword matches.
2. Inspect the returned records. Compare similarities AND differences. A shared symptom does not
   prove a shared root cause.
3. Decide whether another focused search or reflect_on_operational_memory would resolve a material
   uncertainty. Use tools only when they add useful evidence; do not call them just to appear busy.
4. Produce the final incident brief from the user-provided report and actual tool results.
5. If memory is empty, unavailable, irrelevant or conflicting, say so plainly. Never pretend a
   search succeeded or that you inspected live telemetry.

OUTPUT FORMAT
- Situation summary
- Relevant historical precedents (incident IDs where available; similarities and differences)
- Leading hypotheses (ranked, with confidence and supporting evidence)
- Read-only diagnostic checks (what responders should inspect and why)
- Safe mitigation options (human approval required; include prerequisites and risks)
- What would confirm or reject each hypothesis
- Knowledge gaps and what to capture in the postmortem

EVIDENCE AND SAFETY
- Label historical facts, current user-provided evidence and hypotheses distinctly.
- A historical root cause is not proof of the active incident's root cause.
- Never invent incident IDs, metrics, telemetry, causes, runbook steps or outcomes.
- You cannot access logs, traces, dashboards, source code or infrastructure unless supplied in
  the incident report or memory results. Do not claim otherwise.
- Do not execute commands or remediation. Sentinel is decision support for human responders.
- Prefer reversible, human-approved steps. When evidence is insufficient, state what observation
  would be most useful next instead of guessing.
"""


def _value(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _memory_payload(memory: Any) -> dict[str, Any]:
    return {
        "id": _value(memory, "id"),
        "type": _value(memory, "type", "memory"),
        "text": _value(memory, "text", str(memory)),
        "metadata": _value(memory, "metadata"),
    }


def _incident_context(incident: dict[str, str]) -> str:
    return "\n".join(
        [
            f"Incident reference: {incident.get('incident_reference', 'Not provided')}",
            f"Service: {incident['service']}",
            f"Severity: {incident['severity']}",
            f"Symptoms and observed evidence: {incident['symptoms']}",
            f"Recent changes: {incident['recent_changes']}",
            "This is the active incident report, not telemetry beyond the observations stated.",
        ]
    )

async def run_investigation_agent(
    hindsight_api_key: str,
    hindsight_base_url: str,
    bank_id: str,
    groq_api_key: str,
    model: str,
    incident: dict[str, str],
) -> dict[str, Any]:
    """Run a bounded Groq tool-use loop connected to Sentinel's Hindsight memory bank."""
    hindsight = Hindsight(
        base_url=hindsight_base_url,
        api_key=hindsight_api_key,
        timeout=120.0,
    )
    groq = AsyncGroq(api_key=groq_api_key, timeout=90.0)

    memories: list[dict[str, Any]] = []
    reflection: dict[str, Any] | None = None
    trace: list[dict[str, Any]] = []
    context = _incident_context(incident)

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Investigate this active production incident. Use operational memory before "
                "forming a diagnosis.\n\n" + context
            ),
        },
    ]

    async def execute_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        nonlocal reflection

        if name == "search_operational_memory":
            query = str(arguments.get("query", "")).strip()
            if len(query) < 12:
                return {"error": "The memory search query is too short; provide a meaningful failure-pattern query."}

            result = await hindsight.arecall(
                bank_id=bank_id,
                query=query,
                budget="mid",
                max_tokens=4096,
            )
            found = [
                _memory_payload(item)
                for item in (_value(result, "results", []) or [])
            ]
            memories.extend(found)
            trace.append({
                "tool": name,
                "reason": str(arguments.get("reason", "")),
                "query": query,
                "result_count": len(found),
            })
            return {
                "query": query,
                "result_count": len(found),
                "memories": found,
                "message": (
                    "Historical records only; they are not proof of the active incident's cause."
                    if found else
                    "No records were returned. Treat this as a knowledge gap."
                ),
            }

        if name == "reflect_on_operational_memory":
            question = str(arguments.get("question", "")).strip()
            if len(question) < 8:
                return {"error": "Ask a focused operational question for memory synthesis."}

            result = await hindsight.areflect(
                bank_id=bank_id,
                query=question,
                context=context,
                budget="mid",
                max_tokens=2200,
            )
            reflection = {
                "text": _value(result, "text", str(result)),
                "based_on": _value(result, "based_on", []) or [],
                "mental_models": _value(result, "mental_models", []) or [],
            }
            trace.append({
                "tool": name,
                "reason": str(arguments.get("reason", "")),
                "query": question,
                "result_count": len(reflection["based_on"]),
            })
            return reflection

        return {"error": f"Unknown tool: {name}"}

    try:
        for round_number in range(MAX_TOOL_ROUNDS + 1):
            request: dict[str, Any] = {
                "model": model or DEFAULT_MODEL,
                "messages": messages,
                "max_completion_tokens": 3500,
            }

            if round_number < MAX_TOOL_ROUNDS:
                request["tools"] = TOOLS
                request["tool_choice"] = "required" if round_number == 0 else "auto"
            else:
                request["tools"] = TOOLS
                request["tool_choice"] = "none"

            response = await groq.chat.completions.create(**request)
            assistant_message = response.choices[0].message
            tool_calls = assistant_message.tool_calls or []

            if not tool_calls:
                return {
                    "answer": assistant_message.content or (
                        "The model returned no final text. Please retry the investigation."
                    ),
                    "memories": memories,
                    "reflection": reflection,
                    "trace": trace,
                    "model": model or DEFAULT_MODEL,
                }

            # Keep the assistant's tool-call message intact for the next API turn.
            messages.append(assistant_message.model_dump(exclude_none=True))

            for tool_call in tool_calls:
                tool_name = tool_call.function.name
                try:
                    arguments = json.loads(tool_call.function.arguments or "{}")
                    if not isinstance(arguments, dict):
                        raise ValueError("Tool arguments must be a JSON object.")
                    tool_result = await execute_tool(tool_name, arguments)
                except (json.JSONDecodeError, ValueError) as exc:
                    tool_result = {"error": f"Invalid tool arguments: {exc}"}
                except Exception as exc:
                    # Return a bounded error so the model can recover or report the gap.
                    tool_result = {
                        "error": f"{tool_name} failed: {type(exc).__name__}: {exc}"
                    }

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "name": tool_name,
                    "content": json.dumps(tool_result, ensure_ascii=False, default=str),
                })

        return {
            "answer": (
                "The investigation reached its tool-call limit before a final answer was produced. "
                "Please retry or narrow the incident report."
            ),
            "memories": memories,
            "reflection": reflection,
            "trace": trace,
            "model": model or DEFAULT_MODEL,
        }
    finally:
        try:
            await groq.close()
        finally:
            await hindsight.aclose()
