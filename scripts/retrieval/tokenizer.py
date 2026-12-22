#!/usr/bin/env python3
"""Shared mixed Chinese (jieba) + English/numeric tokenizer for stable pickling."""

from __future__ import annotations

import re
import jieba

jieba.setLogLevel(20)

STOPWORDS = {
    "的", "了", "和", "与", "在", "是", "对", "为", "及", "等", "中", "于", "有",
    "the", "and", "of", "in", "to", "a", "for", "on", "with", "as", "by", "an", "is",
}


def tokenize_mixed(text: str) -> list[str]:
    text = text.lower()
    text = re.sub(r"[\[\]|#*`>\"'“”‘’()（）【】《》,，.。;；:：!！?？/\\]+", " ", text)
    raw_tokens = jieba.cut_for_search(text)
    out: list[str] = []
    for tok in raw_tokens:
        t = tok.strip()
        if not t or t in STOPWORDS:
            continue
        if len(t) == 1 and not ("\u4e00" <= t <= "\u9fff"):
            continue
        out.append(t)
    for m in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+|[a-z]+\d+[a-z]?|\d+(?:\.\d+)?", text):
        if m not in STOPWORDS:
            out.append(m)
    return out
