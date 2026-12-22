#!/usr/bin/env python3
"""
Portable hybrid retrieval & reranking engine for any Obsidian LLM-Wiki vault.
Pipeline:
  1. Entity disambiguation & alias expansion (entities-registry.yaml)
  2. Sparse recall (BM25Okapi with mixed zh/en tokens)
  3. Dense recall (cosine similarity: fastembed ONNX or local TF-IDF+SVD)
  4. Reciprocal Rank Fusion (RRF, k=60)
  5. Multi-factor reranking (title/alias/summary/entity match + tier prior)
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import sys
from pathlib import Path
from typing import Any

import jieba
import numpy as np
from sklearn.preprocessing import normalize

from entity_resolver import EntityResolver, ResolvedEntity
from tokenizer import tokenize_mixed

jieba.setLogLevel(20)

TIER_PRIOR = {
    "entity": 1.18,
    "concept": 1.18,
    "topic": 1.14,
    "moc": 1.10,
    "paper": 1.08,
    "resource": 1.04,
    "person": 1.02,
    "inbox": 0.90,
    "fulltext": 0.85,
}


def resolve_vault(arg: str | None) -> Path:
    raw = arg or os.environ.get("OBSIDIAN_VAULT_PATH") or os.environ.get("WIKI_PATH")
    if not raw:
        raise SystemExit("Error: provide --vault <path> or set OBSIDIAN_VAULT_PATH.")
    return Path(raw).expanduser().resolve()


class HybridRetriever:
    def __init__(self, vault: Path, index_dir: Path | None = None) -> None:
        self.vault = vault
        self.index_dir = index_dir or (vault / ".wiki-index")
        if not (self.index_dir / "chunks.json").exists():
            raise SystemExit(f"Index not found at {self.index_dir}. Run build_index.py first.")
        self.resolver = EntityResolver(vault)
        self.chunks: list[dict[str, Any]] = json.loads((self.index_dir / "chunks.json").read_text(encoding="utf-8"))
        with open(self.index_dir / "bm25.pkl", "rb") as f:
            self.bm25 = pickle.load(f)
        with open(self.index_dir / "dense_state.pkl", "rb") as f:
            self.dense_state = pickle.load(f)
        self.dense_matrix: np.ndarray = np.load(self.index_dir / "dense_matrix.npy")
        self._embedder = None

    def _encode_dense(self, query_text: str) -> np.ndarray:
        backend = self.dense_state.get("backend")
        if backend == "fastembed":
            if self._embedder is None:
                from fastembed import TextEmbedding  # type: ignore
                self._embedder = TextEmbedding(model_name=self.dense_state["model_name"])
            vec = np.array(list(self._embedder.embed([f"query: {query_text[:500]}"])), dtype=np.float32)
            return normalize(vec, axis=1)[0]
        from scipy.sparse import hstack
        Xw = self.dense_state["word_vec"].transform([query_text])
        Xc = self.dense_state["char_vec"].transform([query_text])
        X_all = hstack([Xw * 1.2, Xc * 0.8]).tocsr()
        if backend == "tfidf_raw":
            return normalize(X_all.toarray().astype(np.float32), axis=1)[0]
        vec = self.dense_state["svd"].transform(X_all).astype(np.float32)
        return normalize(vec, axis=1)[0]

    def _passes_filters(
        self,
        chunk: dict[str, Any],
        domain: str | None,
        doc_type: str | None,
        entity: str | None,
        include_fulltext: bool,
        exclude_personal: bool,
    ) -> bool:
        if not include_fulltext and chunk.get("is_fulltext"):
            return False
        if exclude_personal and chunk.get("scope") == "personal":
            return False
        if domain and domain.lower() not in chunk.get("domain", "").lower():
            return False
        if doc_type and chunk.get("doc_type", "").lower() != doc_type.lower():
            return False
        if entity:
            el = entity.lower()
            c_ents = [e.lower() for e in (chunk.get("entities") or [])]
            if el not in c_ents and el != chunk.get("title", "").lower():
                return False
        return True

    def _rerank_score(
        self,
        chunk: dict[str, Any],
        raw_query: str,
        resolved: list[ResolvedEntity],
        base_score: float,
        bm25_norm: float,
        dense_score: float,
    ) -> tuple[float, float]:
        q_low = raw_query.lower()
        q_toks = set(tokenize_mixed(raw_query))
        title_low = chunk.get("title", "").lower()
        sum_low = chunk.get("summary", "").lower()
        aliases_low = [a.lower() for a in (chunk.get("aliases") or [])]
        ents_set = set(chunk.get("entities") or [])

        boost = 0.0
        if title_low and (title_low in q_low or q_low in title_low):
            boost += 0.35
        if any(a and (a in q_low or q_low in a) for a in aliases_low):
            boost += 0.25
        if q_toks:
            t_toks = set(tokenize_mixed(title_low))
            s_toks = set(tokenize_mixed(sum_low))
            if t_toks:
                boost += 0.28 * (len(q_toks & t_toks) / len(q_toks))
            if s_toks:
                boost += 0.18 * (len(q_toks & s_toks) / len(q_toks))
        for ent in resolved:
            if chunk.get("title") == ent.canonical:
                boost += 0.30
            elif ent.canonical in ents_set:
                boost += 0.16

        agreement = 0.12 * (bm25_norm * max(0.0, dense_score))
        tier = TIER_PRIOR.get(chunk.get("doc_type", ""), 1.0)
        rerank_factor = tier * (1.0 + boost + agreement)
        return round(rerank_factor, 4), round(base_score * rerank_factor, 6)

    def search(
        self,
        query: str,
        top_k: int = 5,
        mode: str = "hybrid",
        domain: str | None = None,
        doc_type: str | None = None,
        entity: str | None = None,
        include_fulltext: bool = False,
        exclude_personal: bool = False,
        rerank: bool = True,
        expand_entities: bool = True,
        dedup_docs: bool = True,
        rrf_k: int = 60,
    ) -> dict[str, Any]:
        expanded_query, resolved = self.resolver.expand_query(query) if expand_entities else (query, [])
        eligible = [
            i for i, c in enumerate(self.chunks)
            if self._passes_filters(c, domain, doc_type, entity, include_fulltext, exclude_personal)
        ]
        if not eligible:
            return {"query": query, "expanded_query": expanded_query, "resolved_entities": [], "results": []}

        bm25_all = np.asarray(self.bm25.get_scores(tokenize_mixed(expanded_query)), dtype=np.float32)
        bm25_max = max(float(np.max(bm25_all[eligible])), 1e-6)
        dense_all = np.asarray(self.dense_matrix @ self._encode_dense(expanded_query), dtype=np.float32)

        pool_size = min(len(eligible), max(60, top_k * 10))
        bm25_ranked = sorted(eligible, key=lambda i: float(bm25_all[i]), reverse=True)[:pool_size]
        dense_ranked = sorted(eligible, key=lambda i: float(dense_all[i]), reverse=True)[:pool_size]
        bm25_pos = {i: r + 1 for r, i in enumerate(bm25_ranked)}
        dense_pos = {i: r + 1 for r, i in enumerate(dense_ranked)}

        if mode == "bm25":
            candidates = bm25_ranked
            base_scores = {i: float(bm25_all[i]) / bm25_max for i in candidates}
        elif mode == "dense":
            candidates = dense_ranked
            base_scores = {i: float(dense_all[i]) for i in candidates}
        else:
            candidates = list(dict.fromkeys(bm25_ranked + dense_ranked))
            base_scores = {
                i: (1.0 / (rrf_k + bm25_pos[i]) if i in bm25_pos else 0.0)
                 + (1.0 / (rrf_k + dense_pos[i]) if i in dense_pos else 0.0)
                for i in candidates
            }

        scored: list[dict[str, Any]] = []
        for i in candidates:
            c = self.chunks[i]
            b_raw = float(bm25_all[i])
            d_raw = float(dense_all[i])
            base = base_scores[i]
            r_fac, final = self._rerank_score(c, query, resolved, base, b_raw / bm25_max, d_raw) if rerank else (1.0, base)
            scored.append({
                "rel_path": c["rel_path"],
                "title": c["title"],
                "type": c["doc_type"],
                "domain": c["domain"],
                "heading": c["heading"],
                "summary": c["summary"],
                "entities": c["entities"],
                "snippet": c["text"][:220].replace("\n", " "),
                "scores": {
                    "bm25": round(b_raw, 3),
                    "dense": round(d_raw, 4),
                    "base": round(base, 5),
                    "rerank_factor": r_fac,
                    "final": round(final, 5),
                },
            })

        scored.sort(key=lambda x: x["scores"]["final"], reverse=True)
        if dedup_docs:
            seen, results = set(), []
            for item in scored:
                if item["rel_path"] in seen:
                    continue
                seen.add(item["rel_path"])
                results.append(item)
                if len(results) >= top_k:
                    break
        else:
            results = scored[:top_k]

        return {
            "query": query,
            "expanded_query": expanded_query,
            "mode": mode,
            "rerank": rerank,
            "dense_backend": self.dense_state.get("backend"),
            "resolved_entities": [
                {"canonical": e.canonical, "matched_term": e.matched_term, "type": e.type}
                for e in resolved
            ],
            "results": results,
        }


def main() -> int:
    ap = argparse.ArgumentParser(description="Hybrid search for Obsidian LLM-Wiki vaults")
    ap.add_argument("query", help="Search query")
    ap.add_argument("--vault", default=None, help="Path to Obsidian vault root")
    ap.add_argument("--index-dir", default=None, help="Override index dir (default: <VAULT>/.wiki-index)")
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--mode", choices=["hybrid", "bm25", "dense"], default="hybrid")
    ap.add_argument("--domain", default=None)
    ap.add_argument("--type", dest="doc_type", default=None)
    ap.add_argument("--entity", default=None)
    ap.add_argument("--include-fulltext", action="store_true")
    ap.add_argument("--exclude-personal", action="store_true")
    ap.add_argument("--no-rerank", action="store_true")
    ap.add_argument("--no-expand", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    vault = resolve_vault(args.vault)
    idx_dir = Path(args.index_dir).expanduser().resolve() if args.index_dir else None
    retriever = HybridRetriever(vault, idx_dir)
    payload = retriever.search(
        args.query,
        top_k=args.top_k,
        mode=args.mode,
        domain=args.domain,
        doc_type=args.doc_type,
        entity=args.entity,
        include_fulltext=args.include_fulltext,
        exclude_personal=args.exclude_personal,
        rerank=not args.no_rerank,
        expand_entities=not args.no_expand,
    )
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Query    : {payload['query']}")
        print(f"Mode     : {payload['mode']} | Rerank: {payload['rerank']} | Dense: {payload['dense_backend']}")
        if payload["resolved_entities"]:
            print("Entities :", ", ".join(f"{e['matched_term']}→{e['canonical']}" for e in payload["resolved_entities"]))
        print("-" * 68)
        for rank, r in enumerate(payload["results"], 1):
            sc = r["scores"]
            print(f"[{rank}] {r['title']} ({r['type']} | {r['domain']})")
            print(f"    Path   : {r['rel_path']} [{r['heading']}]")
            if r["summary"]:
                print(f"    Summary: {r['summary'][:120]}")
            print(f"    Scores : final={sc['final']} (bm25={sc['bm25']}, dense={sc['dense']}, rerank={sc['rerank_factor']}x)")
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
