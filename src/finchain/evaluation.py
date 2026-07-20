"""Reproducible evaluation utilities for extraction and relation quality."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable

from .models import EvidenceRecord, IndustryRelation, MetricObservation


@dataclass(frozen=True)
class PRFScore:
    true_positive: int
    false_positive: int
    false_negative: int

    @property
    def precision(self) -> float:
        denominator = self.true_positive + self.false_positive
        return self.true_positive / denominator if denominator else 0.0

    @property
    def recall(self) -> float:
        denominator = self.true_positive + self.false_negative
        return self.true_positive / denominator if denominator else 0.0

    @property
    def f1(self) -> float:
        denominator = self.precision + self.recall
        return 2 * self.precision * self.recall / denominator if denominator else 0.0

    def to_dict(self) -> dict:
        return {**asdict(self), "precision": self.precision, "recall": self.recall, "f1": self.f1}


@dataclass(frozen=True)
class EvaluationReport:
    metrics: PRFScore
    relations: PRFScore
    citation_completeness: float
    evidence_count: int

    def to_dict(self) -> dict:
        return {
            "metrics": self.metrics.to_dict(),
            "relations": self.relations.to_dict(),
            "citation_completeness": self.citation_completeness,
            "evidence_count": self.evidence_count,
        }


class FinChainEvaluator:
    def evaluate(
        self,
        *,
        predicted_metrics: Iterable[MetricObservation],
        gold_metrics: Iterable[MetricObservation],
        predicted_relations: Iterable[IndustryRelation] = (),
        gold_relations: Iterable[IndustryRelation] = (),
        evidence: Iterable[EvidenceRecord] = (),
        numeric_tolerance: float = 1e-6,
    ) -> EvaluationReport:
        predicted_metric_keys = {
            self._metric_key(item, numeric_tolerance) for item in predicted_metrics
        }
        gold_metric_keys = {self._metric_key(item, numeric_tolerance) for item in gold_metrics}
        predicted_relation_keys = {self._relation_key(item) for item in predicted_relations}
        gold_relation_keys = {self._relation_key(item) for item in gold_relations}
        evidence_list = list(evidence)
        complete_citations = sum(bool(item.url.strip() and item.excerpt.strip()) for item in evidence_list)
        return EvaluationReport(
            metrics=self._score(predicted_metric_keys, gold_metric_keys),
            relations=self._score(predicted_relation_keys, gold_relation_keys),
            citation_completeness=(complete_citations / len(evidence_list) if evidence_list else 0.0),
            evidence_count=len(evidence_list),
        )

    @staticmethod
    def _score(predicted: set, gold: set) -> PRFScore:
        return PRFScore(
            true_positive=len(predicted & gold),
            false_positive=len(predicted - gold),
            false_negative=len(gold - predicted),
        )

    @staticmethod
    def _metric_key(item: MetricObservation, tolerance: float) -> tuple:
        value = round(item.value / tolerance) if tolerance > 0 else item.value
        return item.entity, item.metric_name, item.period, item.unit, value

    @staticmethod
    def _relation_key(item: IndustryRelation) -> tuple[str, str, str]:
        return item.subject, item.predicate, item.object
