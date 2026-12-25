"""
4-2 외부 데이터 내려받기 및 무결성 검증 스크립트
설계 목적: KNU 감성사전(라이선스 표기 없음)을 저장소에 재배포하지 않고, 커밋 해시로 고정한 원본을
설치 시점에 내려받아 SHA-256으로 동일성을 검증함 (decision_log D-03).
NSMC는 CC0이지만 용량(약 19MB)과 재현성을 위해 같은 방식으로 관리함.
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

# 프로젝트 루트(Advanced/4-2) 기준 원본 데이터 저장 위치임 (.gitignore 대상)
RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

# 커밋 해시 고정 원본 목록임 — master 브랜치 변경에 영향받지 않기 위한 고정
KNU_COMMIT = "c95a8a9bcb78ef92e3f8ddd277abaf31451d9f23"   # 2019-04-22 커밋
NSMC_COMMIT = "cc0670e872d4ac27bfe36c87456783004b39ef6c"  # 2016-06-28 커밋

SOURCES = {
    "SentiWord_info.json": {
        "url": f"https://raw.githubusercontent.com/park1200656/KnuSentiLex/{KNU_COMMIT}/data/SentiWord_info.json",
        "sha256": "a455872e74a18330ea7c7938402acd236eb1d3efbc6f3ffe3510ba0503feae20",
        "license": "표기 없음 (출처: KNU 한국어 감성사전, 군산대 Data Intelligence Lab)",
    },
    "ratings_train.txt": {
        "url": f"https://raw.githubusercontent.com/e9t/nsmc/{NSMC_COMMIT}/ratings_train.txt",
        "sha256": "e03b7d14e9e41be8d464a28057cd25d7396c53e67aa7fd5f7e552c59b0ee2940",
        "license": "CC0 1.0 (출처: Naver Sentiment Movie Corpus, e9t/nsmc)",
    },
    "ratings_test.txt": {
        "url": f"https://raw.githubusercontent.com/e9t/nsmc/{NSMC_COMMIT}/ratings_test.txt",
        "sha256": "8ac9f64052f11dbf6ae0acb5e038f03d90a76f0eda7820cfb3a92d02edfcebda",
        "license": "CC0 1.0 (출처: Naver Sentiment Movie Corpus, e9t/nsmc)",
    },
}


def sha256_of(path: Path) -> str:
    """파일 전체의 SHA-256 16진 문자열을 계산함."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_all() -> int:
    """고정 원본을 내려받고 해시를 검증함. 불일치 시 0이 아닌 종료 코드 반환함."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, meta in SOURCES.items():
        dest = RAW_DIR / name
        if not dest.exists():
            print(f"[INFO] 내려받기: {name}")
            urllib.request.urlretrieve(meta["url"], dest)
        actual = sha256_of(dest)
        expected = meta["sha256"]
        if expected and actual != expected:
            print(f"[FAIL] 해시 불일치: {name}\n       기대 {expected}\n       실제 {actual}")
            failed += 1
        else:
            state = "검증 통과" if expected else "기대값 미기록"
            print(f"[OK]   {name}  sha256={actual}  ({state})")
    return failed


if __name__ == "__main__":
    sys.exit(1 if fetch_all() else 0)
