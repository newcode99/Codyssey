"""
4-2 감성 사전 및 규칙 어휘 테이블
설계 목적: KNU 사전 + 영화 도메인 사전(add/override)을 병합하고, 부정어·강조어를 감성어와 분리된 테이블로 관리함.
  - 원문 참고 예시처럼 감성어·부정어·강조어를 한 dict에 섞으면 "매우"가 +1.5짜리 감성어로 합산되는
    오류가 생기므로 테이블을 분리함 (R-D-06, T-13)
  - KNU 다어절 표제어("가격이 싸다")는 공백을 제거한 키로 보관하고, 원형 토큰 2~4개를 이어 붙여 대조함 (L-03)
  - KNU의 '없다'(−1)는 감성어가 아니라 부정어로 처리함 — 부정 규칙이 켜져 있을 때 감성 조회에서 제외 (T-07, L-04)
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
KNU_PATH = ROOT / "data" / "raw" / "SentiWord_info.json"
DOMAIN_PATH = ROOT / "lexicon" / "domain_movie.json"

# 뒤에서 앞 감성어를 뒤집는 부정어 (원형 기준) — "좋지 않다", "좋지 못하다", "좋은 건 아니다", "재미가 없다"
NEGATORS_POST = {"않다", "못하다", "아니다", "없다"}
# 앞에서 뒤 감성어를 뒤집는 부정어 (원문형 기준) — "안 좋다", "못 보겠다"
NEGATORS_PRE = {"안", "못"}
# 이중부정 패턴의 연결 명사 — "-지 않은 [것/건/거] 아니다"
DOUBLE_NEG_LINK = {"것", "건", "거"}

# 강조어(>1)·완화어(<1) 가중치 — 품사가 아니라 어휘 목록으로 판정함 (Okt가 '정말'을 Noun으로 태깅, E-01 T-19)
INTENSIFIERS = {
    "너무": 1.5, "정말": 1.5, "진짜": 1.5, "매우": 1.5, "완전": 1.5, "엄청": 1.5, "아주": 1.5,
    "굉장히": 1.5, "무척": 1.5, "몹시": 1.5, "넘": 1.5, "되게": 1.5, "참": 1.5, "핵": 1.5,
    "좀": 0.5, "조금": 0.5, "약간": 0.5, "살짝": 0.5, "다소": 0.5,
}


class Lexicon:
    """병합 감성 사전 — 1어절 조회 + 다어절 조회 + 출처 추적."""

    def __init__(self, use_domain: bool = True, knu_path: Path = KNU_PATH,
                 domain_path: Path = DOMAIN_PATH) -> None:
        if not knu_path.exists():
            raise FileNotFoundError(f"KNU 사전 없음: {knu_path} — `python scripts/fetch_data.py` 먼저 실행할 것")
        data = json.loads(knu_path.read_text(encoding="utf-8-sig"))
        self.single: dict[str, float] = {}
        self.multi: dict[str, float] = {}     # 공백 제거 키 → 극성
        self.source: dict[str, str] = {}      # 표제어 → "knu" | "domain_add" | "domain_override"
        for d in data:
            pol = int(d["polarity"])
            if pol == 0:
                continue                      # 중립 표제어는 점수에 기여하지 않으므로 제외
            w = d["word"].strip()
            if " " in w:
                self.multi[w.replace(" ", "")] = pol
            else:
                self.single[w] = pol
            self.source[w.replace(" ", "")] = "knu"
        self.knu_size = len(data)
        self.domain_size = 0
        if use_domain:
            dom = json.loads(domain_path.read_text(encoding="utf-8"))
            for e in dom["entries"]:
                self.single[e["word"]] = e["polarity"]
                self.source[e["word"]] = "domain_" + e["action"]
            self.domain_size = len(dom["entries"])

    @property
    def known_words(self) -> set[str]:
        """규칙 토크나이저가 원형 후보를 고를 때 쓰는 알려진 어휘 전체."""
        return set(self.single) | NEGATORS_POST | NEGATORS_PRE | set(INTENSIFIERS) | DOUBLE_NEG_LINK

    def lookup(self, word: str) -> Optional[float]:
        """1어절 극성 조회."""
        return self.single.get(word)

    def lookup_multi(self, joined: str) -> Optional[float]:
        """다어절 극성 조회 (원형 토큰을 공백 없이 이어 붙인 문자열)."""
        return self.multi.get(joined)
