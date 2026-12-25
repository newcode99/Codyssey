"""
4-2 감성 분석 단위 테스트 — 원문 요구 예시, 부정·강조·이중부정, 사전 분리, 토크나이저 공통 동작
설계 목적: 특히 이중부정은 NSMC test 1,000건에서 한 번도 등장하지 않았으므로(E-05) 단위 테스트로 동작을 증명함.
  Okt 테스트는 JAVA_HOME이 없으면 건너뜀 (규칙 토크나이저 테스트는 항상 실행).
"""
import os

import pytest

from sentiment.analyzer import RuleConfig, SentimentAnalyzer
from sentiment.lexicon import INTENSIFIERS, Lexicon

LEX = Lexicon()
TOKENIZERS = ["rule"] + (["okt"] if os.environ.get("JAVA_HOME") else [])


@pytest.fixture(scope="module", params=TOKENIZERS)
def analyzer(request):
    return SentimentAnalyzer(request.param, lexicon=LEX)


def score(a, text):
    return a.analyze(text).score


def test_spec_example_section8(analyzer):
    """원문 §8: '이 식당은 정말 맛있지 않았어요' → (+2)×(−1)×1.5 = −3, 부정."""
    r = analyzer.analyze("이 식당은 정말 맛있지 않았어요")
    assert r.score == -3 and r.label == 0


def test_negation_post(analyzer):
    assert score(analyzer, "좋지 않다") < 0                  # 원문 예시 "좋지 않다" → 부정


def test_negation_pre(analyzer):
    assert score(analyzer, "안 좋아요") < 0


def test_intensifier_strengthens(analyzer):
    """원문 예시 "매우 좋다" → 강한 긍정: 강조어 없는 '좋다'보다 점수가 커야 함."""
    assert score(analyzer, "매우 좋다") > score(analyzer, "좋다") > 0


def test_double_negation_single_pattern(analyzer):
    """이중부정 '-지 않은 건 아니다': 원래 극성(나쁘다 −2) 유지, 강도 ×0.5 → −1."""
    assert score(analyzer, "나쁘지 않은 건 아니다") == -1


def test_double_negation_differs_from_single(analyzer):
    """단순 부정 '나쁘지 않다'(긍정)와 이중부정은 반대 방향이어야 함 (T-09)."""
    assert score(analyzer, "나쁘지 않다") > 0 > score(analyzer, "나쁘지 않은 건 아니다")


def test_double_negation_rule_off_gives_wrong_sign(analyzer):
    """이중부정 규칙을 끄면 올바른 부정 판정(−1)이 나오지 않음 — 규칙의 존재 이유.

    규칙 상호작용 기록: 고립 부정어 규칙 추가 전에는 +2(단순 부정만 적용)였고,
    추가 후에는 '아니다'가 고립 부정어(−2)로 계산되어 (−2)×(−1) + (−2) = 0(판정 불가)이 됨.
    어느 쪽이든 정답 방향(부정)이 아님 → 규칙 하나의 추가가 다른 규칙의 결과를 바꾼 사례 (README §6.3).
    """
    a = SentimentAnalyzer(analyzer.tok.name, RuleConfig(double_negation=False), LEX)
    assert a.analyze("나쁘지 않은 건 아니다").score >= 0


def test_lexical_negative_not_flipped(analyzer):
    """'맛없다'는 한 단어로 부정 — 부정어로 쪼개 반전하지 않음 (T-07)."""
    assert score(analyzer, "이건 맛없다") < 0


def test_orphan_negator_keeps_lexicon_polarity(analyzer):
    """반전 대상 없는 '없다'는 사전 극성 사용 (dev 진단으로 추가한 규칙)."""
    assert score(analyzer, "할말이 없다") < 0


def test_intensifier_not_scored_as_sentiment():
    """강조어는 감성어 테이블과 분리 — '매우'만 있는 문장은 0점 (원문 예시 dict 혼재 오류 방지, T-13)."""
    for w in INTENSIFIERS:
        assert LEX.lookup(w) is None or w in ("참",), w


def test_domain_override():
    """도메인 덮어쓰기: KNU '소름' −2 → 영화 도메인 +1."""
    assert LEX.lookup("소름") == 1 and Lexicon(use_domain=False).lookup("소름") == -2


def test_undecided_when_no_term(analyzer):
    r = analyzer.analyze("오늘 극장에 갔다")
    assert r.label is None and r.label_name == "판정 불가"
