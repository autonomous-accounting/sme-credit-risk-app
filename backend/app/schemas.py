"""Typed request and response models. The frontend's TypeScript types are generated from the OpenAPI schema
these produce (frontend: npm run gen:api), so a contract change breaks the frontend build, not production."""
from typing import Literal

from pydantic import BaseModel, Field

Kind = Literal["application", "behavioural"]


# ---------------------------------------------------------------------- requests
class RepaymentMonth(BaseModel):
    paid_share: float | None = Field(None, ge=0, le=1.5, description="Share of the instalment paid that month; null during a full moratorium")
    days_past_due: int = Field(0, ge=0, le=120)
    on_moratorium: bool = False


class AssessRequest(BaseModel):
    inputs: dict[str, str | float | int | None]
    repayment_history: list[RepaymentMonth] | None = Field(None, max_length=12)
    scoring_period: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")


class MacroValue(BaseModel):
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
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
    role: Literal["officer", "admin"]
    name: str | None = None
    email: str | None = None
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


class Assessment(BaseModel):
    id: str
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
