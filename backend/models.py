"""The shapes of the backend's requests and responses."""

from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

Status = Literal[
    "waiting", "in_progress", "waiting_for_sign_off", "decided", "left_for_handler"
]
DecisionKind = Literal["approve", "decline", "refer"]


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Decision(BaseModel):
    decision: DecisionKind
    payout: float
    reason: str
    policy_section: str
    decided_at: str


class SignOff(BaseModel):
    handler_id: str
    handler_name: str
    signed_off_at: str


class Payment(BaseModel):
    amount: float
    paid_at: str


class ClaimSummary(BaseModel):
    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    amount_claimed: float
    submitted_on: str
    status: Status
    decision: DecisionKind | None
    payout: float | None


class Claim(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]
    status: Status
    run_id: str | None
    thread_id: str | None
    tries: int
    decision: Decision | None
    sign_off: SignOff | None
    payment: Payment | None


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class PlanLimits(BaseModel):
    plan: str
    name: str
    trip_cancellation_max: float
    trip_delay_waiting_hours: int
    trip_delay_max: float
    baggage_delay_waiting_hours: int
    baggage_delay_max: float
    baggage_max: float
    per_item_limit: float
    passport_max: float
    emergency_medical_max: float
    deductible: float


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: str
    add_ons: list[str]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str
    plan_limits: PlanLimits


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    can_approve_over_limit: bool


StepKind = Literal["message", "tool_call", "tool_result", "failure"]


class Step(BaseModel):
    step_id: int
    thread_id: str
    kind: StepKind
    label: str
    detail: str
    created_at: str


class NewStep(BaseModel):
    thread_id: str = Field(min_length=1)
    kind: StepKind
    label: str = Field(min_length=1)
    detail: str


class StartClaim(BaseModel):
    run_id: str = Field(min_length=1)
    thread_id: str = Field(min_length=1)


class NewFailure(BaseModel):
    thread_id: str = Field(min_length=1)
    error: str = Field(min_length=1)


class NewDecision(BaseModel):
    decision: DecisionKind
    payout: float = Field(ge=0)
    reason: str = Field(min_length=1)
    policy_section: str = Field(min_length=1)

    @model_validator(mode="after")
    def payout_only_when_approving(self) -> Self:
        if self.decision == "approve" and self.payout == 0:
            raise ValueError("An approval needs a payout above $0.")
        if self.decision != "approve" and self.payout != 0:
            raise ValueError("Only an approval has a payout. Use $0.")
        return self


class NewPayment(BaseModel):
    amount: float = Field(gt=0)


class NewSignOff(BaseModel):
    handler_id: str


class Instructions(BaseModel):
    text: str


class PolicyWording(BaseModel):
    version: str
    text: str


class SectionTitle(BaseModel):
    number: str
    title: str


class DocumentContents(BaseModel):
    document_id: str
    title: str
    version: str
    sections: list[SectionTitle]


class Section(BaseModel):
    document_id: str
    number: str
    title: str
    text: str


class SearchResult(BaseModel):
    document_id: str
    number: str
    title: str
    paragraphs: list[str]


TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]


class Todo(BaseModel):
    content: str = Field(min_length=1)
    status: TodoStatus


class NewRun(BaseModel):
    max_claims: int = Field(ge=1)


class NewTodos(BaseModel):
    todos: list[Todo]


class NewSummary(BaseModel):
    summary: str = Field(min_length=1)


class Run(BaseModel):
    run_id: str
    max_claims: int
    started_at: str
    finished_at: str | None
    summary: str | None
    todos: list[Todo]
    waiting_within_cap: list[str]
