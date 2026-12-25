"""
4-2 평가 지표 — 정밀도·재현율·F1·정확도 (외부 라이브러리 없이 정의대로 계산)
설계 목적: 지표 계산 과정을 숨기지 않기 위해 수식 그대로 구현함 (학습 아티팩트 03에서 수식과 1:1 대응).
  Precision = TP / (TP + FP)      예측한 것 중 맞은 비율
  Recall    = TP / (TP + FN)      정답 중 찾아낸 비율
  F1        = 2PR / (P + R)       정밀도·재현율의 조화평균
  Accuracy  = 맞은 수 / 전체 수
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

from typing import Optional, Sequence


def safe_div(a: float, b: float) -> float:
    """분모 0이면 0 반환함 (예측이 하나도 없을 때 정밀도 정의 불가 → 0으로 보고)."""
    return a / b if b else 0.0


def prf(tp: int, fp: int, fn: int) -> dict:
    p, r = safe_div(tp, tp + fp), safe_div(tp, tp + fn)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 4), "recall": round(r, 4),
            "f1": round(safe_div(2 * p * r, p + r), 4)}


def classification_report(gold: Sequence[int], pred: Sequence[Optional[int]]) -> dict:
    """이진 감성 평가. pred의 None(판정 불가)은 두 방식으로 집계함 (D-08).

    strict  : 판정 불가 = 오답 (전체 문장 기준)
    covered : 판정 불가 문장 제외 (판정한 문장만 기준)
    """
    n = len(gold)
    covered = [(g, p) for g, p in zip(gold, pred) if p is not None]

    def per_class(pairs, total_gold):
        out = {}
        for c in (0, 1):
            tp = sum(1 for g, p in pairs if p == c and g == c)
            fp = sum(1 for g, p in pairs if p == c and g != c)
            fn = sum(1 for g in total_gold if g == c) - tp
            out[c] = prf(tp, fp, fn)
        return out

    strict_cls = per_class(list(zip(gold, pred)), gold)
    cov_cls = per_class(covered, [g for g, _ in covered])
    correct = sum(1 for g, p in zip(gold, pred) if g == p)
    return {
        "n": n,
        "coverage": round(safe_div(len(covered), n), 4),
        "undecided": n - len(covered),
        "accuracy_strict": round(safe_div(correct, n), 4),
        "macro_f1_strict": round((strict_cls[0]["f1"] + strict_cls[1]["f1"]) / 2, 4),
        "accuracy_covered": round(safe_div(correct, len(covered)), 4),
        "macro_f1_covered": round((cov_cls[0]["f1"] + cov_cls[1]["f1"]) / 2, 4),
        "per_class_strict": {"neg": strict_cls[0], "pos": strict_cls[1]},
        "confusion_strict": {
            "gold_pos→pos": sum(1 for g, p in zip(gold, pred) if g == 1 and p == 1),
            "gold_pos→neg": sum(1 for g, p in zip(gold, pred) if g == 1 and p == 0),
            "gold_pos→none": sum(1 for g, p in zip(gold, pred) if g == 1 and p is None),
            "gold_neg→neg": sum(1 for g, p in zip(gold, pred) if g == 0 and p == 0),
            "gold_neg→pos": sum(1 for g, p in zip(gold, pred) if g == 0 and p == 1),
            "gold_neg→none": sum(1 for g, p in zip(gold, pred) if g == 0 and p is None),
        },
    }
