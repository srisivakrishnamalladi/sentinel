"""Regression tests for Sentinel's evidence-first and bounded recall contract."""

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
                "reason": "Resolve a specific uncertainty using historical operational experience.",
            },
        )
    )


def _incident():
    return {
        "incident_reference": "INC-REGRESSION-001",
        "product": "Payments",
        "service": "checkout-api",
        "severity": "SEV-2",
        "symptoms": "Checkout requests return HTTP 503 while payment calls time out.",
        "recent_changes": "Release 4.2.1 was deployed shortly before the errors.",
    }


def test_agent_forces_initial_recall_when_model_answers_without_using_tool(monkeypatch):
    class FakeHindsight:
        def __init__(self, **kwargs):
            self.queries = []
            self.closed = False

        async def arecall(self, **kwargs):
            self.queries.append(kwargs)
            return SimpleNamespace(
                results=[{"id": "mem-101", "type": "incident", "text": "Past payment timeout caused by retry amplification."}]
            )

        async def aclose(self):
            self.closed = True

    class FakeOllama:
        def __init__(self, **kwargs):
            self.calls = []
            self.closed = False

        async def chat(self, **kwargs):
            self.calls.append(kwargs)
            if len(self.calls) == 1:
                # Simulate a local model that ignores the requested tool call.
                return SimpleNamespace(
                    message=SimpleNamespace(
                        content="The database is probably down.",
                        tool_calls=[],
                    )
                )

            user_messages = [
                item for item in kwargs["messages"]
                if isinstance(item, dict) and item.get("role") == "user"
            ]
            assert any("mandatory initial Hindsight memory-search result" in item["content"] for item in user_messages)
            assert any("retry amplification" in item["content"] for item in user_messages)
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="A past retry-amplification incident is relevant, but the active cause remains unconfirmed.",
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
            "test-key",
            "https://hindsight.example.test",
            "sentinel-test",
            "http://localhost:11434",
            "qwen3:8b",
            _incident(),
        )
    )

    assert len(hindsight_clients[0].queries) == 1
    assert hindsight_clients[0].queries[0]["query"]
    assert len(ollama_clients[0].calls) == 2
    assert all(call.get("think") is False for call in ollama_clients[0].calls)
    assert all(call["options"]["num_predict"] <= agent.FINAL_NUM_PREDICT for call in ollama_clients[0].calls)
    assert result["performance"]["total_ms"] >= 0
    assert result["performance"]["ollama_total_wall_ms"] >= 0
    assert len(result["performance"]["ollama_calls"]) == 2
    assert result["trace"][0]["latency_ms"] >= 0
    assert result["memory_status"] == "recalled"
    assert result["memory_search_count"] == 1
    assert result["memories"][0]["id"] == "mem-101"
    assert "past retry-amplification incident" in result["answer"]
    assert hindsight_clients[0].closed is True
    assert ollama_clients[0].closed is True


def test_agent_caps_total_searches_and_deduplicates_recalled_memories(monkeypatch):
    search_results = [
        [
            {"id": "mem-1", "type": "incident", "text": "Payment provider rate limits caused retry amplification."},
            {"id": "mem-2", "type": "incident", "text": "Database connection pool was exhausted."},
        ],
        [
            {"id": "mem-1", "type": "incident", "text": "Payment provider rate limits caused retry amplification."},
            {"id": "mem-3", "type": "incident", "text": "Cache expiry caused a backend read surge."},
        ],
        [
            {"id": "mem-2", "type": "incident", "text": "Database connection pool was exhausted."},
            {"id": "mem-4", "type": "incident", "text": "Poison message stopped queue progress."},
        ],
    ]

    class FakeHindsight:
        def __init__(self, **kwargs):
            self.queries = []
            self.closed = False

        async def arecall(self, **kwargs):
            self.queries.append(kwargs)
            return SimpleNamespace(results=search_results[len(self.queries) - 1])

        async def aclose(self):
            self.closed = True

    class FakeOllama:
        def __init__(self, **kwargs):
            self.calls = []
            self.closed = False

        async def chat(self, **kwargs):
            self.calls.append(kwargs)
            if len(self.calls) == 1:
                queries = [
                    "payment provider rate limiting and retry amplification patterns",
                    "database connection pool exhaustion after deployments",
                    "cache expiry and backend read surge failure patterns",
                    "queue poison message consumer progress failures",
                ]
                return SimpleNamespace(
                    message=SimpleNamespace(
                        content="",
                        tool_calls=[_tool_call(query) for query in queries],
                    )
                )

            assert kwargs.get("tools") is None
            tool_messages = [
                item for item in kwargs["messages"]
                if isinstance(item, dict) and item.get("role") == "tool"
            ]
            assert len(tool_messages) == 4
            assert "limit of 3 memory searches" in tool_messages[-1]["content"]
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="Four distinct historical records were retrieved; use them as precedents, not proof.",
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
            "test-key",
            "https://hindsight.example.test",
            "sentinel-test",
            "http://localhost:11434",
            "qwen3:8b",
            _incident(),
        )
    )

    assert len(hindsight_clients[0].queries) == agent.MAX_MEMORY_SEARCHES == 3
    assert result["memory_search_count"] == 3
    assert result["memory_successful_searches"] == 3
    assert result["memory_status"] == "recalled"
    assert [item["id"] for item in result["memories"]] == ["mem-1", "mem-2", "mem-3", "mem-4"]
    assert result["trace"][1]["duplicate_count"] == 1
    assert result["trace"][2]["duplicate_count"] == 1
    assert result["memories"][0]["matched_queries"] == [
        "payment provider rate limiting and retry amplification patterns",
        "database connection pool exhaustion after deployments",
    ]
    assert hindsight_clients[0].closed is True
    assert ollama_clients[0].closed is True


def test_hindsight_failure_is_reported_as_unavailable_not_empty_memory(monkeypatch):
    class FakeHindsight:
        def __init__(self, **kwargs):
            self.closed = False

        async def arecall(self, **kwargs):
            raise ConnectionError("Hindsight endpoint is unreachable")

        async def aclose(self):
            self.closed = True

    class FakeOllama:
        def __init__(self, **kwargs):
            self.calls = []
            self.closed = False

        async def chat(self, **kwargs):
            self.calls.append(kwargs)
            if len(self.calls) == 1:
                return SimpleNamespace(
                    message=SimpleNamespace(
                        content="",
                        tool_calls=[_tool_call("payment service timeout and retry amplification evidence")],
                    )
                )

            tool_messages = [
                item for item in kwargs["messages"]
                if isinstance(item, dict) and item.get("role") == "tool"
            ]
            assert len(tool_messages) == 1
            tool_result = json.loads(tool_messages[0]["content"])
            assert "Hindsight memory search failed" in tool_result["error"]
            assert "Do not imply that memory was searched successfully" in tool_result["note"]
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="Hindsight was unavailable, so this investigation has no historical evidence.",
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
            "test-key",
            "https://hindsight.example.test",
            "sentinel-test",
            "http://localhost:11434",
            "qwen3:8b",
            _incident(),
        )
    )

    assert result["memory_status"] == "unavailable"
    assert result["memory_search_count"] == 1
    assert result["memory_successful_searches"] == 0
    assert result["memory_errors"] == 1
    assert result["memories"] == []
    assert result["trace"][0]["status"] == "error"
    assert hindsight_clients[0].closed is True
    assert ollama_clients[0].closed is True
