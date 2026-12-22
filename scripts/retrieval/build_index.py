#!/usr/bin/env python3
"""
Build persistent hybrid retrieval index (BM25 + Dense + Metadata) for any vault.
Stores index inside <VAULT>/.wiki-index/ by default (keeps the skill repo clean).
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import time
from pathlib import Path

import jieba
import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from chunker import chunk_vault
from tokenizer import tokenize_mixed


def resolve_vault(arg: str | None) -> Path:
    raw = arg or os.environ.get("OBSIDIAN_VAULT_PATH") or os.environ.get("WIKI_PATH")
    if not raw:
        raise SystemExit("Error: provide --vault <path> or set OBSIDIAN_VAULT_PATH.")
    return Path(raw).expanduser().resolve()


def build_dense_svd(texts: list[str], n_components: int = 256) -> tuple[dict, np.ndarray]:
    word_vec = TfidfVectorizer(
        tokenizer=tokenize_mixed,
        token_pattern=None,
        min_df=1,
        max_df=0.95,
        sublinear_tf=True,
        ngram_range=(1, 2),
        max_features=45000,
    )
    char_vec = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(2, 4),
        min_df=1,
        max_df=0.95,
        sublinear_tf=True,
        max_features=35000,
    )
    X_word = word_vec.fit_transform(texts)
    X_char = char_vec.fit_transform(texts)

    from scipy.sparse import hstack
    X_all = hstack([X_word * 1.2, X_char * 0.8]).tocsr()

    max_dim = min(X_all.shape[0] - 1, X_all.shape[1] - 1)
    dim = max(2, min(n_components, max_dim))
    if max_dim < 2:
        dense = normalize(X_all.toarray().astype(np.float32), axis=1)
        return {"backend": "tfidf_raw", "word_vec": word_vec, "char_vec": char_vec}, dense

    svd = TruncatedSVD(n_components=dim, random_state=42)
    dense = normalize(svd.fit_transform(X_all).astype(np.float32), axis=1).astype(np.float32)
    return {"backend": "tfidf_svd", "word_vec": word_vec, "char_vec": char_vec, "svd": svd}, dense


def try_build_fastembed(texts: list[str]) -> tuple[dict, np.ndarray] | None:
    try:
        from fastembed import TextEmbedding  # type: ignore
    except ImportError:
        return None
    try:
        model_name = "intfloat/multilingual-e5-small"
        emb = TextEmbedding(model_name=model_name)
        passages = [f"passage: {t[:1200]}" for t in texts]
        vecs = normalize(np.array(list(emb.embed(passages, batch_size=32)), dtype=np.float32), axis=1)
        return {"backend": "fastembed", "model_name": model_name}, vecs
    except Exception as exc:
        print(f"[WARN] fastembed unavailable ({exc}), falling back to local TF-IDF+SVD.")
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Build hybrid retrieval index for an Obsidian LLM-Wiki vault")
    ap.add_argument("--vault", default=None, help="Path to Obsidian vault root")
    ap.add_argument("--index-dir", default=None, help="Override index output dir (default: <VAULT>/.wiki-index)")
    args = ap.parse_args()

    vault = resolve_vault(args.vault)
    index_dir = Path(args.index_dir).expanduser().resolve() if args.index_dir else (vault / ".wiki-index")
    index_dir.mkdir(parents=True, exist_ok=True)
    jieba.setLogLevel(20)

    t0 = time.time()
    print(f"[1/4] Chunking vault: {vault}")
    chunks = chunk_vault(vault, include_fulltext=True)
    if not chunks:
        raise SystemExit("Error: no markdown chunks found under wiki/.")
    core_count = sum(1 for c in chunks if not c.is_fulltext)
    ft_count = sum(1 for c in chunks if c.is_fulltext)
    print(f"      Total chunks: {len(chunks)} (knowledge={core_count}, fulltext={ft_count})")

    print("[2/4] Building BM25 index...")
    bm25_corpus = [tokenize_mixed(f"{c.bm25_boost} {c.heading} {c.text}") for c in chunks]
    bm25 = BM25Okapi(bm25_corpus, k1=1.5, b=0.75)

    print("[3/4] Building Dense vector index...")
    search_texts = [c.search_text for c in chunks]
    res = try_build_fastembed(search_texts)
    if res is not None:
        dense_state, dense_matrix = res
    else:
        dense_state, dense_matrix = build_dense_svd(search_texts, n_components=256)
    print(f"      Dense backend: {dense_state['backend']}, shape={dense_matrix.shape}")

    print(f"[4/4] Saving index to {index_dir}")
    (index_dir / "chunks.json").write_text(json.dumps([c.to_dict() for c in chunks], ensure_ascii=False), encoding="utf-8")
    with open(index_dir / "bm25.pkl", "wb") as f:
        pickle.dump(bm25, f)
    with open(index_dir / "dense_state.pkl", "wb") as f:
        pickle.dump(dense_state, f)
    np.save(index_dir / "dense_matrix.npy", dense_matrix)

    meta = {
        "vault": str(vault),
        "total_chunks": len(chunks),
        "knowledge_chunks": core_count,
        "fulltext_chunks": ft_count,
        "dense_backend": dense_state["backend"],
        "dense_dim": int(dense_matrix.shape[1]),
        "build_seconds": round(time.time() - t0, 2),
    }
    (index_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] Index built in {meta['build_seconds']}s -> {meta}")


if __name__ == "__main__":
    main()
