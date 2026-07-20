"""SQLite persistence for point-in-time evidence, metrics and relations."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

from .models import EvidenceRecord, IndustryRelation, MetricObservation, ResearchSnapshot, utc_now_iso


class EvidenceStore:
    """Small, dependency-free persistence layer suitable for local research projects."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def _initialize(self) -> None:
        schema = """
        CREATE TABLE IF NOT EXISTS evidence (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            excerpt TEXT NOT NULL,
            entity TEXT NOT NULL,
            evidence_type TEXT NOT NULL,
            published_at TEXT,
            observed_at TEXT NOT NULL,
            confidence REAL NOT NULL CHECK(confidence >= 0 AND confidence <= 1),
            metadata_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_evidence_entity ON evidence(entity);
        CREATE INDEX IF NOT EXISTS idx_evidence_published ON evidence(published_at);
        CREATE INDEX IF NOT EXISTS idx_evidence_observed ON evidence(observed_at);

        CREATE TABLE IF NOT EXISTS metrics (
            id TEXT PRIMARY KEY,
            entity TEXT NOT NULL,
            metric_name TEXT NOT NULL,
            value REAL NOT NULL,
            unit TEXT NOT NULL,
            period TEXT NOT NULL,
            evidence_id TEXT NOT NULL REFERENCES evidence(id),
            raw_value TEXT NOT NULL,
            as_of TEXT,
            published_at TEXT,
            confidence REAL NOT NULL CHECK(confidence >= 0 AND confidence <= 1),
            metadata_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_metrics_key ON metrics(entity, metric_name, period);

        CREATE TABLE IF NOT EXISTS relations (
            id TEXT PRIMARY KEY,
            subject TEXT NOT NULL,
            predicate TEXT NOT NULL,
            object TEXT NOT NULL,
            evidence_id TEXT NOT NULL REFERENCES evidence(id),
            valid_from TEXT,
            valid_to TEXT,
            confidence REAL NOT NULL CHECK(confidence >= 0 AND confidence <= 1),
            metadata_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_relations_subject ON relations(subject);
        CREATE INDEX IF NOT EXISTS idx_relations_object ON relations(object);

        CREATE TABLE IF NOT EXISTS snapshots (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            metadata_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS snapshot_items (
            snapshot_id TEXT NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
            item_type TEXT NOT NULL CHECK(item_type IN ('evidence', 'metric', 'relation')),
            item_id TEXT NOT NULL,
            PRIMARY KEY(snapshot_id, item_type, item_id)
        );
        """
        with self._connect() as connection:
            connection.executescript(schema)

    @staticmethod
    def _metadata(value: Any) -> str:
        return json.dumps(value or {}, ensure_ascii=False, sort_keys=True, default=str)

    @staticmethod
    def _decode_metadata(value: str) -> dict[str, Any]:
        return json.loads(value) if value else {}

    def upsert_evidence(self, record: EvidenceRecord) -> EvidenceRecord:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    confidence=MAX(evidence.confidence, excluded.confidence),
                    metadata_json=excluded.metadata_json
                """,
                (
                    record.id,
                    record.title,
                    record.url,
                    record.excerpt,
                    record.entity,
                    record.evidence_type,
                    record.published_at,
                    record.observed_at,
                    record.confidence,
                    self._metadata(record.metadata),
                ),
            )
        return record

    def add_metric(self, metric: MetricObservation) -> MetricObservation:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO metrics VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    metric.id,
                    metric.entity,
                    metric.metric_name,
                    metric.value,
                    metric.unit,
                    metric.period,
                    metric.evidence_id,
                    metric.raw_value,
                    metric.as_of,
                    metric.published_at,
                    metric.confidence,
                    self._metadata(metric.metadata),
                ),
            )
        return metric

    def add_relation(self, relation: IndustryRelation) -> IndustryRelation:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO relations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    relation.id,
                    relation.subject,
                    relation.predicate,
                    relation.object,
                    relation.evidence_id,
                    relation.valid_from,
                    relation.valid_to,
                    relation.confidence,
                    self._metadata(relation.metadata),
                ),
            )
        return relation

    def get_evidence(self, evidence_id: str) -> Optional[EvidenceRecord]:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM evidence WHERE id = ?", (evidence_id,)).fetchone()
        return self._evidence_from_row(row) if row else None

    def list_evidence(self, entity: Optional[str] = None) -> list[EvidenceRecord]:
        query = "SELECT * FROM evidence"
        params: tuple[Any, ...] = ()
        if entity is not None:
            query += " WHERE entity = ?"
            params = (entity,)
        query += " ORDER BY COALESCE(published_at, observed_at), id"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._evidence_from_row(row) for row in rows]

    def list_metrics(self, entity: Optional[str] = None) -> list[MetricObservation]:
        query = "SELECT * FROM metrics"
        params: tuple[Any, ...] = ()
        if entity is not None:
            query += " WHERE entity = ?"
            params = (entity,)
        query += " ORDER BY entity, metric_name, period, id"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._metric_from_row(row) for row in rows]

    def list_relations(self, entity: Optional[str] = None) -> list[IndustryRelation]:
        query = "SELECT * FROM relations"
        params: tuple[Any, ...] = ()
        if entity is not None:
            query += " WHERE subject = ? OR object = ?"
            params = (entity, entity)
        query += " ORDER BY subject, predicate, object, id"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._relation_from_row(row) for row in rows]

    def create_snapshot(
        self,
        name: str,
        *,
        created_at: Optional[str] = None,
        evidence_ids: Optional[Iterable[str]] = None,
        metric_ids: Optional[Iterable[str]] = None,
        relation_ids: Optional[Iterable[str]] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ResearchSnapshot:
        evidence = tuple(sorted(evidence_ids or (item.id for item in self.list_evidence())))
        metrics = tuple(sorted(metric_ids or (item.id for item in self.list_metrics())))
        relations = tuple(sorted(relation_ids or (item.id for item in self.list_relations())))
        snapshot = ResearchSnapshot(
            name=name,
            created_at=created_at or utc_now_iso(),
            evidence_ids=evidence,
            metric_ids=metrics,
            relation_ids=relations,
            metadata=metadata or {},
        )
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO snapshots VALUES (?, ?, ?, ?)",
                (snapshot.id, snapshot.name, snapshot.created_at, self._metadata(snapshot.metadata)),
            )
            for item_type, item_ids in (
                ("evidence", snapshot.evidence_ids),
                ("metric", snapshot.metric_ids),
                ("relation", snapshot.relation_ids),
            ):
                connection.executemany(
                    "INSERT INTO snapshot_items VALUES (?, ?, ?)",
                    ((snapshot.id, item_type, item_id) for item_id in item_ids),
                )
        return snapshot

    def get_snapshot(self, snapshot_id: str) -> Optional[ResearchSnapshot]:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM snapshots WHERE id = ?", (snapshot_id,)).fetchone()
            if row is None:
                return None
            item_rows = connection.execute(
                "SELECT item_type, item_id FROM snapshot_items WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchall()
        grouped = {"evidence": [], "metric": [], "relation": []}
        for item in item_rows:
            grouped[item["item_type"]].append(item["item_id"])
        return ResearchSnapshot(
            id=row["id"],
            name=row["name"],
            created_at=row["created_at"],
            evidence_ids=tuple(sorted(grouped["evidence"])),
            metric_ids=tuple(sorted(grouped["metric"])),
            relation_ids=tuple(sorted(grouped["relation"])),
            metadata=self._decode_metadata(row["metadata_json"]),
        )

    def snapshot_records(
        self, snapshot_id: str
    ) -> tuple[list[EvidenceRecord], list[MetricObservation], list[IndustryRelation]]:
        snapshot = self.get_snapshot(snapshot_id)
        if snapshot is None:
            raise KeyError(f"snapshot not found: {snapshot_id}")
        with self._connect() as connection:
            evidence_rows = self._rows_by_ids(connection, "evidence", snapshot.evidence_ids)
            metric_rows = self._rows_by_ids(connection, "metrics", snapshot.metric_ids)
            relation_rows = self._rows_by_ids(connection, "relations", snapshot.relation_ids)
        return (
            [self._evidence_from_row(row) for row in evidence_rows],
            [self._metric_from_row(row) for row in metric_rows],
            [self._relation_from_row(row) for row in relation_rows],
        )

    @staticmethod
    def _rows_by_ids(
        connection: sqlite3.Connection, table: str, item_ids: tuple[str, ...]
    ) -> list[sqlite3.Row]:
        if not item_ids:
            return []
        placeholders = ",".join("?" for _ in item_ids)
        return connection.execute(
            f"SELECT * FROM {table} WHERE id IN ({placeholders}) ORDER BY id", item_ids
        ).fetchall()

    def _evidence_from_row(self, row: sqlite3.Row) -> EvidenceRecord:
        return EvidenceRecord(
            id=row["id"],
            title=row["title"],
            url=row["url"],
            excerpt=row["excerpt"],
            entity=row["entity"],
            evidence_type=row["evidence_type"],
            published_at=row["published_at"],
            observed_at=row["observed_at"],
            confidence=row["confidence"],
            metadata=self._decode_metadata(row["metadata_json"]),
        )

    def _metric_from_row(self, row: sqlite3.Row) -> MetricObservation:
        return MetricObservation(
            id=row["id"],
            entity=row["entity"],
            metric_name=row["metric_name"],
            value=row["value"],
            unit=row["unit"],
            period=row["period"],
            evidence_id=row["evidence_id"],
            raw_value=row["raw_value"],
            as_of=row["as_of"],
            published_at=row["published_at"],
            confidence=row["confidence"],
            metadata=self._decode_metadata(row["metadata_json"]),
        )

    def _relation_from_row(self, row: sqlite3.Row) -> IndustryRelation:
        return IndustryRelation(
            id=row["id"],
            subject=row["subject"],
            predicate=row["predicate"],
            object=row["object"],
            evidence_id=row["evidence_id"],
            valid_from=row["valid_from"],
            valid_to=row["valid_to"],
            confidence=row["confidence"],
            metadata=self._decode_metadata(row["metadata_json"]),
        )
