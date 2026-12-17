"""Focused unit tests for SmartFix agent routing and RAG boundaries."""

from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@127.0.0.1/test")

from pydantic import ValidationError

from agent import SmartFixAgent
import graph
from models import AgentResponse
from rag import is_manual_retrieval_needed


def test_safety_routing_blocks_diy() -> None:
    state = graph.AgentGraph().invoke(
        {
            "thread_id": "safety",
            "text": "I got an electric shock and there are sparks near the socket.",
            "customer_choice": "diy",
        }
    )
    response = state["response"]
    assert response.is_emergency is True
    assert response.next_action == "safety_stop"
    assert response.manual_sources == []
    assert response.safety_tips


def test_simple_issue_asks_for_customer_choice() -> None:
    state = graph.AgentGraph().invoke(
        {
            "thread_id": "choice",
            "text": "My room fan stopped working.",
            "customer_choice": "unknown",
        }
    )
    response = state["response"]
    assert response.next_action == "ask_diy_choice"
    assert response.clarification_question


def test_diy_choice_routes_to_rag(monkeypatch) -> None:
    from langchain_core.documents import Document

    monkeypatch.setattr(
        graph,
        "is_manual_retrieval_needed",
        lambda text: True,
    )
    monkeypatch.setattr(
        graph,
        "retrieve_manuals",
        lambda text: [
            Document(
                page_content="Confirm the external switch is off before checking the plug.",
                metadata={
                    "source": "washing machine.pdf",
                    "manual_title": "washing machine",
                    "page": 3,
                    "appliance_type": "washing_machine",
                },
            )
        ],
    )
    state = graph.AgentGraph().invoke(
        {
            "thread_id": "diy",
            "text": "washing machine noise",
            "customer_choice": "diy",
        }
    )
    assert state["response"].customer_choice == "diy"
    assert state["response"].next_action == "provide_diy"
    assert state["response"].manual_sources


def test_direct_worker_request_has_pending_status() -> None:
    state = graph.AgentGraph().invoke(
        {
            "thread_id": "worker",
            "text": "Please find and book a plumber for me.",
            "customer_choice": "unknown",
        }
    )
    response = state["response"]
    assert response.next_action == "worker_pending"
    assert response.integration_status == "pending"
    assert response.manual_sources == []
    assert "No backend" not in response.full_analysis or "backend" in response.full_analysis
    assert "No worker request was created" in response.full_analysis


def test_conditional_retrieval_excludes_greetings_and_worker_requests() -> None:
    assert is_manual_retrieval_needed("Hello") is False
    assert is_manual_retrieval_needed("Please find a worker") is False


def test_retrieval_relevance_retry_limit(monkeypatch) -> None:
    import rag

    monkeypatch.setattr(rag, "_vector_store", lambda: (_ for _ in ()).throw(RuntimeError("unavailable")))
    monkeypatch.setattr(rag, "_sparse_index", lambda: ([], None))
    assert rag.retrieve_manuals("washing machine not draining") == []


def test_conversation_state_continuity(monkeypatch) -> None:
    monkeypatch.setattr(graph, "retrieve_manuals", lambda text: [])
    agent = SmartFixAgent()
    thread_id = "continuity-test"
    first = agent.chat("My kitchen tap is leaking.", thread_id=thread_id)
    second = agent.chat("I want to try it myself.", thread_id=thread_id)
    assert first.next_action in {"ask_diy_choice", "ask_clarification", "provide_diy"}
    assert second.customer_choice == "diy"
    agent.reset(thread_id)
    assert thread_id not in agent._histories


def test_diy_resolution_and_escalation_text(monkeypatch) -> None:
    monkeypatch.setattr(graph, "retrieve_manuals", lambda text: [])
    state = graph.AgentGraph().invoke(
        {
            "thread_id": "resolved",
            "text": "The pump is still not working after the basic checks.",
            "customer_choice": "diy",
        }
    )
    response = state["response"]
    assert response.next_action == "provide_diy"
    assert "professional worker" in response.full_analysis.lower()


def test_worker_integration_pending_never_creates_request() -> None:
    state = graph.AgentGraph().invoke(
        {
            "thread_id": "pending",
            "text": "Hire a technician",
            "customer_choice": "worker",
        }
    )
    assert state["response"].integration_status == "pending"
    assert "No worker request was created" in state["response"].full_analysis


def test_structured_response_validation() -> None:
    response = AgentResponse(
        problem_summary="Test",
        professional_needed="Plumber",
        confidence="Low",
        full_analysis="Test analysis",
        next_action="ask_diy_choice",
    )
    assert response.next_action == "ask_diy_choice"
    try:
        AgentResponse.model_validate({"problem_summary": "Missing fields"})
    except ValidationError:
        pass
    else:
        raise AssertionError("AgentResponse unexpectedly accepted missing required fields")
