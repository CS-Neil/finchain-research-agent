from src.finchain.evaluation import FinChainEvaluator
from src.finchain.models import EvidenceRecord, IndustryRelation, MetricObservation
from src.finchain.store import EvidenceStore
from src.finchain.workflow import FinSightMemoryAdapter


class DummyToolResult:
    def __init__(self):
        self.name = "网页标题"
        self.description = "网页摘要"
        self.data = "完整原文"
        self.link = "https://example.com/source"
        self.source = "URL: https://example.com/source"


def test_finsight_memory_adapter(tmp_path):
    store = EvidenceStore(tmp_path / "evidence.db")
    records = FinSightMemoryAdapter(store).ingest([DummyToolResult()], entity="公司A")
    assert len(records) == 1
    assert records[0].url == "https://example.com/source"
    assert store.list_evidence() == records


def test_evaluator_reports_prf_and_citation_completeness():
    evidence = EvidenceRecord(title="A", url="https://example.com", excerpt="原文")
    gold_metric = MetricObservation("公司A", "capex", 100, "亿元", "2025年", evidence.id)
    wrong_metric = MetricObservation("公司A", "capex", 90, "亿元", "2025年", evidence.id)
    relation = IndustryRelation("公司A", "供应", "GPU", evidence.id)
    report = FinChainEvaluator().evaluate(
        predicted_metrics=[gold_metric, wrong_metric],
        gold_metrics=[gold_metric],
        predicted_relations=[relation],
        gold_relations=[relation],
        evidence=[evidence],
    )
    assert report.metrics.precision == 0.5
    assert report.metrics.recall == 1.0
    assert report.relations.f1 == 1.0
    assert report.citation_completeness == 1.0
