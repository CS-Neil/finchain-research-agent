"""Evidence-backed industry graph helpers without a graph database dependency."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from typing import Iterable, Optional

from .models import IndustryRelation


class IndustryGraph:
    def __init__(self, relations: Iterable[IndustryRelation] = ()):
        self.relations = list(relations)
        self._outgoing: dict[str, list[IndustryRelation]] = defaultdict(list)
        self._incoming: dict[str, list[IndustryRelation]] = defaultdict(list)
        for relation in self.relations:
            self._outgoing[relation.subject].append(relation)
            self._incoming[relation.object].append(relation)

    @property
    def nodes(self) -> set[str]:
        return set(self._outgoing) | set(self._incoming)

    def successors(self, entity: str, predicate: Optional[str] = None) -> list[str]:
        return sorted(
            {
                relation.object
                for relation in self._outgoing.get(entity, ())
                if predicate is None or relation.predicate == predicate
            }
        )

    def predecessors(self, entity: str, predicate: Optional[str] = None) -> list[str]:
        return sorted(
            {
                relation.subject
                for relation in self._incoming.get(entity, ())
                if predicate is None or relation.predicate == predicate
            }
        )

    def shortest_path(self, start: str, end: str) -> list[str]:
        if start == end:
            return [start]
        queue: deque[tuple[str, list[str]]] = deque([(start, [start])])
        visited = {start}
        while queue:
            node, path = queue.popleft()
            neighbors = self.successors(node) + self.predecessors(node)
            for neighbor in neighbors:
                if neighbor == end:
                    return path + [neighbor]
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        return []

    def degree_centrality(self) -> dict[str, float]:
        count = max(len(self.nodes) - 1, 1)
        return {
            node: (len(self.successors(node)) + len(self.predecessors(node))) / count
            for node in sorted(self.nodes)
        }

    def to_dict(self) -> dict:
        return {
            "nodes": [{"id": node} for node in sorted(self.nodes)],
            "edges": [relation.to_dict() for relation in self.relations],
        }

    def to_mermaid(self) -> str:
        lines = ["graph LR"]
        node_ids = {node: f"n{index}" for index, node in enumerate(sorted(self.nodes), 1)}
        for node, node_id in node_ids.items():
            label = self._escape_label(node)
            lines.append(f'    {node_id}["{label}"]')
        for relation in self.relations:
            predicate = self._escape_label(relation.predicate)
            lines.append(
                f'    {node_ids[relation.subject]} -- "{predicate}" --> {node_ids[relation.object]}'
            )
        return "\n".join(lines)

    @staticmethod
    def _escape_label(value: str) -> str:
        return re.sub(r'["\n\r]', " ", value).strip()
