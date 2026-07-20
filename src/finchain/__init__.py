"""FinChain extensions for evidence-driven industry research."""

from .diff import SnapshotDiff, SnapshotDiffer
from .extractor import MetricDefinition, MetricExtractor, MetricSchema
from .graph import IndustryGraph
from .models import EvidenceRecord, IndustryRelation, MetricObservation, ResearchSnapshot
from .store import EvidenceStore
from .workflow import FinChainWorkspace, FinSightMemoryAdapter

__all__ = [
    "EvidenceRecord",
    "EvidenceStore",
    "FinChainWorkspace",
    "FinSightMemoryAdapter",
    "IndustryGraph",
    "IndustryRelation",
    "MetricDefinition",
    "MetricExtractor",
    "MetricObservation",
    "MetricSchema",
    "ResearchSnapshot",
    "SnapshotDiff",
    "SnapshotDiffer",
]
