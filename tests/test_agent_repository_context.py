import asyncio
import json
from types import SimpleNamespace

import sentinel.agent as agent


def _call():
    return SimpleNamespace(
        function=SimpleNamespace(
            name="search_operational_memory",
            arguments={
                "query": "payment processing timeout failures in backend service",
                "reason": "Find historical payment-processing failures.",
            },
        )
    )


def test_repository_context_is_added_only_after_hindsight_recall(monkeypatch):
    class FakeHindsight:
        async def arecall(self, **kwargs):
            return SimpleNamespace(results=[])

        async def aclose(self):
            return None

    class FakeOllama:
        def __init__(self, **kwargs):
            self.calls = []

        async def chat(self, **kwargs):
            self.calls.append(kwargs)
            if len(self.calls) == 1:
                return SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[_call()]))
            if len(self.calls) == 2:
                tool_messages = [
                    message for message in kwargs["messages"]
                    if isinstance(message, dict) and message.get("role") == "tool"
                ]
                assert len(tool_messages) == 1
                assert "SOURCE SNAPSHOT" not in json.dumps(kwargs["messages"], default=str)
                return SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[]))
            assert kwargs.get("tools") is None
            assert "SOURCE SNAPSHOT" in json.dumps(kwargs["messages"], default=str)
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="The mapped payment service source was inspected. No tests were run.",
                    tool_calls=[],
                )
            )

        async def close(self):
            return None

    fake_ollama = FakeOllama()
    monkeypatch.setattr(agent, "Hindsight", lambda **kwargs: FakeHindsight())
    monkeypatch.setattr(agent, "AsyncClient", lambda **kwargs: fake_ollama)

    result = asyncio.run(
        agent.run_investigation_agent(
            "test-key",
            "https://hindsight.example.test",
            "sentinel-test",
            "http://localhost:11434",
            "qwen3:8b",
            {
                "service": "payment-service",
                "severity": "SEV-2",
                "symptoms": "Payment requests are timing out.",
                "recent_changes": "Release 4.2.1",
            },
            "READ-ONLY SOURCE SNAPSHOT\nFILE: backend/payments/service.py\n",
        )
    )

    assert len(fake_ollama.calls) == 3
    assert result["repository_context_used"] is True
    assert "source was inspected" in result["answer"]
