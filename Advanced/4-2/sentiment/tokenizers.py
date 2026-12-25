"""
4-2 토크나이저 어댑터 — Okt(주 분석기) + 규칙 토크나이저(비교 분석기)
설계 목적: 감성 엔진이 분석기 종류를 모른 채 같은 Token 규격만 보도록 분리함 (D-01).
  - OktTokenizer : KoNLPy Okt, norm=True. stem=False(원문형)와 stem=True(원형)를 함께 돌려 짝지음
  - RuleTokenizer: 외부 의존성 없이 직접 정의한 규칙(조사·어미 떼기 + 불규칙 활용 복원)으로 원형 추정
    → "토큰화도 규칙으로 정의할 수 있는가"를 같은 데이터에서 비교하기 위한 장치
  - 조용한 자동 대체 없음: Okt 요청 시 JVM이 없으면 원인과 해결법을 담은 예외를 냄
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Iterable, Optional


@dataclass(frozen=True)
class Token:
    """토큰 1개 — 원문형(surface), 원형(lemma), 품사(pos)."""
    surface: str
    lemma: str
    pos: str


class TokenizerUnavailable(RuntimeError):
    """분석기를 실행할 수 없는 환경임을 알리는 예외."""


# ═══════════════════════════════════════════════════════════════════════
# A. Okt
# ═══════════════════════════════════════════════════════════════════════
class OktTokenizer:
    name = "okt"

    def __init__(self) -> None:
        if not os.environ.get("JAVA_HOME"):
            raise TokenizerUnavailable(
                "Okt 실행에는 JVM이 필요함. JAVA_HOME 환경변수를 설정할 것 "
                "(예: export JAVA_HOME=/opt/homebrew/opt/openjdk/libexec/openjdk.jdk/Contents/Home). "
                "Java 없이 실행하려면 --tokenizer rule 사용."
            )
        from konlpy.tag import Okt   # JVM 기동 비용이 커서 지연 import함
        self._okt = Okt()
        self.misaligned = 0          # 원문형·원형 토큰 수 불일치 횟수 (T-21 검증용 계수)
        self.calls = 0               # 실제 분석 호출 수 (캐시 제외)
        self._cache: dict[str, list[Token]] = {}   # 같은 문장을 여러 규칙 설정으로 평가할 때 재분석 방지

    def tokenize(self, text: str) -> list[Token]:
        """원문형과 원형 결과를 짝지어 Token 목록으로 반환함."""
        if text in self._cache:
            return self._cache[text]
        self.calls += 1
        surf = self._okt.pos(text, norm=True, stem=False)
        lem = self._okt.pos(text, norm=True, stem=True)
        if len(surf) == len(lem):
            out = [Token(s, l, p) for (s, _), (l, p) in zip(surf, lem)]
        else:
            self.misaligned += 1     # 짝이 안 맞으면 원형만 사용 (원문형 = 원형으로 대체)
            out = [Token(l, l, p) for l, p in lem]
        self._cache[text] = out
        return out


# ═══════════════════════════════════════════════════════════════════════
# C. 규칙 토크나이저
# ═══════════════════════════════════════════════════════════════════════
# 한글 음절 = 0xAC00 + (초성×21 + 중성)×28 + 종성
_BASE, _JUNG_N, _JONG_N = 0xAC00, 21, 28
_JONG_B, _JONG_L = 17, 8        # 종성 인덱스: ㅂ=17, ㄹ=8
_JUNG_YEO, _JUNG_I = 6, 20      # 중성 인덱스: ㅕ=6, ㅣ=20


def _split(ch: str) -> Optional[tuple[int, int, int]]:
    """한글 음절을 (초성, 중성, 종성) 인덱스로 분해함. 한글이 아니면 None."""
    code = ord(ch) - _BASE
    if not (0 <= code < 11172):
        return None
    return code // (_JUNG_N * _JONG_N), (code % (_JUNG_N * _JONG_N)) // _JONG_N, code % _JONG_N


def _join(cho: int, jung: int, jong: int) -> str:
    """(초성, 중성, 종성) 인덱스를 한글 음절로 합성함."""
    return chr(_BASE + (cho * _JUNG_N + jung) * _JONG_N + jong)


# 조사 목록 — 긴 것부터 시도 (최장일치)
JOSA = sorted("은 는 이 가 을 를 에 에서 에게 으로 로 도 만 의 와 과 랑 이랑 한테 께 까지 부터 처럼 보다 "
              "이라 라 이나 나 이야 야 이에요 예요 이고 고".split(), key=len, reverse=True)
# 어미 목록 — 긴 것부터 시도. 앞의 '았/었/했'은 과거 시제
EOMI = sorted("었었는데 았었는데 었는데 았는데 했는데 었어요 았어요 했어요 었습니다 았습니다 했습니다 습니다 "
              "었다 았다 했다 었음 았음 했음 었고 았고 했고 었지만 았지만 했지만 는데 은데 지만 네요 "
              "어요 아요 해요 어서 아서 해서 으니 니까 고요 군요 구나 는 은 을 고 게 지 다 요 음 임 서 기"
              .split(), key=len, reverse=True)
_WORD = re.compile(r"[가-힣A-Za-z0-9ㄱ-ㅎㅏ-ㅣ]+")


def _irregular_restores(stem: str) -> Iterable[str]:
    """어간 후보에 불규칙 활용 복원 규칙을 적용한 추가 원형 후보를 생성함."""
    if not stem:
        return
    last = _split(stem[-1])
    # 축약 복원: 느려(ㅕ, 받침 없음) → 느리 (ㅣ+어 → ㅕ 축약을 되돌림)
    if last and last[1] == _JUNG_YEO and last[2] == 0:
        yield stem[:-1] + _join(last[0], _JUNG_I, 0) + "다"
    # ㅂ 불규칙: 아쉬워·아쉬운 → 아쉽다 (어간 끝 ㅂ이 우/워로 바뀐 것을 되돌림)
    if stem[-1] in "워운" and len(stem) >= 2:
        prev = _split(stem[-2])
        if prev and prev[2] == 0:
            yield stem[:-2] + _join(prev[0], prev[1], _JONG_B) + "다"
    # 르 불규칙: 몰라 → 모르다 (앞 음절 받침 ㄹ + 라/러)
    if stem[-1] in "라러" and len(stem) >= 2:
        prev = _split(stem[-2])
        if prev and prev[2] == _JONG_L:
            yield stem[:-2] + _join(prev[0], prev[1], 0) + "르다"
    # 하다 용언: 실망했/실망해 → 실망하다
    if stem[-1] in "했해한하":
        yield stem[:-1] + "하다"


class RuleTokenizer:
    """사전 안내형 규칙 토크나이저 — 어절마다 원형 후보를 만들고, 알려진 어휘에 있는 첫 후보를 원형으로 고름."""
    name = "rule"

    def __init__(self, known: Optional[set[str]] = None) -> None:
        self.known = known or set()   # 감성 사전 + 부정어 + 강조어 (Lexicon이 주입함)

    def candidates(self, word: str) -> list[str]:
        """어절 하나에 대한 원형 후보 목록을 우선순위 순으로 생성함."""
        cands = [word]
        for j in JOSA:                                   # 1) 조사 떼기 (체언)
            if word.endswith(j) and len(word) > len(j):
                cands.append(word[: -len(j)])
                break
        for e in EOMI:                                   # 2) 어미 떼기 (용언) + 원형 '다' 붙이기
            if word.endswith(e) and len(word) > len(e):
                stem = word[: -len(e)]
                cands += [stem + "다", stem, *_irregular_restores(stem)]
        cands += list(_irregular_restores(word))         # 3) 어미 없이 활용형으로 끝난 경우 (아쉬워, 몰라)
        return cands

    def tokenize(self, text: str) -> list[Token]:
        """공백·문장부호로 어절을 나누고 각 어절의 원형을 추정함."""
        out = []
        for w in _WORD.findall(text):
            lemma = next((c for c in self.candidates(w) if c in self.known), w)
            out.append(Token(w, lemma, "Rule"))
        return out


def make_tokenizer(name: str, known: Optional[set[str]] = None):
    """이름으로 토크나이저를 생성함 (okt | rule). 자동 대체 없음."""
    if name == "okt":
        return OktTokenizer()
    if name == "rule":
        return RuleTokenizer(known)
    raise ValueError(f"알 수 없는 토크나이저: {name} (okt | rule)")
