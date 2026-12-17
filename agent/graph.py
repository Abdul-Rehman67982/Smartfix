"""LangGraph orchestration for SmartFix safety, clarification, RAG, and worker routing."""

from __future__ import annotations

import re
from typing import Callable

from models import (
    AgentDecision,
    AgentResponse,
    AgentState,
    ApplianceAssessment,
    SafetyAssessment,
)
from rag import is_manual_retrieval_needed, retrieve_manuals
from worker_tools import WorkerSearchRequest, WorkerWorkflowTools

try:
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.graph import END, START, StateGraph

    LANGGRAPH_AVAILABLE = True
except (ImportError, Exception):
    MemorySaver = None
    StateGraph = None
    START = "__start__"
    END = "__end__"
    LANGGRAPH_AVAILABLE = False


_DANGER_PATTERNS = (
    ("electric shock", "Do not touch live wires or damaged electrical parts."),
    ("exposed wire", "Disconnect power at the breaker if it is safe to do so."),
    ("sparking", "Stop using the appliance and keep flammable materials away."),
    ("spark", "Stop using the appliance and keep flammable materials away."),
    ("burning smell", "Disconnect power and move people away from the appliance."),
    ("smoke", "Evacuate and contact emergency services if smoke is spreading."),
    ("fire", "Evacuate, use the emergency services, and do not fight the fire."),
    ("gas leak", "Do not switch electrical devices on or off; evacuate and call the gas emergency line."),
    ("explosion", "Evacuate the area and contact emergency services."),
    ("flood", "Disconnect power only if you can do so without entering water."),
)

_APPLIANCES = {
    "air conditioner": ("air conditioner", "ac", "hvac"),
    "fan": ("fan", "ceiling fan", "room fan"),
    "oven": ("oven", "stove", "cooker"),
    "refrigerator": ("refrigerator", "fridge", "freezer"),
    "washing machine": ("washing machine", "washer", "laundry"),
    "water pump": ("water pump", "pump"),
    "plumbing": ("tap", "faucet", "sink", "pipe", "leak", "plumbing"),
    "electrical": ("wire", "socket", "switch", "electric"),
}


def assess_safety(text: str) -> SafetyAssessment:
    normalized = text.casefold()
    precautions: list[str] = []
    is_emergency = False
    for phrase, precaution in _DANGER_PATTERNS:
        if phrase in normalized:
            precautions.append(precaution)
            if phrase in {
                "electric shock",
                "smoke",
                "fire",
                "gas leak",
                "explosion",
                "sparking",
            }:
                is_emergency = True
    unique = list(dict.fromkeys(precautions))
    return SafetyAssessment(
        is_dangerous=bool(unique),
        is_emergency=is_emergency,
        precautions=unique,
        reason="High-risk wording detected in the customer report."
        if unique
        else "",
    )


def assess_appliance(text: str) -> ApplianceAssessment:
    normalized = f" {re.sub(r'[^a-z0-9]+', ' ', text.casefold())} "
    matches = [
        appliance
        for appliance, terms in _APPLIANCES.items()
        if any(f" {term} " in normalized for term in terms)
    ]
    appliance = matches[0] if len(matches) == 1 else None
    model_match = re.search(
        r"\b(?:model|model no\.?|model number)\s*[:#-]?\s*([a-z0-9][a-z0-9._/-]{2,24})",
        text,
        re.I,
    )
    model_hint = model_match.group(1) if model_match else None
    missing: list[str] = []
    if appliance is None:
        missing.append("Which appliance or home system is affected?")
    if not re.search(
        r"\b(leak|leaking|not|won't|wont|stopped|no |noise|heat|cold|slow|spark|smoke|burn|broken|won't start)\w*",
        text,
        re.I,
    ):
        missing.append("What symptom are you observing?")
    return ApplianceAssessment(
        appliance=appliance,
        model_hint=model_hint,
        symptoms=[text.strip()],
        missing_information=missing,
    )


def classify_intent(text: str) -> str:
    normalized = text.strip().casefold()
    if not normalized:
        return "clarification"
    if re.search(r"\b(hello|hi|hey|good morning|good evening)\b", normalized):
        return "greeting"
    if re.search(
        r"\b(find|book|send|hire|worker|technician|professional|service request)\b",
        normalized,
    ):
        return "direct_worker_request"
    if re.search(
        r"\b(my|i have|i am|the|there is|problem|leak|not working|stopped|noise|error|broken)\b",
        normalized,
    ):
        return "service_problem"
    return "general_question"


