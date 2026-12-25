"""
4-2 영화 도메인 특화 사전 생성 스크립트 (실험 E-02 후속)
설계 목적: mine_domain_candidates.py가 만든 후보표(results/E-02/*.tsv)에 사람 검토 결정을 적용하여
lexicon/domain_movie.json을 결정론적으로 생성함.
  - 수치(등장 수, 긍정 비율)는 후보표에서만 읽음 — 직접 타이핑 금지 (task-control 장치 7)
  - 채택/제외 결정과 사유는 이 파일에 코드로 고정 — 재실행 시 같은 사전이 나오도록 하기 위함
  - 점수는 긍정 비율 구간 규칙으로만 부여 — 사람이 점수를 임의로 고르지 않기 위함
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "results" / "E-02"
OUT = ROOT / "lexicon" / "domain_movie.json"

# ── 채택 목록 (사람 검토 결과) ─────────────────────────────────────────
# 신규 추가: KNU에 없는 영화 평가어임. 원형은 Okt stem=True 출력 형태와 일치해야 매칭됨
ADD = [
    # 긍정 평가어
    "재밌다", "명작", "여운", "잔잔하다", "깊다", "최고다", "수작", "걸작", "만점", "흥미진진",
    "빠져들다", "감명", "명품", "대작", "아련하다", "쩔다", "굿굿", "쵝오", "소장", "울리다", "눈물나다",
    # 부정 평가어
    "쓰레기", "별로", "막장", "지루함", "진부하다", "졸작", "삼류", "오글거리다", "엉망", "유치",
    "망작", "거지같다", "드럽다", "산만하다", "개판", "개뿔", "표절", "알바", "황당하다", "졸리다",
    "그닥", "전형",
]
# 덮어쓰기: KNU 극성과 영화 리뷰 쓰임이 반대인 감정 표현임 ("슬프다/눈물" = 감동의 신호)
OVERRIDE = ["슬프다", "눈물", "울다", "아프다", "소름", "흘리다", "슬픔", "아픔", "짠하다", "소름끼치다"]

# ── 제외 목록과 사유 (후보표에 있었지만 채택하지 않은 것) ───────────────
EXCLUDE_REASON = {
    "토큰화 부산물": ["재다", "허다", "점도", "반개", "주기도", "쓰래", "개연", "성하다", "건가", "개도",
                     "성도", "이하", "비추다"],
    "기능어·담화 표지 (그 자체로 평가어 아님)": ["다시", "무슨", "차라리", "도대체", "아무리", "대체",
                     "그나마", "그만", "혹시", "통해", "이제야", "우연히", "글쎄", "한참", "단연", "오래",
                     "간만", "그럭저럭", "그다지"],
    "평가 대상·내용 명사 (감성어 아님)": ["마음", "가슴", "수준", "더빙", "의도", "예고편",
                     "제작비", "광고", "홍보", "포장", "손발", "기세", "막판", "어머니", "눈빛", "본방",
                     "추억", "필요없다", "생각나다", "흐르다", "영원하다", "살아가다", "바라보다",
                     "화이팅", "ㅠㅠㅠ", "굳다", "뭐임", "질질", "지르다", "접다", "졸다", "왠만하다",
                     "도저히"],
    "부정 결합 (부정 구문 때문에 비율이 치우침)": ["잊다", "어이", "잊혀지다", "용도", "질리"],
    "문맥 의존 충돌 (덮어쓰기 부적절)": ["높다", "기대하다", "적당하다", "죽음", "환상", "아쉬움", "비극",
                     "무겁다"],
}


def score_new(ratio: float) -> int:
    """신규 단어 점수 규칙: ≥0.85 → +2, ≥0.80 → +1, ≤0.10 → −2, ≤0.20 → −1."""
    if ratio >= 0.85:
        return 2
    if ratio >= 0.80:
        return 1
    if ratio <= 0.10:
        return -2
    if ratio <= 0.20:
        return -1
    raise ValueError(f"후보 기준(0.80/0.20) 밖의 비율: {ratio}")


def score_override(ratio: float) -> int:
    """덮어쓰기 점수 규칙: ≥0.85 → +2, ≥0.70 → +1 (충돌 후보 기준이 0.70이므로 하한을 맞춤)."""
    if ratio >= 0.85:
        return 2
    if ratio >= 0.70:
        return 1
    raise ValueError(f"덮어쓰기 기준(0.70) 밖의 비율: {ratio}")


def read_tsv(path: Path) -> dict[str, dict]:
    """후보표를 {토큰: 행} 사전으로 읽음."""
    with path.open(encoding="utf-8") as f:
        return {r["token"]: r for r in csv.DictReader(f, delimiter="\t")}


def main() -> int:
    new = read_tsv(SRC / "new_candidates.tsv")
    conf = read_tsv(SRC / "knu_conflicts.tsv")
    excluded = {w for ws in EXCLUDE_REASON.values() for w in ws}

    # 검증 1: 채택 단어는 반드시 후보표에 있어야 함 (근거 없는 단어 금지)
    missing = [w for w in ADD if w not in new] + [w for w in OVERRIDE if w not in conf]
    # 검증 2: 채택과 제외가 겹치면 안 됨
    overlap = (set(ADD) | set(OVERRIDE)) & excluded
    # 검증 3: 부정 결합 표시 단어는 채택 불가
    bound = [w for w in ADD if new[w]["negbound_flag"] == "Y"] if not missing else []
    if missing or overlap or bound:
        print(f"[FAIL] 후보표 미존재 {missing} / 채택·제외 중복 {sorted(overlap)} / 부정결합 채택 {bound}")
        return 1

    entries = []
    for w in ADD:
        r = new[w]; ratio = float(r["pos_ratio"])
        entries.append({"word": w, "polarity": score_new(ratio), "action": "add", "knu_polarity": None,
                        "pos": r["pos"], "df": int(r["df"]), "pos_ratio": ratio})
    for w in OVERRIDE:
        r = conf[w]; ratio = float(r["pos_ratio"])
        entries.append({"word": w, "polarity": score_override(ratio), "action": "override",
                        "knu_polarity": int(r["knu_polarity"]), "pos": r["pos"], "df": int(r["df"]),
                        "pos_ratio": ratio})

    reviewed = set(new) | set(conf)
    unreviewed = sorted(reviewed - set(ADD) - set(OVERRIDE) - excluded)
    meta = json.loads((SRC / "meta.json").read_text(encoding="utf-8"))
    doc = {
        "name": "domain_movie",
        "description": "NSMC 영화 리뷰 도메인 특화 감성 사전 (KNU 보강용: 신규 추가 + 극성 덮어쓰기)",
        "source_experiment": "E-02",
        "source_meta": meta,
        "scoring_rule": {"add": "≥0.85:+2, ≥0.80:+1, ≤0.10:−2, ≤0.20:−1",
                         "override": "≥0.85:+2, ≥0.70:+1"},
        "counts": {"add": len(ADD), "override": len(OVERRIDE), "total": len(entries),
                   "candidates_reviewed": len(reviewed), "excluded": len(excluded & reviewed),
                   "unreviewed": len(unreviewed)},
        "excluded": {k: [w for w in v if w in reviewed] for k, v in EXCLUDE_REASON.items()},
        "unreviewed": unreviewed,
        "entries": entries,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(doc["counts"], ensure_ascii=False))
    if unreviewed:
        print(f"[WARN] 검토되지 않은 후보: {unreviewed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
