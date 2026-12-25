"""
4-2 감성 평가 데이터 분할 스크립트 (D-04)
설계 목적: 규칙 개발용(dev)과 최종 평가용(test)을 물리적으로 다른 원천에서 층화 추출하여 데이터 누수를 차단함.
  - dev  : ratings_train.txt 에서 긍정 150 + 부정 150 = 300건 (규칙·오분류 원인 검토용)
  - test : ratings_test.txt  에서 긍정 500 + 부정 500 = 1,000건 (최종 측정 전용, 1회)
  - 원문 요구 "레이블 데이터 100개 이상"(R-4-20)의 10배 — 문장 1개가 0.1%p에 해당하여 규칙 전후 차이를 해상할 수 있음
  - NSMC는 CC0 라이선스이므로 분할 결과는 저장소에 포함함
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "data"
SEED = 2026


def load(path: Path) -> list[tuple[str, str, int]]:
    rows = []
    with path.open(encoding="utf-8") as f:
        next(f)
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == 3 and p[1].strip():
                rows.append((p[0], p[1].strip(), int(p[2])))
    return rows


def stratified(rows, per_class: int, seed: int):
    rnd = random.Random(seed)
    pos = [r for r in rows if r[2] == 1]
    neg = [r for r in rows if r[2] == 0]
    out = rnd.sample(pos, per_class) + rnd.sample(neg, per_class)
    rnd.shuffle(out)
    return out


def write(rows, path: Path) -> None:
    with path.open("w", encoding="utf-8") as f:
        f.write("id\tdocument\tlabel\n")
        for r in rows:
            f.write(f"{r[0]}\t{r[1]}\t{r[2]}\n")


if __name__ == "__main__":
    dev = stratified(load(RAW / "ratings_train.txt"), 150, SEED)
    test = stratified(load(RAW / "ratings_test.txt"), 500, SEED)
    write(dev, OUT / "sentiment_dev.tsv")
    write(test, OUT / "sentiment_test.tsv")
    print(f"dev {len(dev)}건 (긍정 {sum(r[2] for r in dev)}) / test {len(test)}건 (긍정 {sum(r[2] for r in test)}) / seed {SEED}")
