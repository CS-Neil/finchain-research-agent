"""Period-over-period research snapshot comparison."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .models import EvidenceRecord, IndustryRelation, MetricObservation
from .store import EvidenceStore


@dataclass(frozen=True)
class MetricChange:
    entity: str
    metric_name: str
    period: str
    unit: str
    previous_value: float
    current_value: float
    previous_evidence_id: str
    current_evidence_id: str

    @property
    def absolute_change(self) -> float:
        return self.current_value - self.previous_value

    @property
    def percentage_change(self) -> float | None:
        if self.previous_value == 0:
            return None
        return self.absolute_change / abs(self.previous_value)


@dataclass(frozen=True)
class SnapshotDiff:
    previous_snapshot_id: str
    current_snapshot_id: str
    new_evidence: tuple[EvidenceRecord, ...] = ()
    removed_evidence: tuple[EvidenceRecord, ...] = ()
    added_metrics: tuple[MetricObservation, ...] = ()
    removed_metrics: tuple[MetricObservation, ...] = ()
    metric_changes: tuple[MetricChange, ...] = ()
    added_relations: tuple[IndustryRelation, ...] = ()
    removed_relations: tuple[IndustryRelation, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_markdown(self) -> str:
        lines = ["# 研究变化摘要", ""]
        lines.extend(self._section("新增证据", [f"[{item.title}]({item.url})" for item in self.new_evidence]))
        metric_lines = []
        for item in self.metric_changes:
            change = f"{item.absolute_change:+g}{item.unit}"
            if item.percentage_change is not None:
                change += f"（{item.percentage_change:+.1%}）"
            metric_lines.append(
                f"{item.entity} / {item.metric_name} / {item.period}: "
                f"{item.previous_value:g}{item.unit} → {item.current_value:g}{item.unit}，变化 {change}"
            )
        lines.extend(self._section("指标变化", metric_lines))
        lines.extend(
            self._section(
                "新增产业链关系",
                [f"{item.subject} —{item.predicate}→ {item.object}" for item in self.added_relations],
            )
        )
        lines.extend(
            self._section(
                "失效或移除的产业链关系",
                [f"{item.subject} —{item.predicate}→ {item.object}" for item in self.removed_relations],
            )
        )
        return "\n".join(lines).rstrip() + "\n"

    @staticmethod
    def _section(title: str, items: list[str]) -> list[str]:
        lines = [f"## {title}", ""]
        lines.extend([f"- {item}" for item in items] or ["- 无"])
        lines.append("")
        return lines


class SnapshotDiffer:
    def __init__(self, store: EvidenceStore):
        self.store = store

    def compare(self, previous_snapshot_id: str, current_snapshot_id: str) -> SnapshotDiff:
        previous_evidence, previous_metrics, previous_relations = self.store.snapshot_records(previous_snapshot_id)
        current_evidence, current_metrics, current_relations = self.store.snapshot_records(current_snapshot_id)

        previous_evidence_by_id = {item.id: item for item in previous_evidence}
        current_evidence_by_id = {item.id: item for item in current_evidence}

        previous_metric_groups = self._latest_metric_groups(previous_metrics)
        current_metric_groups = self._latest_metric_groups(current_metrics)
        metric_changes: list[MetricChange] = []
        for key in sorted(previous_metric_groups.keys() & current_metric_groups.keys()):
            previous = previous_metric_groups[key]
            current = current_metric_groups[key]
            if previous.value != current.value:
                metric_changes.append(
                    MetricChange(
                        entity=current.entity,
                        metric_name=current.metric_name,
                        period=current.period,
                        unit=current.unit,
                        previous_value=previous.value,
                        current_value=current.value,
                        previous_evidence_id=previous.evidence_id,
                        current_evidence_id=current.evidence_id,
                    )
                )

        previous_relations_by_key = {self._relation_key(item): item for item in previous_relations}
        current_relations_by_key = {self._relation_key(item): item for item in current_relations}

        previous_metric_ids = {item.id for item in previous_metrics}
        current_metric_ids = {item.id for item in current_metrics}
        return SnapshotDiff(
            previous_snapshot_id=previous_snapshot_id,
            current_snapshot_id=current_snapshot_id,
            new_evidence=tuple(current_evidence_by_id[item] for item in sorted(current_evidence_by_id.keys() - previous_evidence_by_id.keys())),
            removed_evidence=tuple(previous_evidence_by_id[item] for item in sorted(previous_evidence_by_id.keys() - current_evidence_by_id.keys())),
            added_metrics=tuple(item for item in current_metrics if item.id not in previous_metric_ids),
            removed_metrics=tuple(item for item in previous_metrics if item.id not in current_metric_ids),
            metric_changes=tuple(metric_changes),
            added_relations=tuple(
                current_relations_by_key[key]
                for key in sorted(current_relations_by_key.keys() - previous_relations_by_key.keys())
            ),
            removed_relations=tuple(
                previous_relations_by_key[key]
                for key in sorted(previous_relations_by_key.keys() - current_relations_by_key.keys())
            ),
        )

    @staticmethod
    def _metric_key(item: MetricObservation) -> tuple[str, str, str, str]:
        return item.entity, item.metric_name, item.period, item.unit

    def _latest_metric_groups(
        self, metrics: list[MetricObservation]
    ) -> dict[tuple[str, str, str, str], MetricObservation]:
        output: dict[tuple[str, str, str, str], MetricObservation] = {}
        for item in metrics:
            key = self._metric_key(item)
            current = output.get(key)
            if current is None or self._metric_sort_key(item) > self._metric_sort_key(current):
                output[key] = item
        return output

    @staticmethod
    def _metric_sort_key(item: MetricObservation) -> tuple[str, str]:
        return item.published_at or item.as_of or "", item.id

    @staticmethod
    def _relation_key(item: IndustryRelation) -> tuple[str, str, str]:
        return item.subject, item.predicate, item.object
