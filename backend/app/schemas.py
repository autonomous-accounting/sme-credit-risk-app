"""Typed request and response models. The frontend's TypeScript types are generated from the OpenAPI schema
these produce (frontend: npm run gen:api), so a contract change breaks the frontend build, not production."""
import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Kind = Literal["application", "behavioural"]
Decision = Literal["approve", "approve_with_conditions", "refer", "decline",
                   "no_action", "monitor", "contact_borrower", "restructure", "reduce_exposure"]
OutcomeStatus = Literal["performing", "defaulted", "repaid", "not_disbursed"]
MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"
NIC = re.compile(r"^(\d{9}[VvXx]|(19|20)\d{10})$")  # old and new Sri Lankan national identity card numbers


# ---------------------------------------------------------------------- requests
class RepaymentMonth(BaseModel):
    paid_share: float | None = Field(None, ge=0, le=1.5, description="Share of the instalment paid that month; null during a full moratorium")
    days_past_due: int = Field(0, ge=0, le=120)
    on_moratorium: bool = False


class AssessRequest(BaseModel):
    loan_ref: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9/_.\-]{2,39}$",
                          description="The bank's own loan or application number. Never a name or an NIC number.")
    inputs: dict[str, str | float | int | None]
    repayment_history: list[RepaymentMonth] | None = Field(None, max_length=12)
    scoring_period: str | None = Field(None, pattern=MONTH)

    @field_validator("loan_ref")
    @classmethod
    def not_an_nic(cls, v: str) -> str:
        if NIC.match(v):
            raise ValueError("looks like an NIC number; use the bank's loan or application number")
        return v


class DecisionRequest(BaseModel):
    decision: Decision
    reason: str | None = Field(None, max_length=1000)


class OutcomeRequest(BaseModel):
    status: OutcomeStatus
    observed_on: dt.date = Field(description="Date the loan's status was checked")
    default_date: dt.date | None = Field(None, description="Date the loan reached 90 days past due")
    note: str | None = Field(None, max_length=1000)


class MacroValue(BaseModel):
    period: str = Field(pattern=MONTH)
    series: str
    value: float
    source: str = Field(min_length=3)


# ---------------------------------------------------------------------- responses
class Health(BaseModel):
    status: str
    bundle_version: str
    macro_latest: str
    macro_complete: str
    scoring_period: str
    estimated_count: int
    auth_enabled: bool


class Me(BaseModel):
    id: str
    role: Literal["officer", "manager", "admin"]
    name: str | None = None
    email: str | None = None
    branch: str | None = None
    auth_enabled: bool


class ModelInfo(BaseModel):
    family: str
    version: str
    metrics: dict
    model_card: str
    inputs: int


class FieldSpec(BaseModel):
    name: str
    type: Literal["number", "category"]
    allowed: list[str] | None = None
    missing_allowed: bool | None = None
    p01: float | None = None
    median: float | None = None
    p99: float | None = None


class FormSpec(BaseModel):
    kind: Kind
    fields: list[FieldSpec]
    districts: dict[str, str]
    sectors: dict[str, str]
    repayment_history: bool


class Factor(BaseModel):
    key: str
    label: str
    category: str
    value: str
    contribution: float
    direction: str
    text: str


class CategoryContribution(BaseModel):
    category: str
    contribution: float


class Explanation(BaseModel):
    risk_up: list[Factor]
    risk_down: list[Factor]
    by_category: list[CategoryContribution]


class MacroSeries(BaseModel):
    series: str
    label: str
    publisher: str
    value: float
    published_value: float
    period: str
    source: str
    origin: str
    recorded_at: str
    months_stale: int
    stale: bool
    estimated: bool
    estimate_method: str | None = None


class ModelRef(BaseModel):
    name: str
    family: str
    version: str


class UserRef(BaseModel):
    id: str
    name: str | None = None


class DecisionRecord(BaseModel):
    decision: Decision
    override: bool
    reason: str | None = None
    recorded_at: str
    recorded_by: str | None = None


class OutcomeRecord(BaseModel):
    status: OutcomeStatus
    observed_on: str
    default_date: str | None = None
    note: str | None = None
    recorded_at: str
    recorded_by: str | None = None


class Assessment(BaseModel):
    id: str
    loan_ref: str | None = None
    in_line_decisions: list[Decision]
    decisions: list[DecisionRecord]
    outcomes: list[OutcomeRecord]
    created_at: str
    kind: Kind
    model: ModelRef
    scoring_period: str
    pd: float
    tier: str
    suggested_action: str
    explanation: Explanation
    factors: list[Factor]
    base_log_odds: float | None = None
    macro: list[MacroSeries]
    warnings: list[str]
    inputs: dict[str, str | float | int | None]
    assessed_by: UserRef | None = None
    disclaimer: str


class AssessmentSummary(BaseModel):
    id: str
    created_at: str
    kind: Kind
    model_version: str
    scoring_period: str
    pd: float
    tier: str
    sector: str | None = None
    district: str | None = None
    assessed_by: str | None = None
    loan_ref: str | None = None
    branch: str | None = None
    decision: Decision | None = None
    outcome: OutcomeStatus | None = None


class TierPerformance(BaseModel):
    tier: str
    matured: int
    mean_pd: float | None
    default_rate: float | None


class Performance(BaseModel):
    assessments: int
    decided: int
    overrides: int
    matured: int = Field(description="Assessments whose 12-month outcome is known")
    defaults: int
    mean_pd: float | None
    default_rate: float | None
    auc: float | None
    enough_data: bool
    min_loans: int
    min_defaults: int
    by_tier: list[TierPerformance]


class TierCount(BaseModel):
    tier: str
    count: int


class DailyPoint(BaseModel):
    date: str
    count: int
    mean_pd: float


class Stats(BaseModel):
    total: int
    by_kind: dict[str, int]
    by_tier: list[TierCount]
    mean_pd: float | None
    last_30_days: list[DailyPoint]


class BehindSeries(BaseModel):
    series: str
    label: str
    last: str
    method: str | None = None


class MacroStatus(BaseModel):
    latest_period: str
    complete_period: str
    scoring_period: str
    series: list[MacroSeries]
    behind_latest: list[BehindSeries]
    estimated: list[BehindSeries]
    last_refresh: "RefreshResponse | None" = None


class MacroHistory(BaseModel):
    periods: list[str]
    series: dict[str, list[float | None]]


class RefreshResult(BaseModel):
    ok: bool
    series: str | None = None
    source: str | None = None
    period: str | None = None
    months: str | None = None
    value: float | None = None
    values_written: int | None = None
    error: str | None = None


class RefreshResponse(BaseModel):
    results: list[RefreshResult]
    latest_period: str
    at: str | None = None
    automatic: bool = False


class Ok(BaseModel):
    ok: bool


MacroStatus.model_rebuild()
