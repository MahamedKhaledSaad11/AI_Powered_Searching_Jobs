from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

PlatformName = Literal["mostaql", "khamsat"] | str


class JobListingItem(BaseModel):
    platform: PlatformName
    external_id: str
    url: str
    title: str
    snippet: str = ""
    posted_at_text: str = ""
    offers_count: str = ""
    author: str = ""
    budget: str = ""


class JobDetailItem(JobListingItem):
    description: str = ""
    skills: list[str] = Field(default_factory=list)
    hire_rate: str = ""


class PrefilterRequest(BaseModel):
    platform: PlatformName
    items: list[JobListingItem] = Field(default_factory=list)


class PrefilterResponse(BaseModel):
    already_seen_ids: list[str] = Field(default_factory=list)
    rejected_ids: list[str] = Field(default_factory=list)
    candidate_ids: list[str] = Field(default_factory=list)


class EvaluationResult(BaseModel):
    is_match: bool
    category: str = "Excluded"
    score: int = Field(ge=0, le=10)
    summary_ar: str = ""
    reason_ar: str = ""
    provider: str = "unknown"


class IngestRequest(BaseModel):
    platform: PlatformName
    items: list[JobDetailItem] = Field(default_factory=list)


class IngestItemOutcome(BaseModel):
    external_id: str
    title: str
    status: str
    score: int = 0
    category: str = ""
    reason_ar: str = ""
    notified: bool = False


class IngestResponse(BaseModel):
    processed: int
    notified: int
    rejected: int
    outcomes: list[IngestItemOutcome] = Field(default_factory=list)


class SystemAlertRequest(BaseModel):
    platform: PlatformName
    alert_key: str
    title: str
    details: str
