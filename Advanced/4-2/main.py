"""
4-2 규칙 기반 정보 추출 + 감성 분석 CLI
사용법:
  python main.py --text '문의: support@company.co.kr, 2024년 3월 15일 결제한 50,000원 환불 부탁드려요'
  python main.py --text '정말 재미없어요' --tokenizer rule
  python main.py --text '...' --json                 # 구조화 결과(JSON) 출력
  python main.py --text '...' --no-negation          # 규칙 끄고 비교
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import argparse
import json
import sys


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="규칙 기반 정보 추출(정규식) + 감성 사전 분석")
    p.add_argument("--text", required=True, help="분석할 문장")
    p.add_argument("--tokenizer", choices=["okt", "rule"], default="okt",
                   help="형태소 분석기: okt(기본, JAVA_HOME 필요) | rule(직접 정의한 규칙)")
    p.add_argument("--json", action="store_true", help="JSON 형식으로 출력")
    p.add_argument("--no-trace", action="store_true", help="감성 분석 과정 생략, 최종 판정만 출력")
    p.add_argument("--no-negation", action="store_true", help="부정어 규칙 끄기")
    p.add_argument("--no-intensifier", action="store_true", help="강조어 규칙 끄기")
    p.add_argument("--no-double-negation", action="store_true", help="이중부정 규칙 끄기")
    p.add_argument("--flip", choices=["full", "damp"], default="full",
                   help="부정 반전 방식: full ×(−1) | damp ×(−0.5)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    from pipeline import InquiryPipeline
    from sentiment.analyzer import RuleConfig
    from sentiment.tokenizers import TokenizerUnavailable

    cfg = RuleConfig(negation=not args.no_negation, intensifier=not args.no_intensifier,
                     double_negation=not args.no_double_negation, flip_mode=args.flip)
    try:
        pipe = InquiryPipeline(args.tokenizer, cfg)
    except (TokenizerUnavailable, FileNotFoundError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 2
    out = pipe.run(args.text)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(InquiryPipeline.render(out, show_trace=not args.no_trace))
    return 0


if __name__ == "__main__":
    sys.exit(main())
