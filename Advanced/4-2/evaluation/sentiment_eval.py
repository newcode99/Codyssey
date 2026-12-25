"""
4-2 감성 분석 평가 (실험 E-04 ablation, E-05 강조어·부정어 효과 분해)
설계 목적:
  - 규칙 구성요소를 하나씩 켜는 ablation으로 "부정어/강조어 적용 전후 성능"(R-4-21)을 측정함
  - 강조어는 부호를 바꾸지 않아 정확도 변화가 구조적으로 작음(README §5.3) → 점수 크기·판정 변화·
    혼합 극성 부분집합을 따로 측정함 (약속 L-02)
  - 판정 불가(0점)는 strict/covered 두 방식 + coverage로 보고 (D-08)
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

from pathlib import Path
from statistics import mean
from typing import Optional

from sentiment.analyzer import RuleConfig, SentimentAnalyzer
from sentiment.lexicon import Lexicon

from .metrics import classification_report

ROOT = Path(__file__).resolve().parent.parent

# ablation 구성 — 이름: (설명, RuleConfig 인자)
ABLATION = {
    "A0_lexicon_only": ("사전 합산만", dict(negation=False, intensifier=False, double_negation=False)),
    "A1_+negation": ("+ 부정어", dict(negation=True, intensifier=False, double_negation=False)),
    "A2_+intensifier": ("+ 강조어", dict(negation=False, intensifier=True, double_negation=False)),
    "A3_+neg+int": ("+ 부정어 + 강조어", dict(negation=True, intensifier=True, double_negation=False)),
    "A4_full": ("+ 부정어 + 강조어 + 이중부정 (전체)", dict(negation=True, intensifier=True, double_negation=True)),
}


def load_tsv(path: Path) -> list[tuple[str, int]]:
    rows = []
    with path.open(encoding="utf-8") as f:
        next(f)
        for line in f:
            _, doc, label = line.rstrip("\n").split("\t")
            rows.append((doc, int(label)))
    return rows


def run_config(rows, tokenizer: str, cfg: RuleConfig, lexicon: Lexicon, tok_cache=None):
    """한 설정으로 전체 문장을 분석하고 (결과 목록, 보고서)를 반환함."""
    a = SentimentAnalyzer(tokenizer, cfg, lexicon)
    if tok_cache is not None:
        a.tok = tok_cache                       # 같은 토크나이저 인스턴스(캐시) 재사용
    results = [a.analyze(doc) for doc, _ in rows]
    rep = classification_report([g for _, g in rows], [r.label for r in results])
    rep["mean_abs_score"] = round(mean(abs(r.score) for r in results), 4)
    return results, rep


def effect_breakdown(rows, before, after, name: str) -> dict:
    """두 설정 사이의 문장별 판정 변화를 분해함 (규칙 하나의 순효과 측정)."""
    gold = [g for _, g in rows]
    changed = [(i, b.label, a.label) for i, (b, a) in enumerate(zip(before, after)) if b.label != a.label]
    fixed = sum(1 for i, b, a in changed if a == gold[i] and b != gold[i])
    broken = sum(1 for i, b, a in changed if b == gold[i] and a != gold[i])
    touched = [i for i, (b, a) in enumerate(zip(before, after)) if b.score != a.score]
    # 혼합 극성: 긍정 감성어와 부정 감성어가 함께 있는 문장 (기준 설정의 감성어 극성으로 판정)
    mixed = [i for i, b in enumerate(before)
             if any(t.base > 0 for t in b.terms) and any(t.base < 0 for t in b.terms)]

    def acc(idx, res):
        return round(sum(1 for i in idx if res[i].label == gold[i]) / len(idx), 4) if idx else None

    return {
        "rule": name,
        "sentences_score_changed": len(touched),
        "sentences_label_changed": len(changed),
        "fixed (오답→정답)": fixed,
        "broken (정답→오답)": broken,
        "neutral_change (판정 불가 관련 등)": len(changed) - fixed - broken,
        "mean_abs_score_on_touched": {
            "before": round(mean(abs(before[i].score) for i in touched), 4) if touched else None,
            "after": round(mean(abs(after[i].score) for i in touched), 4) if touched else None},
        "mixed_polarity_subset": {"n": len(mixed), "acc_before": acc(mixed, before), "acc_after": acc(mixed, after)},
        "undecided": {"before": sum(1 for r in before if r.label is None),
                      "after": sum(1 for r in after if r.label is None)},
        "changed_examples": [{"text": rows[i][0], "gold": gold[i], "before": b, "after": a,
                              "trace_after": after[i].trace} for i, b, a in changed[:15]],
    }


def collect_errors(rows, results, limit: Optional[int] = None) -> list[dict]:
    """오분류·판정 불가 문장을 추적 정보와 함께 수집함 (R-4-22)."""
    out = []
    for (doc, g), r in zip(rows, results):
        if r.label != g:
            out.append({"text": doc, "gold": g, "pred": r.label, "score": r.score,
                        "terms": [f"{t.text}({t.base:+g}×{t.mult:g})" for t in r.terms], "trace": r.trace})
    return out[:limit] if limit else out
