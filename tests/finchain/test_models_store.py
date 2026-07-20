from src.finchain.models import EvidenceRecord, IndustryRelation, MetricObservation
from src.finchain.store import EvidenceStore


def test_store_round_trip_and_snapshot(tmp_path):
    store = EvidenceStore(tmp_path / "evidence.db")
    evidence = store.upsert_evidence(
        EvidenceRecord(
            title="公告",
            url="https://example.com/a",
            excerpt="2025年资本开支达到100亿元。",
            entity="公司A",
            published_at="2026-01-01",
        )
    )
    metric = store.add_metric(
        MetricObservation(
            entity="公司A",
            metric_name="capex",
            value=100,
            unit="亿元",
            period="2025年",
            evidence_id=evidence.id,
        )
    )
    relation = store.add_relation(
        IndustryRelation(
            subject="公司A",
            predicate="供应",
            object="GPU",
            evidence_id=evidence.id,
        )
    )

    snapshot = store.create_snapshot("week-1", created_at="2026-01-02T00:00:00+00:00")
    restored = store.get_snapshot(snapshot.id)
    assert restored == snapshot
    evidence_rows, metrics, relations = store.snapshot_records(snapshot.id)
    assert evidence_rows == [evidence]
    assert metrics == [metric]
    assert relations == [relation]


def test_evidence_id_is_stable():
    payload = dict(title="A", url="https://example.com", excerpt="same content")
    first = EvidenceRecord(**payload)
    second = EvidenceRecord(**payload)
    assert first.id == second.id
