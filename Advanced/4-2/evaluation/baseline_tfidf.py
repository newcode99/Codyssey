"""
4-2 통계 기준선 — TF-IDF + 로지스틱 회귀 (실험 E-06)
설계 목적: 필수 학습 목표 R-3-05("통계 기반과 규칙 기반 비교")의 실측 근거를 Pass 1에서 최소 1회 확보함 (D-05).
  - 학습 데이터: ratings_train.txt에서 층화 추출 (dev 300건과 겹치지 않게 제외) — 기본 1,000건
  - 평가 데이터: 규칙 기반과 완전히 같은 sentiment_test.tsv 1,000건
  - 특징: 문자 n-gram(1~3, 단어 경계 기준) TF-IDF
    → 형태소 분석기에 의존하지 않아, 규칙 기반과의 차이가 "토큰화"가 아닌 "학습 vs 규칙"에서 오도록 함
  - 데이터 양별(10·100·1000) 학습 곡선은 Pass 2 보너스에서 수행 (R-5-04)
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sample_train(n: int, seed: int, exclude_ids: set[str]) -> list[tuple[str, int]]:
    """train에서 dev와 겹치지 않는 n건을 긍정·부정 같은 수로 추출함."""
    rows = []
    with (ROOT / "data" / "raw" / "ratings_train.txt").open(encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == 3 and p[1].strip() and p[0] not in exclude_ids:
                rows.append((p[1].strip(), int(p[2])))
    rnd = random.Random(seed)
    pos = [r for r in rows if r[1] == 1]
    neg = [r for r in rows if r[1] == 0]
    out = rnd.sample(pos, n // 2) + rnd.sample(neg, n - n // 2)
    rnd.shuffle(out)
    return out


def train_and_predict(train: list[tuple[str, int]], test_docs: list[str]) -> list[int]:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression

    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 3), min_df=1, sublinear_tf=True)
    X = vec.fit_transform([d for d, _ in train])
    clf = LogisticRegression(max_iter=2000, random_state=0)
    clf.fit(X, [y for _, y in train])
    return [int(p) for p in clf.predict(vec.transform(test_docs))]
