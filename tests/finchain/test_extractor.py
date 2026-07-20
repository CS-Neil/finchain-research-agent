from src.finchain.extractor import MetricDefinition, MetricExtractor, MetricSchema
from src.finchain.models import EvidenceRecord


def schema():
    return MetricSchema(
        default_period="unknown",
        entity_aliases={"公司A": ("A Corp",)},
        metrics=(
            MetricDefinition("capex", ("资本开支", "CAPEX"), ("亿元",)),
            MetricDefinition("gross_margin", ("毛利率",), ("%",)),
        ),
    )


def test_extracts_multiple_metrics_with_period_and_entity():
    evidence = EvidenceRecord(
        title="公司A公告",
        url="https://example.com",
        excerpt="2025年公司A资本开支达到120亿元；2025年毛利率为35.5%。",
    )
    observations = MetricExtractor(schema()).extract(evidence.excerpt, evidence=evidence)
    assert {(item.metric_name, item.value, item.unit, item.period) for item in observations} == {
        ("capex", 120.0, "亿元", "2025年"),
        ("gross_margin", 35.5, "%", "2025年"),
    }


def test_validates_llm_candidates_and_rejects_unknown_metric():
    evidence = EvidenceRecord(title="A", url="", excerpt="原文", entity="公司A")
    observations = MetricExtractor(schema()).validate_candidates(
        [
            {"metric_name": "capex", "value": "80", "unit": "亿元", "period": "2024年"},
            {"metric_name": "made_up", "value": 1, "unit": "亿元"},
        ],
        evidence=evidence,
    )
    assert len(observations) == 1
    assert observations[0].value == 80
