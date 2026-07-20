"""Integration layer between FinSight's memory objects and FinChain modules."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from .diff import SnapshotDiff, SnapshotDiffer
from .extractor import MetricExtractor, MetricSchema
from .graph import IndustryGraph
from .models import EvidenceRecord, IndustryRelation, MetricObservation, ResearchSnapshot
from .store import EvidenceStore


class FinSightMemoryAdapter:
    """Convert FinSight ToolResult/SearchResult/ClickResult objects into evidence."""

    URL_PATTERN = re.compile(r"https?://[^\s]+")

    def __init__(self, store: EvidenceStore):
        self.store = store

    def ingest(self, memory_or_items: Any, *, entity: str = "") -> list[EvidenceRecord]:
        items = getattr(memory_or_items, "data", memory_or_items)
        output: list[EvidenceRecord] = []
        for item in items:
            record = self.from_item(item, entity=entity)
            if record is not None:
                self.store.upsert_evidence(record)
                output.append(record)
        return output

    def from_item(self, item: Any, *, entity: str = "") -> Optional[EvidenceRecord]:
        title = str(getattr(item, "name", "") or type(item).__name__).strip()
        data = getattr(item, "data", None)
        description = str(getattr(item, "description", "") or "")
        excerpt = self._stringify(data).strip() or description.strip()
        if not excerpt:
            return None
        url = str(getattr(item, "link", "") or "").strip()
        source = str(getattr(item, "source", "") or "")
        if not url:
            match = self.URL_PATTERN.search(source)
            url = match.group(0).rstrip("),.;") if match else ""
        class_name = type(item).__name__.lower()
        if "searchresult" in class_name:
            evidence_type = "search_snippet"
        elif "clickresult" in class_name:
            evidence_type = "web_document"
        else:
            evidence_type = "tool_result"
        return EvidenceRecord(
            title=title,
            url=url,
            excerpt=excerpt,
            entity=entity,
            evidence_type=evidence_type,
            metadata={"finsight_type": type(item).__name__, "description": description, "source": source},
        )

    @staticmethod
    def _stringify(data: Any) -> str:
        if data is None:
            return ""
        if hasattr(data, "to_json"):
            try:
                return data.to_json(force_ascii=False, orient="records")
            except (TypeError, ValueError):
                pass
        return str(data)


class FinChainWorkspace:
    """High-level facade used by the CLI, notebooks and future Agent tools."""

    def __init__(self, db_path: str | Path, schema: Optional[MetricSchema] = None):
        self.store = EvidenceStore(db_path)
        self.schema = schema
        self.metric_extractor = MetricExtractor(schema) if schema else None
        self.adapter = FinSightMemoryAdapter(self.store)

    def ingest_evidence(
        self,
        record: EvidenceRecord,
        *,
        extract_metrics: bool = True,
        entity: Optional[str] = None,
        period: Optional[str] = None,
    ) -> tuple[EvidenceRecord, list[MetricObservation]]:
        self.store.upsert_evidence(record)
        metrics: list[MetricObservation] = []
        if extract_metrics and self.metric_extractor is not None:
            metrics = self.metric_extractor.extract(
                record.excerpt,
                evidence=record,
                entity=entity,
                period=period,
            )
            for metric in metrics:
                self.store.add_metric(metric)
        return record, metrics

    def ingest_structured_bundle(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        evidence_payload = dict(payload.get("evidence") or payload)
        metric_payloads = evidence_payload.pop("metrics", payload.get("metrics", ()))
        relation_payloads = evidence_payload.pop("relations", payload.get("relations", ()))
        evidence = EvidenceRecord(**evidence_payload)
        self.store.upsert_evidence(evidence)

        metrics: list[MetricObservation]
        if metric_payloads and self.metric_extractor is not None:
            metrics = self.metric_extractor.validate_candidates(metric_payloads, evidence=evidence)
        else:
            metrics = [
                MetricObservation(evidence_id=evidence.id, **dict(item)) for item in metric_payloads
            ]
        for metric in metrics:
            self.store.add_metric(metric)

        relations = [
            IndustryRelation(evidence_id=evidence.id, **dict(item)) for item in relation_payloads
        ]
        for relation in relations:
            self.store.add_relation(relation)
        return {"evidence": evidence, "metrics": metrics, "relations": relations}

    def add_relations(
        self, evidence_id: str, relations: Iterable[Mapping[str, Any]]
    ) -> list[IndustryRelation]:
        output = [IndustryRelation(evidence_id=evidence_id, **dict(item)) for item in relations]
        for relation in output:
            self.store.add_relation(relation)
        return output

    def snapshot(self, name: str, **kwargs: Any) -> ResearchSnapshot:
        return self.store.create_snapshot(name, **kwargs)

    def diff(self, previous_snapshot_id: str, current_snapshot_id: str) -> SnapshotDiff:
        return SnapshotDiffer(self.store).compare(previous_snapshot_id, current_snapshot_id)

    def graph(self, *, entity: Optional[str] = None) -> IndustryGraph:
        return IndustryGraph(self.store.list_relations(entity=entity))
