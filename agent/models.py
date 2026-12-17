"""Pydantic response models and typed shared state for the SmartFix agent."""

from __future__ import annotations

from typing import Literal, TypedDict

from pydantic import BaseModel, Field


Intent = Literal[
    "greeting",
    "clarification",
    "service_problem",
    "direct_worker_request",
    "general_question",
]
CustomerChoice = Literal["unknown", "diy", "worker"]
NextAction = Literal[
    "ask_clarification",
    "ask_diy_choice",
    "safety_stop",
    "provide_diy",
    "worker_pending",
    "answer",
]


class SafetyAssessment(BaseModel):
    is_dangerous: bool = False
    is_emergency: bool = False
    precautions: list[str] = Field(default_factory=list)
    reason: str = ""


class ApplianceAssessment(BaseModel):
    appliance: str | None = None
    model_hint: str | None = None
    symptoms: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)


class AgentDecision(BaseModel):
    intent: Intent
    choice: CustomerChoice = "unknown"
    needs_manual: bool = False
    next_action: NextAction
    confidence: Literal["High", "Medium", "Low"] = "Medium"


class ManualSource(BaseModel):
    source: str
    manual_title: str
    page: int | None = None
    appliance_type: str | None = None


class AgentResponse(BaseModel):
    problem_summary: str
    professional_needed: str
    confidence: Literal["High", "Medium", "Low"]
    full_analysis: str
    safety_tips: list[str] = Field(default_factory=list)
    is_emergency: bool = False
    manual_sources: list[str] = Field(default_factory=list)
    next_action: NextAction = "answer"
    customer_choice: CustomerChoice = "unknown"
    clarification_question: str | None = None
    integration_status: Literal["not_required", "pending"] = "not_required"


class AgentState(TypedDict, total=False):
    thread_id: str
    text: str
    image_path: str | None
    transcript: str | None
    history: list[dict]
    intent: Intent
    appliance: str | None
    model_hint: str | None
    symptoms: list[str]
    missing_information: list[str]
    customer_choice: CustomerChoice
    safety: SafetyAssessment
    decision: AgentDecision
    manual_docs: list
    manual_sources: list[str]
    response: AgentResponse
