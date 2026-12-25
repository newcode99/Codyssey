"""
4-2 감성 사전 기반 분석기 — 점수 합산 + 부정어 반전 + 강조어 가중 + 이중부정 단일 패턴
설계 목적: 원문 최소 요구 5요소(R-4-15)를 규칙 단위로 켜고 끌 수 있게 구현함 (전후 비교 R-4-21).
  처리 순서 (각 단계는 trace에 기록 — 해석 가능성의 증거, R-1-07·R-8-03)
    ① 토큰화          : 토크나이저 어댑터 (okt | rule)
    ② 다어절 감성어   : 원형 토큰 2~4개를 이어 붙여 KNU 다어절 표제어와 대조 (최장일치)
    ③ 역할 표시       : 부정어(앞/뒤)·강조어는 감성어가 아닌 연산자로 표시
    ④ 1어절 감성어    : 원형 → 원문형 순으로 사전 조회
    ⑤ 강조어 가중     : 강조어 뒤 3토큰 안의 첫 감성어에 가중치 곱함
    ⑥ 이중부정        : [감성어][않다/못하다/없다][것/건/거][아니다] → 원래 극성 유지, 강도 ×0.5
    ⑦ 후치 부정       : 부정어 앞 2토큰 안의 가장 가까운 감성어 반전
    ⑧ 전치 부정       : '안/못' 뒤 2토큰 안의 첫 감성어 반전
    ⑨ 합산·판정       : 점수 > 0 긍정(만족) / < 0 부정(불만) / = 0 판정 불가 (D-08)
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .lexicon import (DOUBLE_NEG_LINK, INTENSIFIERS, NEGATORS_POST, NEGATORS_PRE, Lexicon)
from .tokenizers import Token, make_tokenizer


@dataclass
class RuleConfig:
    """규칙 스위치 — ablation(구성요소 on/off 비교)을 위한 설정."""
    negation: bool = True
    intensifier: bool = True
    double_negation: bool = True
    multiword: bool = True
    flip_mode: str = "full"        # full: ×(−1) 원문 예시 정합 / damp: ×(−0.5) 감쇠 반전 (D-10)
    int_window: int = 3            # 강조어 적용 범위 (토큰 수)
    neg_window: int = 2            # 부정어 적용 범위 (토큰 수)

    @property
    def flip(self) -> float:
        return -1.0 if self.flip_mode == "full" else -0.5


@dataclass
class Term:
    """감성어 1개 — 토큰 구간, 표기, 사전 극성, 누적 배수, 적용된 규칙 기록."""
    start: int
    end: int                       # 마지막 토큰 다음 인덱스 (반열림 구간)
    text: str
    base: float
    source: str
    mult: float = 1.0
    flipped: bool = False
    notes: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        return self.base * self.mult


@dataclass
class SentimentResult:
    text: str
    score: float
    label: Optional[int]           # 1 긍정 / 0 부정 / None 판정 불가
    tokens: list[Token]
    terms: list[Term]
    trace: list[str]

    @property
    def label_name(self) -> str:
        return {1: "긍정(만족)", 0: "부정(불만)", None: "판정 불가"}[self.label]


def _fmt(x: float) -> str:
    return f"{x:+g}"


class SentimentAnalyzer:
    def __init__(self, tokenizer: str = "okt", config: Optional[RuleConfig] = None,
                 lexicon: Optional[Lexicon] = None) -> None:
        self.cfg = config or RuleConfig()
        self.lex = lexicon or Lexicon()
        self.tok = make_tokenizer(tokenizer, self.lex.known_words)

    # ── 메인 ─────────────────────────────────────────────────────────
    def analyze(self, text: str) -> SentimentResult:
        cfg, lex = self.cfg, self.lex
        toks = self.tok.tokenize(text)
        n = len(toks)
        trace = [f"1. 토큰화 ({self.tok.name}): " + "[" + ", ".join(
            t.surface if t.surface == t.lemma else f"{t.surface}→{t.lemma}" for t in toks) + "]"]
        consumed = [False] * n
        terms: list[Term] = []

        # ② 다어절 감성어 (최장일치)
        #   규칙 연산자(강조어·부정어)를 품은 다어절 표제어는, 해당 규칙이 켜져 있으면 통째로 매칭하지 않음.
        #   KNU의 "매우 좋다"(+2)를 통째로 잡으면 강조어가 무시되어 원문 요구 "매우 좋다 → 강한 긍정"이 실패하고,
        #   "재미가 없다"(−1)를 통째로 잡으면 부정 규칙이 우회됨 → 규칙의 조합 계산에 맡김
        ops = (set(INTENSIFIERS) if cfg.intensifier else set()) | \
              ((NEGATORS_POST | NEGATORS_PRE) if cfg.negation else set())
        if cfg.multiword:
            i = 0
            while i < n:
                for L in (4, 3, 2):
                    if i + L <= n and not any(t.lemma in ops or t.surface in ops for t in toks[i:i + L]):
                        key = "".join(t.lemma for t in toks[i:i + L])
                        pol = lex.lookup_multi(key)
                        if pol is not None:
                            terms.append(Term(i, i + L, " ".join(t.lemma for t in toks[i:i + L]), pol, "knu_multi"))
                            for k in range(i, i + L):
                                consumed[k] = True
                            i += L
                            break
                else:
                    i += 1

        # ③ 역할 표시
        role: list[Optional[str]] = [None] * n
        for i, t in enumerate(toks):
            if consumed[i]:
                continue
            if cfg.negation and t.lemma in NEGATORS_POST:
                role[i] = "neg_post"
            elif cfg.negation and t.surface in NEGATORS_PRE:
                role[i] = "neg_pre"
            elif cfg.intensifier and (t.surface in INTENSIFIERS or t.lemma in INTENSIFIERS):
                role[i] = "int"

        # ④ 1어절 감성어
        for i, t in enumerate(toks):
            if consumed[i] or role[i]:
                continue
            for form in (t.lemma, t.surface):
                pol = lex.lookup(form)
                if pol is not None:
                    terms.append(Term(i, i + 1, form, pol, lex.source.get(form, "knu")))
                    break
        terms.sort(key=lambda x: x.start)
        trace.append("2. 감성어 탐지: " + (", ".join(f"{x.text}({_fmt(x.base)}, {x.source})" for x in terms)
                                        if terms else "없음"))

        # ⑤ 강조어
        applied = []
        for i in range(n):
            if role[i] != "int":
                continue
            w = INTENSIFIERS.get(toks[i].surface) or INTENSIFIERS[toks[i].lemma]
            tgt = next((x for x in terms if i < x.start <= i + cfg.int_window), None)
            if tgt:
                tgt.mult *= w
                tgt.notes.append(f"강조어 '{toks[i].surface}' ×{w}")
                applied.append(f"'{toks[i].surface}' → {tgt.text} ×{w}")
        if cfg.intensifier:
            trace.append("3. 강조어: " + (", ".join(applied) if applied else "없음"))

        # ⑥ 이중부정 (단일 패턴)
        used = [False] * n
        doubles = []
        if cfg.negation and cfg.double_negation:
            for x in terms:
                j1 = next((j for j in range(x.end, min(n, x.end + cfg.neg_window))
                           if role[j] == "neg_post" and toks[j].lemma != "아니다"), None)
                if j1 is None:
                    continue
                link = next((j for j in range(j1 + 1, min(n, j1 + 3)) if toks[j].lemma in DOUBLE_NEG_LINK
                             or toks[j].surface in DOUBLE_NEG_LINK), None)
                if link is None:
                    continue
                j2 = next((j for j in range(link + 1, min(n, link + 3))
                           if role[j] == "neg_post" and toks[j].lemma == "아니다"), None)
                if j2 is None:
                    continue
                x.mult *= 0.5
                x.flipped = True                       # 이후 단순 부정 규칙이 다시 뒤집지 않도록 표시
                used[j1] = used[j2] = True
                x.notes.append("이중부정 → 원래 극성 유지, 강도 ×0.5")
                doubles.append(f"{x.text} + {toks[j1].surface} + {toks[link].surface} + {toks[j2].surface}")

        # ⑦ 후치 부정
        negs = []
        if cfg.negation:
            for j in range(n):
                if role[j] != "neg_post" or used[j]:
                    continue
                tgt = next((x for x in sorted(terms, key=lambda t: -t.end)
                            if x.end <= j and j - x.end <= cfg.neg_window and not x.flipped), None)
                if tgt:
                    tgt.mult *= cfg.flip
                    tgt.flipped = True
                    tgt.notes.append(f"후치 부정 '{toks[j].surface}' ×{cfg.flip:g}")
                    negs.append(f"'{toks[j].surface}' → {tgt.text} 반전")
                else:
                    # 고립 부정어: 반전할 감성어가 범위 안에 없으면 부정어 자신의 사전 극성을 사용함
                    #   "할말이 없다", "이건 아니네"처럼 '없다'·'아니다'가 단독으로 부정 신호인 경우 (dev 진단, E-04 v1)
                    #   → '없다'의 이중 역할(연산자/감성어)을 문맥으로 가름 (T-07, L-04)
                    pol = lex.lookup(toks[j].lemma)
                    if pol is not None:
                        terms.append(Term(j, j + 1, toks[j].lemma, pol, "knu_orphan_negator",
                                          notes=["고립 부정어 — 사전 극성 사용"]))
                        negs.append(f"'{toks[j].surface}' 고립 → 사전 극성 {_fmt(pol)}")
            terms.sort(key=lambda x: x.start)
            # ⑧ 전치 부정
            for j in range(n):
                if role[j] != "neg_pre":
                    continue
                tgt = next((x for x in terms if j < x.start <= j + cfg.neg_window and not x.flipped), None)
                if tgt:
                    tgt.mult *= cfg.flip
                    tgt.flipped = True
                    tgt.notes.append(f"전치 부정 '{toks[j].surface}' ×{cfg.flip:g}")
                    negs.append(f"'{toks[j].surface}' → {tgt.text} 반전")
            trace.append("4. 부정어: " + (", ".join(negs) if negs else "없음"))
            if cfg.double_negation:
                trace.append("5. 이중부정: " + (", ".join(doubles) if doubles else "없음"))

        # ⑨ 합산·판정
        score = round(sum(x.score for x in terms), 6)
        label = 1 if score > 0 else 0 if score < 0 else None
        expr = " + ".join(f"({_fmt(x.base)})" + ("" if x.mult == 1 else f"×{x.mult:g}") for x in terms) or "0"
        trace.append(f"계산: {expr} = {score:g}")
        res = SentimentResult(text, score, label, toks, terms, trace)
        trace.append(f"최종 판정: {res.label_name}")
        return res
