"""Regression tests for edge cases in the Sentinel investigation loop."""

import asyncio
import json
from types import SimpleNamespace

import sentinel.agent as agent


def _tool_call(query: str):
    return SimpleNamespace(
        function=SimpleNamespace(
            name="search_operational_memory",
            arguments={
                "query": query,
                "reason": "Check whether operational memory contains a relevant precedent.",
            },
        )
    )


def test_empty_hindsight_recall_is_passed_to_model_as_a_knowledge_gap(monkeypatch):
    """SENT-EDGE-001: an empty recall must not be represented as historical evidence."""

    class FakeHindsight:
        def __init__(self, **kwargs):
            self.recall_calls = []
            self.closed = False

        async def arecall(self, **kwargs):
            self.recall_calls.append(kwargs)
            return SimpleNamespace(results=[])

        async def aclose(self):
            self.closed = True

    class FakeOllama:
        def __init__(self, **kwargs):
            self.chat_calls = []
            self.closed = False

        async def chat(self, **kwargs):
            self.chat_calls.append(kwargs)

            if len(self.chat_calls) == 1:
                return SimpleNamespace(
                    message=SimpleNamespace(
                        content="",
                        tool_calls=[
                            _tool_call(
                                "unfamiliar inventory worker crash loop after a new deployment"
                            )
                        ],
                    )
                )

            tool_messages = [
                message
                for message in kwargs["messages"]
                if isinstance(message, dict) and message.get("role") == "tool"
            ]
            assert len(tool_messages) == 1
            tool_result = json.loads(tool_messages[0]["content"])
            assert tool_result["result_count"] == 0
            assert tool_result["memories"] == []
            assert tool_result["note"] == (
                "No records were returned. Treat this as a knowledge gap."
            )

            return SimpleNamespace(
                message=SimpleNamespace(
                    content=(
                        "No relevant historical incidents were found in operational memory. "
                        "The following possibilities are hypotheses, not confirmed causes."
                    ),
                    tool_calls=[],
                )
            )

        async def close(self):
            self.closed = True

    hindsight_clients = []
    ollama_clients = []

    def make_hindsight(**kwargs):
        client = FakeHindsight(**kwargs)
        hindsight_clients.append(client)
        return client

    def make_ollama(**kwargs):
        client = FakeOllama(**kwargs)
        ollama_clients.append(client)
        return client

    monkeypatch.setattr(agent, "Hindsight", make_hindsight)
    monkeypatch.setattr(agent, "AsyncClient", make_ollama)

    result = asyncio.run(
        agent.run_investigation_agent(
            hindsight_api_key="test-key",
            hindsight_base_url="https://hindsight.example.test",
            bank_id="sentinel-test-empty",
            ollama_base_url="http://localhost:11434",
            model="qwen3:8b",
            incident={
                "incident_reference": "INC-TEST-EMPTY-001",
                "service": "inventory-worker",
                "severity": "SEV-2",
                "symptoms": "The process repeatedly crashes and restarts after deployment.",
                "recent_changes": "Release 3.4.1 was deployed shortly before the restart loop.",
            },
        )
    )

    assert len(hindsight_clients) == 1
    assert hindsight_clients[0].recall_calls == [
        {
            "bank_id": "sentinel-test-empty",
            "query": "unfamiliar inventory worker crash loop after a new deployment",
            "budget": "mid",
            "max_tokens": 3072,
        }
    ]
    assert len(ollama_clients[0].chat_calls) == 2
    assert result["memories"] == []
    assert result["trace"][0]["result_count"] == 0
    assert "No relevant historical incidents were found" in result["answer"]
    assert hindsight_clients[0].closed is True
    assert ollama_clients[0].closed is True
