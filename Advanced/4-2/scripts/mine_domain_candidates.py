"""
4-2 영화 도메인 특화 단어 후보 추출 스크립트 (실험 E-02)
설계 목적: 도메인 특화 단어를 직관이 아닌 개발용 데이터(NSMC train) 통계로 선정하기 위한 후보표 생성함.
  - 신규 추가 후보: KNU에 없고, 등장 리뷰 수가 충분하며, 긍정/부정 비율이 뚜렷한 원형 토큰
  - 덮어쓰기 후보: KNU에 있으나 KNU 극성과 실제 쓰임(긍정 비율)이 반대인 원형 토큰
  - 부정 결합 표시: 뒤따르는 부정 표현("없다/않다/아니다/못하다" 등)과 묶여 쓰이는 비율이 높은 토큰
    ("개연성 없다"처럼 단어 자체가 아닌 부정 구문 때문에 부정 비율이 낮아진 경우를 거르기 위함)
누수 방지: ratings_test.txt는 읽지 않음 (평가 전용, task-control 장치 8).
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import csv
import json
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "results" / "E-02"

SEED = 42             # 표본 추출 seed — 재현성 확보를 위한 고정값임
SAMPLE_SIZE = 30000   # Okt 처리 시간과 통계 안정성의 절충값임 (train 150,000 중 20%)
MIN_DF = 30           # 후보 최소 등장 리뷰 수 — 우연한 극단 비율 배제를 위한 하한임
POS_CUT = 0.80        # 긍정 후보 기준 (평활 긍정 비율 이상)
NEG_CUT = 0.20        # 부정 후보 기준 (평활 긍정 비율 이하)
NEGBOUND_CUT = 0.30   # 부정 결합 비율 경고 기준

# 감성어가 될 수 있는 Okt 품사만 집계함 (조사·어미·구두점·숫자 등 제외)
CONTENT_POS = {"Noun", "Verb", "Adjective", "Adverb", "Exclamation", "KoreanParticle"}

# 뒤따르면 앞 단어의 극성을 뒤집는 부정 표현 원형임
NEG_AFTER = {"없다", "않다", "아니다", "못하다", "말다"}
# 앞에 오면 뒤 단어의 극성을 뒤집는 전치 부정어임
NEG_BEFORE = {"안", "못"}


def load_train() -> list[tuple[str, int]]:
    """NSMC train을 읽어 (문장, 레이블) 목록으로 반환함. 빈 문장은 제외함."""
    rows = []
    with (RAW / "ratings_train.txt").open(encoding="utf-8") as f:
        next(f)  # 헤더 건너뜀
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 3 and parts[1].strip():
                rows.append((parts[1], int(parts[2])))
    return rows


def load_knu() -> dict[str, int]:
    """KNU 사전을 {표제어: 극성} 으로 반환함 (1어절 표제어만)."""
    with (RAW / "SentiWord_info.json").open(encoding="utf-8-sig") as f:
        data = json.load(f)
    return {d["word"]: int(d["polarity"]) for d in data if " " not in d["word"]}


def main() -> int:
    if not os.environ.get("JAVA_HOME"):
        print("[FAIL] JAVA_HOME 미설정 — Okt 실행 불가. adapter.md 특화 규칙 1 참조")
        return 1
    from konlpy.tag import Okt  # JVM 기동 비용이 커서 검사 후 지연 import함

    rows = load_train()
    random.seed(SEED)
    sample = random.sample(rows, SAMPLE_SIZE)
    knu = load_knu()
    okt = Okt()

    df = defaultdict(int)        # 토큰별 등장 리뷰 수
    pos_df = defaultdict(int)    # 토큰별 긍정 리뷰 수
    negbound = defaultdict(int)  # 토큰별 부정 결합 리뷰 수
    tag_of = {}

    for text, label in sample:
        toks = okt.pos(text, norm=True, stem=True)
        seen, bound = set(), set()
        for i, (w, t) in enumerate(toks):
            if t not in CONTENT_POS or len(w) < 2 and t != "KoreanParticle":
                continue
            seen.add(w)
            tag_of.setdefault(w, t)
            after = {x for x, _ in toks[i + 1:i + 3]}
            before = {x for x, _ in toks[max(0, i - 1):i]}
            if after & NEG_AFTER or before & NEG_BEFORE:
                bound.add(w)
        for w in seen:
            df[w] += 1
            pos_df[w] += label
        for w in bound:
            negbound[w] += 1

    OUT.mkdir(parents=True, exist_ok=True)
    base = sum(l for _, l in sample) / len(sample)
    new_rows, conflict_rows = [], []
    for w, n in df.items():
        if n < MIN_DF:
            continue
        ratio = (pos_df[w] + 1) / (n + 2)  # 라플라스 평활 — 소표본 극단값 완화
        nb = negbound[w] / n
        rec = [w, tag_of[w], n, f"{ratio:.3f}", f"{nb:.3f}", "Y" if nb >= NEGBOUND_CUT else ""]
        if w in knu:
            k = knu[w]
            if (k > 0 and ratio <= 1 - POS_CUT + 0.1) or (k < 0 and ratio >= POS_CUT - 0.1):
                conflict_rows.append(rec + [k])
        elif ratio >= POS_CUT or ratio <= NEG_CUT:
            new_rows.append(rec)

    hdr = ["token", "pos", "df", "pos_ratio", "negbound_ratio", "negbound_flag"]
    new_rows.sort(key=lambda r: -r[2])
    conflict_rows.sort(key=lambda r: -r[2])
    with (OUT / "new_candidates.tsv").open("w", encoding="utf-8", newline="") as f:
        wr = csv.writer(f, delimiter="\t"); wr.writerow(hdr); wr.writerows(new_rows)
    with (OUT / "knu_conflicts.tsv").open("w", encoding="utf-8", newline="") as f:
        wr = csv.writer(f, delimiter="\t"); wr.writerow(hdr + ["knu_polarity"]); wr.writerows(conflict_rows)
    meta = {"seed": SEED, "sample_size": SAMPLE_SIZE, "base_pos_ratio": round(base, 4),
            "min_df": MIN_DF, "pos_cut": POS_CUT, "neg_cut": NEG_CUT, "negbound_cut": NEGBOUND_CUT,
            "conflict_rule": "KNU>0 & ratio<=0.30 또는 KNU<0 & ratio>=0.70",
            "new_candidates": len(new_rows), "knu_conflicts": len(conflict_rows),
            "source": "data/raw/ratings_train.txt (sha256 e03b7d14…)"}
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
