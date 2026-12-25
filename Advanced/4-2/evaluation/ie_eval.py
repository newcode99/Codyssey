"""
4-2 정보 추출 평가 (실험 E-03)
설계 목적: 직접 작성한 테스트셋(data/ie_testset.jsonl)으로 패턴별 정밀도·재현율을 계산함 (R-4-17, R-4-18).
  - 정답 일치 기준: (유형, 정규화 값) 일치 (D-06)
    정규화 값이 맞으려면 경계도 맞아야 함 — "user@x.com입니다"처럼 조사를 삼키면 정규화 값이 달라져 오답 처리됨
  - 방해 문장(hard_negative)에서 나온 추출은 전부 오탐(FP)으로 집계 → 정밀도가 의미를 가짐 (T-01)
  - 변형(variant)별 재현율을 함께 보고 → "3가지 이상 변형 처리"(R-4-08)를 실측으로 증명
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from ie.extractor import extract_all
from ie.patterns import PATTERNS

from .metrics import prf

ROOT = Path(__file__).resolve().parent.parent
TESTSET = ROOT / "data" / "ie_testset.jsonl"


def _key(t: str, norm) -> tuple:
    return (t, json.dumps(norm, ensure_ascii=False, sort_keys=True))


def evaluate_ie(path: Path = TESTSET) -> dict:
    rows = [json.loads(l) for l in path.open(encoding="utf-8")]
    counts = {t: Counter() for t in PATTERNS}
    variant = defaultdict(lambda: Counter())      # (유형, 변형) → 정답/적중 수
    errors, successes = [], []
    for r in rows:
        res = extract_all(r["text"])
        pred = Counter(_key(e.type, e.normalized) for e in res.entities)
        gold = Counter(_key(g["type"], g["normalized"]) for g in r["gold"])
        tp_keys = pred & gold
        for (t, _), c in tp_keys.items():
            counts[t]["tp"] += c
        for (t, v), c in (pred - gold).items():
            counts[t]["fp"] += c
            errors.append({"id": r["id"], "kind": r["kind"], "error": "FP", "type": t, "value": v,
                           "text": r["text"], "variants": r["variants"].get(t, [])})
        for (t, v), c in (gold - pred).items():
            counts[t]["fn"] += c
            errors.append({"id": r["id"], "kind": r["kind"], "error": "FN", "type": t, "value": v,
                           "text": r["text"], "variants": r["variants"].get(t, [])})
        for (t, v), c in tp_keys.items():
            successes.append({"id": r["id"], "type": t, "value": v, "text": r["text"],
                              "variants": r["variants"].get(t, [])})
        # 변형별 재현율: 해당 유형 정답이 문장 안에서 모두 맞았는가
        for t, vs in r["variants"].items():
            n_gold = sum(c for (gt, _), c in gold.items() if gt == t)
            if not n_gold:
                continue
            n_hit = sum(c for (gt, _), c in tp_keys.items() if gt == t)
            for v in vs:
                variant[(t, v)]["gold"] += n_gold
                variant[(t, v)]["hit"] += n_hit

    per_type = {t: prf(c["tp"], c["fp"], c["fn"]) for t, c in counts.items()}
    tot = Counter()
    for c in counts.values():
        tot.update(c)
    per_variant = {f"{t}:{v}": {"gold": c["gold"], "hit": c["hit"],
                                "recall": round(c["hit"] / c["gold"], 4) if c["gold"] else None}
                   for (t, v), c in sorted(variant.items())}
    handled = defaultdict(list)
    for k, v in per_variant.items():
        t, name = k.split(":")
        if not name.startswith("out_of_scope") and v["recall"] == 1.0:
            handled[t].append(name)
    return {
        "testset": {"sentences": len(rows), "positive": sum(r["kind"] == "positive" for r in rows),
                    "hard_negative": sum(r["kind"] == "hard_negative" for r in rows)},
        "per_type": per_type,
        "micro": prf(tot["tp"], tot["fp"], tot["fn"]),
        "per_variant": per_variant,
        "variants_fully_handled": {t: sorted(v) for t, v in handled.items()},
        "errors": errors,
        "successes": successes,
    }
