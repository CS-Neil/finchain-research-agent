"""Schema-driven metric extraction with deterministic validation."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

import yaml

from .models import EvidenceRecord, MetricObservation


@dataclass(frozen=True)
class MetricDefinition:
    name: str
    aliases: tuple[str, ...]
    allowed_units: tuple[str, ...] = ()
    description: str = ""
    patterns: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MetricDefinition":
        aliases = payload.get("aliases") or (payload["name"],)
        return cls(
            name=str(payload["name"]),
            aliases=tuple(str(item) for item in aliases),
            allowed_units=tuple(str(item) for item in payload.get("allowed_units", ())),
            description=str(payload.get("description", "")),
            patterns=tuple(str(item) for item in payload.get("patterns", ())),
        )


@dataclass(frozen=True)
class MetricSchema:
    metrics: tuple[MetricDefinition, ...]
    default_period: str = "unknown"
    entity_aliases: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MetricSchema":
        aliases = {
            str(entity): tuple(str(item) for item in names)
            for entity, names in (payload.get("entity_aliases") or {}).items()
        }
        return cls(
            metrics=tuple(MetricDefinition.from_dict(item) for item in payload.get("metrics", ())),
            default_period=str(payload.get("default_period", "unknown")),
            entity_aliases=aliases,
        )

    @classmethod
    def from_yaml(cls, path: str | Path) -> "MetricSchema":
        with Path(path).open("r", encoding="utf-8") as handle:
            return cls.from_dict(yaml.safe_load(handle) or {})


class MetricExtractor:
    """Extract metrics using an explicit schema and conservative text rules.

    The extractor is intentionally deterministic. An LLM can produce candidate
    observations, but this layer remains useful as a reproducible baseline and
    validator for the project evaluation set.
    """

    NUMBER = r"(?P<value>[+-]?\d+(?:,\d{3})*(?:\.\d+)?)"
    UNIT = r"(?P<unit>万亿元|亿元|万元|千万元|百万美元|亿美元|万美元|元|亿|万|%|％|台|套|张|个|家|MW|GW|TB|GB)?"
    PERIOD_PATTERNS = (
        re.compile(r"(?P<period>20\d{2}年(?:上半年|下半年|全年|Q[1-4]|[一二三四]季度)?)", re.I),
        re.compile(r"(?P<period>20\d{2}(?:Q[1-4]|H[12]|FY)?)", re.I),
    )

    def __init__(self, schema: MetricSchema):
        self.schema = schema

    def extract(
        self,
        text: str,
        *,
        evidence: EvidenceRecord,
        entity: Optional[str] = None,
        period: Optional[str] = None,
    ) -> list[MetricObservation]:
        if not text.strip():
            return []
        # An explicit entity wins. Otherwise prefer a company detected from the
        # schema before falling back to the broader evidence/research entity.
        resolved_entity = entity if entity is not None else (self._detect_entity(text) or evidence.entity)
        if not resolved_entity:
            raise ValueError("entity is required when it cannot be inferred from the schema")

        observations: list[MetricObservation] = []
        seen: set[tuple[str, float, str, str]] = set()
        for segment in self._segments(text):
            for definition in self.schema.metrics:
                match = self._match_definition(segment, definition)
                if match is None:
                    continue
                value = float(match.group("value").replace(",", ""))
                unit = (match.groupdict().get("unit") or "").replace("％", "%")
                if definition.allowed_units and unit not in definition.allowed_units:
                    continue
                resolved_period = period or self._detect_period(segment) or self.schema.default_period
                key = (definition.name, value, unit, resolved_period)
                if key in seen:
                    continue
                seen.add(key)
                observations.append(
                    MetricObservation(
                        entity=resolved_entity,
                        metric_name=definition.name,
                        value=value,
                        unit=unit,
                        period=resolved_period,
                        evidence_id=evidence.id,
                        raw_value=match.group(0),
                        published_at=evidence.published_at,
                        confidence=evidence.confidence,
                        metadata={"segment": segment, "extractor": "schema_regex_v1"},
                    )
                )
        return observations

    def validate_candidates(
        self,
        candidates: Iterable[Mapping[str, Any]],
        *,
        evidence: EvidenceRecord,
    ) -> list[MetricObservation]:
        """Validate structured candidates returned by an LLM or external parser."""

        definitions = {item.name: item for item in self.schema.metrics}
        output: list[MetricObservation] = []
        for candidate in candidates:
            name = str(candidate.get("metric_name", ""))
            definition = definitions.get(name)
            if definition is None:
                continue
            unit = str(candidate.get("unit", ""))
            if definition.allowed_units and unit not in definition.allowed_units:
                continue
            try:
                value = float(candidate["value"])
                confidence = float(candidate.get("confidence", evidence.confidence))
            except (KeyError, TypeError, ValueError):
                continue
            if not 0 <= confidence <= 1:
                continue
            entity = str(candidate.get("entity") or evidence.entity)
            if not entity:
                continue
            output.append(
                MetricObservation(
                    entity=entity,
                    metric_name=name,
                    value=value,
                    unit=unit,
                    period=str(candidate.get("period") or self.schema.default_period),
                    evidence_id=evidence.id,
                    raw_value=str(candidate.get("raw_value", value)),
                    as_of=candidate.get("as_of"),
                    published_at=candidate.get("published_at") or evidence.published_at,
                    confidence=confidence,
                    metadata={"extractor": "validated_candidate_v1", **dict(candidate.get("metadata") or {})},
                )
            )
        return output

    def _match_definition(self, segment: str, definition: MetricDefinition) -> Optional[re.Match[str]]:
        for pattern in definition.patterns:
            match = re.search(pattern, segment, re.I)
            if match and "value" in match.groupdict():
                return match

        for alias in sorted(definition.aliases, key=len, reverse=True):
            escaped = re.escape(alias)
            patterns = (
                rf"{escaped}[^\d+\-]{{0,24}}{self.NUMBER}\s*{self.UNIT}",
                rf"{self.NUMBER}\s*{self.UNIT}[^，。；;,.]{{0,16}}{escaped}",
            )
            for pattern in patterns:
                match = re.search(pattern, segment, re.I)
                if match:
                    return match
        return None

    def _detect_entity(self, text: str) -> str:
        for entity, aliases in self.schema.entity_aliases.items():
            if entity in text or any(alias in text for alias in aliases):
                return entity
        return ""

    def _detect_period(self, text: str) -> str:
        for pattern in self.PERIOD_PATTERNS:
            match = pattern.search(text)
            if match:
                return match.group("period")
        return ""

    @staticmethod
    def _segments(text: str) -> list[str]:
        return [item.strip() for item in re.split(r"[。！？!？;；\n]+", text) if item.strip()]