def parse_choice(text: str) -> str:
    normalized = text.casefold()
    if re.search(r"\b(diy|myself|try it|try myself|basic troubleshooting|fix myself)\b", normalized):
        return "diy"
    if re.search(r"\b(worker|professional|technician|book|hire|someone)\b", normalized):
        return "worker"
    return "unknown"


def understand(state: AgentState) -> AgentState:
    text = state.get("text", "").strip()
    choice = parse_choice(text)
    if choice == "unknown":
        choice = state.get("customer_choice", "unknown")
    safety = assess_safety(text)
    appliance = assess_appliance(text)
    intent = classify_intent(text)
    if safety.is_dangerous:
        next_action = "safety_stop"
    elif intent == "direct_worker_request":
        next_action = "worker_pending"
    elif intent in {"greeting", "general_question", "clarification"}:
        next_action = "answer"
    elif appliance.missing_information:
        next_action = "ask_clarification"
    elif choice == "diy":
        next_action = "provide_diy"
    elif choice == "worker":
        next_action = "worker_pending"
    elif state.get("customer_choice", "unknown") != "unknown":
        next_action = "provide_diy" if state["customer_choice"] == "diy" else "worker_pending"
    else:
        next_action = "ask_diy_choice"

    needs_manual = (
        next_action == "provide_diy"
        and is_manual_retrieval_needed(text)
        and not safety.is_dangerous
    )
    return {
        **state,
        "intent": intent,
        "appliance": appliance.appliance,
        "model_hint": appliance.model_hint,
        "symptoms": appliance.symptoms,
        "missing_information": appliance.missing_information,
        "customer_choice": choice,
        "safety": safety,
        "decision": AgentDecision(
            intent=intent,
            choice=choice,
            needs_manual=needs_manual,
            next_action=next_action,
        ),
    }


def safety_node(state: AgentState) -> AgentState:
    safety: SafetyAssessment = state["safety"]
    if not safety.is_dangerous:
        return state
    precautions = safety.precautions
    professional = (
        "Contact emergency services now."
        if safety.is_emergency
        else "Stop using the appliance and contact a qualified professional."
    )
    response = AgentResponse(
        problem_summary="Hazard detected; safe action takes priority.",
        professional_needed="Emergency services or a qualified professional",
        confidence="High",
        full_analysis=(
            professional
            + "\n\nDo not continue troubleshooting or perform DIY work while the hazard may remain."
        ),
        safety_tips=precautions,
        is_emergency=safety.is_emergency,
        next_action="safety_stop",
    )
    return {**state, "response": response}


def clarification_node(state: AgentState) -> AgentState:
    appliance = state.get("appliance")
    missing = state.get("missing_information", [])
    question = missing[0] if missing else "What exactly is happening?"
    if appliance:
        question = f"{question} If possible, include the model number."
    response = AgentResponse(
        problem_summary="More information is needed before troubleshooting.",
        professional_needed="Pending clarification",
        confidence="Low",
        full_analysis=question,
        next_action="ask_clarification",
        clarification_question=question,
    )
    return {**state, "response": response}


def choice_node(state: AgentState) -> AgentState:
    appliance = state.get("appliance") or "this appliance"
    question = (
        f"For the {appliance} issue, would you like to try basic safe troubleshooting yourself "
        "or prefer help from a professional worker?"
    )
    response = AgentResponse(
        problem_summary=f"Basic guidance may be possible for {appliance}.",
        professional_needed="Choose DIY or a qualified professional",
        confidence="Medium",
        full_analysis=question,
        next_action="ask_diy_choice",
        clarification_question=question,
    )
    return {**state, "response": response}


