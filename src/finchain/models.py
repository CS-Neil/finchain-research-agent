"""Domain models for traceable, point-in-time industry research."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def stable_id(prefix: str, *parts: Any) -> str:
    canonical = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]
    return f"{prefix}_{digest}"


@dataclass(frozen=True)
class EvidenceRecord:
    """A source excerpt captured at a known point in time."""

    title: str
    url: str
    excerpt: str
    entity: str = ""
    evidence_type: str = "document"
    published_at: Optional[str] = None
    observed_at: str = field(default_factory=utc_now_iso)
    confidence: float = 1.0
    metadata: Mapping[str, Any] = field(default_factory=dict)
    id: str = ""

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("evidence title must not be empty")
        if not self.excerpt.strip():
            raise ValueError("evidence excerpt must not be empty")
        if not 0 <= self.confidence <= 1:
            raise ValueError("evidence confidence must be between 0 and 1")
        if not self.id:
            object.__setattr__(
                self,
                "id",
                stable_id("ev", self.url, self.excerpt, self.published_at, self.entity),
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MetricObservation:
    """A structured metric tied back to supporting evidence."""

    entity: str
    metric_name: str
    value: float
    unit: str
    period: str
    evidence_id: str
    raw_value: str = ""
    as_of: Optional[str] = None
    published_at: Optional[str] = None
    confidence: float = 1.0
    metadata: Mapping[str, Any] = field(default_factory=dict)
    id: str = ""

    def __post_init__(self) -> None:
        if not self.entity.strip() or not self.metric_name.strip():
            raise ValueError("metric entity and metric_name must not be empty")
        if not self.evidence_id.strip():
            raise ValueError("metric evidence_id must not be empty")
        if not 0 <= self.confidence <= 1:
            raise ValueError("metric confidence must be between 0 and 1")
        if not self.id:
            object.__setattr__(
                self,
                "id",
                stable_id(
                    "met",
                    self.entity,
                    self.metric_name,
                    self.period,
                    self.value,
                    self.unit,
                    self.evidence_id,
                ),
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class IndustryRelation:
    """A directed, evidence-backed relation in the industry chain."""

    subject: str
    predicate: str
    object: str
    evidence_id: str
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None
    confidence: float = 1.0
    metadata: Mapping[str, Any] = field(default_factory=dict)
    id: str = ""

    def __post_init__(self) -> None:
        if not self.subject.strip() or not self.predicate.strip() or not self.object.strip():
            raise ValueError("relation subject, predicate and object must not be empty")
        if not self.evidence_id.strip():
            raise ValueError("relation evidence_id must not be empty")
        if not 0 <= self.confidence <= 1:
            raise ValueError("relation confidence must be between 0 and 1")
        if not self.id:
            object.__setattr__(
                self,
                "id",
                stable_id(
                    "rel",
                    self.subject,
                    self.predicate,
                    self.object,
                    self.valid_from,
                    self.valid_to,
                    self.evidence_id,
                ),
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ResearchSnapshot:
    """An immutable set of research facts used for period-over-period diffs."""

    name: str
    created_at: str
    evidence_ids: tuple[str, ...] = ()
    metric_ids: tuple[str, ...] = ()
    relation_ids: tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)
    id: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("snapshot name must not be empty")
        if not self.id:
            object.__setattr__(
                self,
                "id",
                stable_id(
                    "snap",
                    self.name,
                    self.created_at,
                    self.evidence_ids,
                    self.metric_ids,
                    self.relation_ids,
                ),
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
