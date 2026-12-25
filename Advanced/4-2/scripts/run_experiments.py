"""
4-2 전체 실험 실행 스크립트 (E-03 ~ E-06)
설계 목적: README·학습 아티팩트에 인용하는 모든 수치를 한 번의 실행으로 재생성함 (task-control 장치 7).
  E-03 정보 추출 평가          → results/E-03/
  E-04 감성 ablation + 변형 설정 → results/E-04/
  E-05 규칙별 순효과 분해        → results/E-05/
  E-06 TF-IDF 통계 기준선        → results/E-06/
  그래프                        → results/figures/
사용법: JAVA_HOME=... .venv/bin/python scripts/run_experiments.py
누수 방지: sentiment_test.tsv는 측정에만 사용. 규칙·사전은 이 스크립트 실행 전에 동결됨.
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evaluation.baseline_tfidf import sample_train, train_and_predict  # noqa: E402
from evaluation.ie_eval import evaluate_ie  # noqa: E402
from evaluation.metrics import classification_report  # noqa: E402
from evaluation.sentiment_eval import (ABLATION, collect_errors, effect_breakdown, load_tsv,  # noqa: E402
                                       run_config)
from sentiment.analyzer import RuleConfig  # noqa: E402
from sentiment.lexicon import Lexicon  # noqa: E402
from sentiment.tokenizers import OktTokenizer, RuleTokenizer  # noqa: E402

RES = ROOT / "results"


def dump(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def tsv(rows: list[dict], path: Path, cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(cols)
        for r in rows:
            w.writerow([json.dumps(r[c], ensure_ascii=False) if isinstance(r[c], (list, dict)) else r[c]
                        for c in cols])


def main() -> int:
    if not os.environ.get("JAVA_HOME"):
        print("[FAIL] JAVA_HOME 미설정 — Okt 필요")
        return 1
    t0 = time.time()
    summary = {}

    # ── E-03 정보 추출 ──────────────────────────────────────────────
    ie = evaluate_ie()
    dump({k: v for k, v in ie.items() if k not in ("errors", "successes")}, RES / "E-03" / "ie_metrics.json")
    tsv(ie["errors"], RES / "E-03" / "ie_errors.tsv", ["id", "kind", "error", "type", "value", "variants", "text"])
    tsv(ie["successes"], RES / "E-03" / "ie_successes.tsv", ["id", "type", "value", "variants", "text"])
    summary["E-03"] = {"micro": ie["micro"], "per_type": ie["per_type"]}

    # ── E-04 감성 ablation ─────────────────────────────────────────
    lex_full, lex_knu = Lexicon(use_domain=True), Lexicon(use_domain=False)
    test = load_tsv(ROOT / "data" / "sentiment_test.tsv")
    dev = load_tsv(ROOT / "data" / "sentiment_dev.tsv")
    okt = OktTokenizer()
    abl, results = {}, {}
    for name, (desc, kw) in ABLATION.items():
        res, rep = run_config(test, "okt", RuleConfig(**kw), lex_full, okt)
        rep["description"] = desc
        abl[name], results[name] = rep, res
    variants = {}
    for name, (desc, tokname, lex, kw) in {
        "V1_knu_only": ("전체 규칙, 도메인 사전 끔 (KNU만)", "okt", lex_knu, {}),
        "V2_rule_tokenizer": ("전체 규칙, 규칙 토크나이저", "rule", lex_full, {}),
        "V3_flip_damp": ("전체 규칙, 감쇠 반전 ×(−0.5)", "okt", lex_full, {"flip_mode": "damp"}),
        "V4_no_multiword": ("전체 규칙, KNU 다어절 매칭 끔", "okt", lex_full, {"multiword": False}),
        "V5_rule_tok_knu_only": ("전체 규칙, 규칙 토크나이저 + KNU만", "rule", lex_knu, {}),
    }.items():
        cache = okt if tokname == "okt" else RuleTokenizer(lex.known_words)
        res, rep = run_config(test, tokname, RuleConfig(**kw), lex, cache)
        rep["description"] = desc
        variants[name], results[name] = rep, res
    dev_res, dev_rep = run_config(dev, "okt", RuleConfig(), lex_full, okt)
    dump({"ablation": abl, "variants": variants, "dev_full": dev_rep,
          "okt_misaligned": okt.misaligned, "okt_calls": okt.calls}, RES / "E-04" / "sentiment_metrics.json")
    errs = collect_errors(test, results["A4_full"])
    tsv(errs, RES / "E-04" / "misclassified_test.tsv", ["gold", "pred", "score", "terms", "text", "trace"])
    tsv(collect_errors(dev, dev_res), RES / "E-04" / "misclassified_dev.tsv",
        ["gold", "pred", "score", "terms", "text", "trace"])
    summary["E-04"] = {k: {m: v[m] for m in ("coverage", "accuracy_strict", "macro_f1_strict",
                                               "accuracy_covered", "macro_f1_covered", "mean_abs_score")}
                       for k, v in {**abl, **variants}.items()}

    # ── E-05 규칙별 순효과 ──────────────────────────────────────────
    eff = {
        "negation (A0→A1)": effect_breakdown(test, results["A0_lexicon_only"], results["A1_+negation"], "부정어"),
        "intensifier (A1→A3)": effect_breakdown(test, results["A1_+negation"], results["A3_+neg+int"], "강조어"),
        "intensifier_alone (A0→A2)": effect_breakdown(test, results["A0_lexicon_only"], results["A2_+intensifier"],
                                                      "강조어(단독)"),
        "double_negation (A3→A4)": effect_breakdown(test, results["A3_+neg+int"], results["A4_full"], "이중부정"),
        "domain_lexicon (V1→A4)": effect_breakdown(test, results["V1_knu_only"], results["A4_full"], "도메인 사전"),
    }
    dump(eff, RES / "E-05" / "rule_effects.json")
    summary["E-05"] = {k: {m: v[m] for m in ("sentences_score_changed", "sentences_label_changed",
                                               "fixed (오답→정답)", "broken (정답→오답)", "mixed_polarity_subset",
                                               "undecided", "mean_abs_score_on_touched")} for k, v in eff.items()}
    # 강조어 점수 분포 (그래프용): 강조어가 실제로 적용된 문장의 점수 전후
    int_scores = [(b.score, a.score) for b, a in zip(results["A1_+negation"], results["A3_+neg+int"])
                  if b.score != a.score]

    # ── E-06 TF-IDF 기준선 ─────────────────────────────────────────
    dev_ids = {l.split("\t")[0] for l in (ROOT / "data" / "sentiment_dev.tsv").read_text(encoding="utf-8").splitlines()[1:]}
    train = sample_train(1000, 2026, dev_ids)
    pred = train_and_predict(train, [d for d, _ in test])
    tf_rep = classification_report([g for _, g in test], pred)
    dump({"train_size": len(train), "train_seed": 2026, "features": "char_wb 1-3gram TF-IDF (sublinear_tf)",
          "model": "LogisticRegression(max_iter=2000, random_state=0)", "report": tf_rep,
          "rule_A4_same_test": abl["A4_full"]}, RES / "E-06" / "tfidf_baseline.json")
    summary["E-06"] = {"tfidf_1000": {m: tf_rep[m] for m in ("accuracy_strict", "macro_f1_strict", "coverage")},
                       "rule_A4": {m: abl["A4_full"][m] for m in ("accuracy_strict", "macro_f1_strict", "coverage",
                                                                    "accuracy_covered")}}

    # ── 그래프 ─────────────────────────────────────────────────────
    from evaluation.plots import make_all
    make_all(ie, abl, variants, int_scores, tf_rep, RES / "figures")

    summary["elapsed_sec"] = round(time.time() - t0, 1)
    dump(summary, RES / "summary.json")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
