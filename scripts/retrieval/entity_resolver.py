#!/usr/bin/env python3
"""
Portable entity disambiguation & query expansion backed by entities-registry.yaml.
Auto-detects both Chinese (01-实体库) and English (01-Entities) layouts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


def find_registry(vault: Path) -> Path | None:
    for d in ("01-实体库", "01-Entities"):
        cand = vault / "wiki" / d / "entities-registry.yaml"
        if cand.exists():
            return cand
    return None


@dataclass
class ResolvedEntity:
    id: str
    canonical: str
    type: str
    domain: str
    scope: str
    matched_term: str
    aliases: list[str] = field(default_factory=list)
    disambiguation: str = ""
    wiki_path: str = ""


class EntityResolver:
    def __init__(self, vault: Path) -> None:
        self.registry_path = find_registry(vault)
        self.entities: list[dict[str, Any]] = []
        self._term_index: list[tuple[str, dict[str, Any]]] = []
        self.load()

    def load(self) -> None:
        if not self.registry_path or not self.registry_path.exists():
            return
        data = yaml.safe_load(self.registry_path.read_text(encoding="utf-8")) or {}
        self.entities = data.get("entities") or []
        terms: list[tuple[str, dict[str, Any]]] = []
        for ent in self.entities:
            canon = str(ent.get("canonical", "")).strip()
            if canon:
                terms.append((canon, ent))
            for alias in ent.get("aliases") or []:
                a = str(alias).strip()
                if a:
                    terms.append((a, ent))
        terms.sort(key=lambda x: len(x[0]), reverse=True)
        self._term_index = terms

    @staticmethod
    def _matches(term: str, query_low: str) -> bool:
        t_low = term.lower()
        if len(t_low) <= 1:
            return False
        if re.fullmatch(r"[a-z0-9\-_]+", t_low) and len(t_low) <= 4:
            return bool(re.search(rf"(?<![a-z0-9]){re.escape(t_low)}(?![a-z0-9])", query_low))
        return t_low in query_low

    def resolve(self, query: str) -> list[ResolvedEntity]:
        q_low = query.lower()
        found: dict[str, ResolvedEntity] = {}
        for term, ent in self._term_index:
            eid = ent.get("id", ent.get("canonical", ""))
            if eid in found:
                continue
            if self._matches(term, q_low):
                found[eid] = ResolvedEntity(
                    id=eid,
                    canonical=str(ent.get("canonical", "")),
                    type=str(ent.get("type", "entity")),
                    domain=str(ent.get("domain", "")),
                    scope=str(ent.get("scope", "knowledge")),
                    matched_term=term,
                    aliases=[str(a) for a in (ent.get("aliases") or [])],
                    disambiguation=str(ent.get("disambiguation", "")),
                    wiki_path=str(ent.get("wiki_path", "")),
                )
        return list(found.values())

    def expand_query(self, query: str, max_aliases_per_entity: int = 3) -> tuple[str, list[ResolvedEntity]]:
        resolved = self.resolve(query)
        extra_terms: list[str] = []
        seen = {query.lower()}
        for ent in resolved:
            for cand in [ent.canonical, *ent.aliases[:max_aliases_per_entity]]:
                cl = cand.lower()
                if cl and cl not in seen and len(cand) >= 2:
                    seen.add(cl)
                    extra_terms.append(cand)
        if not extra_terms:
            return query, resolved
        return query + " " + " ".join(extra_terms), resolved
