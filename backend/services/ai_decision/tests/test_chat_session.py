"""
Unit tests for Intelligence Chat session_id handling, Lyzr 404 'Session not found'
retry logic, and OPENAI_API_KEY fallback in backend/services/ai_decision/.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Ensure backend/ is importable as top-level root (matching main.py imports)
BACKEND_DIR = Path(__file__).resolve().parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.ai_decision import reasoning  # noqa: E402
from services.ai_decision.router import router as ai_decision_router  # noqa: E402


class _FakeTableQuery:
    def select(self, *_args, **_kwargs):
        return self

    def eq(self, *_args, **_kwargs):
        return self

    def limit(self, *_args, **_kwargs):
        return self

    async def execute(self):
        class _Res:
            data: List[Dict[str, Any]] = []
        return _Res()


class _FakeSupabaseClient:
    def table(self, _name: str):
        return _FakeTableQuery()


@pytest.fixture(autouse=True)
def _stub_supabase(monkeypatch):
    async def fake_get_client():
        return _FakeSupabaseClient()

    monkeypatch.setattr(reasoning, "get_async_supabase_client", fake_get_client)


@pytest.mark.anyio
async def test_lyzr_404_session_not_found_retries_once_with_fresh_session_id():
    calls: List[Dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(404, json={"detail": "Session not found"})
        return httpx.Response(200, json={"response": "Ward 1 has 120 evacuees."})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        reply, active_session_id = await reasoning._call_lyzr_inference_with_session(
            api_key="lyzr-test-key",
            agent_id="agent-123",
            user_message="How many evacuated?",
            session_id="stale-session-001",
            http_client=client,
        )

    assert len(calls) == 2
    assert calls[0]["session_id"] == "stale-session-001"
    assert calls[1]["session_id"] != "stale-session-001"
    assert calls[1]["session_id"] == active_session_id
    assert active_session_id.startswith("sahayak-chat-")
    assert reply == "Ward 1 has 120 evacuees."


@pytest.mark.anyio
async def test_lyzr_non_session_error_does_not_retry():
    calls: List[Dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(500, text="Internal Server Error")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(RuntimeError, match="Lyzr inference call failed \\[500\\]"):
            await reasoning._call_lyzr_inference_with_session(
                api_key="lyzr-test-key",
                agent_id="agent-123",
                user_message="Status?",
                session_id="valid-session-001",
                http_client=client,
            )

    assert len(calls) == 1


@pytest.mark.anyio
async def test_chat_falls_back_to_openai_when_lyzr_retry_still_fails(monkeypatch):
    monkeypatch.setenv("LYZR_API_KEY", "lyzr-test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-key")

    lyzr_chat_calls: List[str] = []
    openai_calls: List[Dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        body = json.loads(request.content.decode("utf-8"))
        if url == reasoning.LYZR_CREATE_AGENT_URL:
            return httpx.Response(201, json={"agent_id": "agent-ephemeral-1"})
        if url == reasoning.LYZR_CHAT_URL:
            lyzr_chat_calls.append(body["session_id"])
            return httpx.Response(404, json={"detail": "Session not found"})
        if url == reasoning.OPENAI_CHAT_COMPLETIONS_URL:
            openai_calls.append(body)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "OpenAI fallback telemetry summary."}}]},
            )
        raise AssertionError(f"Unexpected URL: {url}")

    real_async_client = httpx.AsyncClient

    def patched_async_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(reasoning.httpx, "AsyncClient", patched_async_client)

    result = await reasoning.generate_chat_response_with_session(
        user_message="What is the flood depth?",
        session_id="stale-session-xyz",
    )

    assert len(lyzr_chat_calls) == 2
    assert lyzr_chat_calls[0] == "stale-session-xyz"
    assert lyzr_chat_calls[1] != "stale-session-xyz"
    assert len(openai_calls) == 1
    assert result["reply"] == "OpenAI fallback telemetry summary."
    assert result["session_id"] == "stale-session-xyz"


@pytest.mark.anyio
async def test_chat_raises_when_lyzr_fails_and_no_openai_fallback(monkeypatch):
    monkeypatch.setenv("LYZR_API_KEY", "lyzr-test-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == reasoning.LYZR_CREATE_AGENT_URL:
            return httpx.Response(201, json={"agent_id": "agent-ephemeral-2"})
        if url == reasoning.LYZR_CHAT_URL:
            return httpx.Response(404, json={"detail": "Session not found"})
        raise AssertionError(f"Unexpected URL: {url}")

    real_async_client = httpx.AsyncClient

    def patched_async_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(reasoning.httpx, "AsyncClient", patched_async_client)

    with pytest.raises(RuntimeError, match="Lyzr inference call failed \\[404\\]"):
        await reasoning.generate_chat_response_with_session(
            user_message="What is the flood depth?",
            session_id="stale-session-xyz",
        )


def test_chat_endpoint_returns_reply_and_refreshed_session_id(monkeypatch):
    monkeypatch.setenv("LYZR_API_KEY", "lyzr-test-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    chat_sessions_seen: List[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        body = json.loads(request.content.decode("utf-8"))
        if url == reasoning.LYZR_CREATE_AGENT_URL:
            return httpx.Response(201, json={"agent_id": "agent-ephemeral-3"})
        if url == reasoning.LYZR_CHAT_URL:
            chat_sessions_seen.append(body["session_id"])
            if len(chat_sessions_seen) == 1:
                return httpx.Response(404, json={"detail": "Session not found"})
            return httpx.Response(200, json={"response": "NDRF Unit 4 is on standby."})
        raise AssertionError(f"Unexpected URL: {url}")

    real_async_client = httpx.AsyncClient

    def patched_async_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(reasoning.httpx, "AsyncClient", patched_async_client)

    app = FastAPI()
    app.include_router(ai_decision_router)
    client = TestClient(app)

    resp = client.post(
        "/api/v1/ai-decision/chat",
        json={"message": "Which NDRF units are on standby?", "session_id": "old-stale-id"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["reply"] == "NDRF Unit 4 is on standby."
    assert data["session_id"] != "old-stale-id"
    assert data["session_id"].startswith("sahayak-chat-")
    assert len(chat_sessions_seen) == 2
