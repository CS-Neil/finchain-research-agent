from src.finchain.diff import SnapshotDiffer
from src.finchain.graph import IndustryGraph
from src.finchain.models import EvidenceRecord, IndustryRelation, MetricObservation
from src.finchain.store import EvidenceStore


def test_snapshot_diff_tracks_new_evidence_metric_change_and_relation(tmp_path):
    store = EvidenceStore(tmp_path / "evidence.db")
    first_evidence = store.upsert_evidence(
        EvidenceRecord(
            title="第一期",
            url="https://example.com/1",
            excerpt="CAPEX 100亿元",
            entity="公司A",
            published_at="2026-01-01",
        )
    )
    first_metric = store.add_metric(
        MetricObservation(
            entity="公司A",
            metric_name="capex",
            value=100,
            unit="亿元",
            period="2025年",
            evidence_id=first_evidence.id,
            published_at="2026-01-01",
        )
    )
    first_snapshot = store.create_snapshot("week-1", created_at="2026-01-02")

    second_evidence = store.upsert_evidence(
        EvidenceRecord(
            title="第二期",
            url="https://example.com/2",
            excerpt="CAPEX修订为120亿元",
            entity="公司A",
            published_at="2026-01-08",
        )
    )
    second_metric = store.add_metric(
        MetricObservation(
            entity="公司A",
            metric_name="capex",
            value=120,
            unit="亿元",
            period="2025年",
            evidence_id=second_evidence.id,
            published_at="2026-01-08",
        )
    )
    relation = store.add_relation(
        IndustryRelation(
            subject="公司A",
            predicate="供应",
            object="GPU",
            evidence_id=second_evidence.id,
        )
    )
    second_snapshot = store.create_snapshot("week-2", created_at="2026-01-09")

    diff = SnapshotDiffer(store).compare(first_snapshot.id, second_snapshot.id)
    assert diff.new_evidence == (second_evidence,)
    assert second_metric in diff.added_metrics
    assert diff.metric_changes[0].absolute_change == 20
    assert diff.added_relations == (relation,)
    assert "100亿元 → 120亿元" in diff.to_markdown()
    assert first_metric not in diff.removed_metrics


def test_industry_graph_queries_and_mermaid():
    relations = [
        IndustryRelation("公司A", "供应", "GPU", "ev1"),
        IndustryRelation("GPU", "应用于", "AI服务器", "ev2"),
    ]
    graph = IndustryGraph(relations)
    assert graph.successors("公司A") == ["GPU"]
    assert graph.predecessors("AI服务器") == ["GPU"]
    assert graph.shortest_path("公司A", "AI服务器") == ["公司A", "GPU", "AI服务器"]
    assert '公司A' in graph.to_mermaid()