def rag_node(state: AgentState) -> AgentState:
    text = state["text"]
    docs = retrieve_manuals(text) if is_manual_retrieval_needed(text) else []
    sources: list[str] = []
    for doc in docs:
        source = doc.metadata.get("source", "Unknown manual")
        page = doc.metadata.get("page")
        page_label = f", page {page + 1}" if isinstance(page, int) else ""
        title = doc.metadata.get("manual_title", source)
        sources.append(f"{title} — {source}{page_label}")
    sources = sorted(set(sources))
    response = AgentResponse(
        problem_summary=f"Safe DIY troubleshooting for {state.get('appliance') or 'the reported issue'}.",
        professional_needed="Appliance/maintenance professional if the checks remain unresolved",
        confidence="Medium" if docs else "Low",
        full_analysis=(
            "Before starting, unplug or isolate the appliance if it is safe to do so; "
            "do not open housings, touch live parts, bypass safety devices, or continue "
            "if heat, sparks, smoke, gas, or damaged wiring is present.\n\n"
            "1. Confirm the appliance is off and the symptom is still present.\n"
            "2. Check accessible switches, plugs, breakers, and external controls only.\n"
            "3. Report the exact result. Stop and choose a professional worker if anything "
            "is uncertain or the problem is unchanged."
            if docs
            else "No sufficiently relevant manual evidence was found. I cannot provide "
            "model-specific steps yet. Please verify the model number or choose a "
            "professional worker."
        ),
        safety_tips=[
            "Disconnect power before accessible inspections.",
            "Stop if the appliance smells burnt, overheats, sparks, smokes, or leaks.",
        ],
        manual_sources=sources,
        next_action="provide_diy",
        customer_choice="diy",
    )
    return {**state, "manual_docs": docs, "manual_sources": sources, "response": response}


def worker_node(state: AgentState) -> AgentState:
    tools = WorkerWorkflowTools()
    result = tools.create_request(
        WorkerSearchRequest(
            appliance=state.get("appliance"),
            urgency="urgent" if state.get("safety", SafetyAssessment()).is_emergency else "normal",
        )
    )
    response = AgentResponse(
        problem_summary="A qualified professional may be appropriate.",
        professional_needed=state.get("appliance") or "Qualified home-services professional",
        confidence="Medium",
        full_analysis=result.message,
        safety_tips=(
            state.get("safety", SafetyAssessment()).precautions
            if state.get("safety")
            else []
        ),
        is_emergency=(
            state.get("safety", SafetyAssessment()).is_emergency
            if state.get("safety")
            else False
        ),
        next_action="worker_pending",
        customer_choice="worker",
        integration_status="pending",
    )
    return {**state, "response": response}


def answer_node(state: AgentState) -> AgentState:
    text = state["text"].strip()
    if classify_intent(text) == "greeting":
        analysis = "Hello. Describe the appliance problem you want help with."
    else:
        analysis = (
            "I can help with a home-service problem, safe basic checks, or a professional "
            "worker request. Please provide the appliance, symptom, and model number if available."
        )
    response = AgentResponse(
        problem_summary="General assistance",
        professional_needed="Not determined",
        confidence="Low",
        full_analysis=analysis,
        next_action="answer",
    )
    return {**state, "response": response}


def route(state: AgentState) -> str:
    decision = state["decision"]
    return decision.next_action


class AgentGraph:
    """LangGraph workflow with a deterministic fallback when LangGraph cannot load."""

    def __init__(self) -> None:
        self.checkpointer = MemorySaver() if MemorySaver is not None else None
        self._compiled = None
        if LANGGRAPH_AVAILABLE and StateGraph is not None:
            graph = StateGraph(AgentState)
            graph.add_node("understand", understand)
            graph.add_node("safety", safety_node)
            graph.add_node("clarify", clarification_node)
            graph.add_node("choice", choice_node)
            graph.add_node("rag", rag_node)
            graph.add_node("worker", worker_node)
            graph.add_node("answer", answer_node)
            graph.add_edge(START, "understand")
            graph.add_conditional_edges(
                "understand",
                route,
                {
                    "safety_stop": "safety",
                    "ask_clarification": "clarify",
                    "ask_diy_choice": "choice",
                    "provide_diy": "rag",
                    "worker_pending": "worker",
                    "answer": "answer",
                },
            )
            for node in ("safety", "clarify", "choice", "rag", "worker", "answer"):
                graph.add_edge(node, END)
            self._compiled = graph.compile(checkpointer=self.checkpointer)

    def invoke(
        self,
        state: AgentState,
        thread_id: str = "default",
    ) -> AgentState:
        if self._compiled is not None:
            return self._compiled.invoke(
                state,
                {"configurable": {"thread_id": thread_id}},
            )
        current = understand(state)
        next_action = current["decision"].next_action
        node = {
            "safety_stop": safety_node,
            "ask_clarification": clarification_node,
            "ask_diy_choice": choice_node,
            "provide_diy": rag_node,
            "worker_pending": worker_node,
            "answer": answer_node,
        }[next_action]
        return node(current)
