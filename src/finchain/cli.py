"""Command line interface for the FinChain MVP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .evaluation import FinChainEvaluator
from .extractor import MetricSchema
from .models import EvidenceRecord, IndustryRelation, MetricObservation
from .workflow import FinChainWorkspace


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evidence-driven AI industry research extensions for FinSight")
    parser.add_argument("--db", default=".finchain/evidence.db", help="SQLite evidence database")
    parser.add_argument("--schema", help="Metric schema YAML used during ingestion")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="Initialize the evidence database")

    ingest = subparsers.add_parser("ingest", help="Ingest JSONL evidence bundles")
    ingest.add_argument("file")

    snapshot = subparsers.add_parser("snapshot", help="Create a snapshot of all current records")
    snapshot.add_argument("name")
    snapshot.add_argument("--created-at")

    diff = subparsers.add_parser("diff", help="Compare two snapshot IDs")
    diff.add_argument("previous")
    diff.add_argument("current")
    diff.add_argument("--output")

    graph = subparsers.add_parser("graph", help="Export the industry graph")
    graph.add_argument("--entity")
    graph.add_argument("--format", choices=("mermaid", "json"), default="mermaid")
    graph.add_argument("--output")

    evaluate = subparsers.add_parser("evaluate", help="Evaluate prediction JSON against gold JSON")
    evaluate.add_argument("predictions")
    evaluate.add_argument("gold")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    schema = MetricSchema.from_yaml(args.schema) if args.schema else None
    workspace = FinChainWorkspace(args.db, schema=schema)

    if args.command == "init":
        print(json.dumps({"ok": True, "database": str(Path(args.db))}, ensure_ascii=False))
        return 0
    if args.command == "ingest":
        count = 0
        metric_count = 0
        relation_count = 0
        with Path(args.file).open("r", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                result = workspace.ingest_structured_bundle(json.loads(line))
                count += 1
                metric_count += len(result["metrics"])
                relation_count += len(result["relations"])
        print(
            json.dumps(
                {"ok": True, "evidence": count, "metrics": metric_count, "relations": relation_count},
                ensure_ascii=False,
            )
        )
        return 0
    if args.command == "snapshot":
        snapshot = workspace.snapshot(args.name, created_at=args.created_at)
        print(json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "diff":
        rendered = workspace.diff(args.previous, args.current).to_markdown()
        _write_or_print(rendered, args.output)
        return 0
    if args.command == "graph":
        graph = workspace.graph(entity=args.entity)
        rendered = graph.to_mermaid() if args.format == "mermaid" else json.dumps(graph.to_dict(), ensure_ascii=False, indent=2)
        _write_or_print(rendered + "\n", args.output)
        return 0
    if args.command == "evaluate":
        prediction = _load_json(args.predictions)
        gold = _load_json(args.gold)
        report = FinChainEvaluator().evaluate(
            predicted_metrics=_metrics_from_payload(prediction.get("metrics", ())),
            gold_metrics=_metrics_from_payload(gold.get("metrics", ())),
            predicted_relations=_relations_from_payload(prediction.get("relations", ())),
            gold_relations=_relations_from_payload(gold.get("relations", ())),
            evidence=_evidence_from_payload(prediction.get("evidence", ())),
        )
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 0
    return 1


def _load_json(path: str) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _metrics_from_payload(payload: Any) -> list[MetricObservation]:
    return [MetricObservation(**item) for item in payload]


def _relations_from_payload(payload: Any) -> list[IndustryRelation]:
    return [IndustryRelation(**item) for item in payload]


def _evidence_from_payload(payload: Any) -> list[EvidenceRecord]:
    return [EvidenceRecord(**item) for item in payload]


def _write_or_print(content: str, output: str | None) -> None:
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(content, encoding="utf-8")
    else:
        print(content, end="")


if __name__ == "__main__":
    raise SystemExit(main())
