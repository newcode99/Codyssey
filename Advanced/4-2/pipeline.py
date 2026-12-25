"""
4-2 통합 파이프라인 — 입력 1개 → 정보 추출 + 감성 판정
설계 목적: 원문 §1 실무 시나리오(고객 문의에서 연락처·날짜·금액 추출 후 불만/만족 판단)를 시연하는 단일 진입점.
  요구 분류상 '참고(선택)'이지만(R-1-09), README §2 실행 예시(main.py --text)의 출력 형식을 담당함.
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

from typing import Optional

from ie.extractor import extract_all
from sentiment.analyzer import RuleConfig, SentimentAnalyzer

TYPE_KO = {"email": "이메일", "phone": "전화", "date": "날짜", "amount": "금액", "url": "URL"}


def format_amount(n: dict) -> str:
    """정규화 금액을 사람이 읽는 문자열로 변환함."""
    frac = f".{n['fraction']}" if "fraction" in n else ""
    return f"{n['value']}{frac} {n['currency']}"


class InquiryPipeline:
    def __init__(self, tokenizer: str = "okt", config: Optional[RuleConfig] = None) -> None:
        self.analyzer = SentimentAnalyzer(tokenizer, config)

    def run(self, text: str) -> dict:
        """추출 결과와 감성 결과를 한 사전으로 묶어 반환함."""
        ie = extract_all(text)
        s = self.analyzer.analyze(text)
        return {
            "text": text,
            "entities": [e.to_dict() for e in ie.entities],
            "rejected": ie.rejected,
            "dropped_overlap": ie.dropped_overlap,
            "sentiment": {"score": s.score, "label": s.label, "label_name": s.label_name, "trace": s.trace},
        }

    @staticmethod
    def render(out: dict, show_trace: bool = True) -> str:
        """원문 §8 결과 예시 형식에 맞춘 사람이 읽는 출력 문자열을 만듦."""
        lines = ["=== 정보 추출 결과 ===", f"입력: \"{out['text']}\"", "", "추출 결과:"]
        if not out["entities"]:
            lines.append("- (없음)")
        for e in out["entities"]:
            norm = format_amount(e["normalized"]) if e["type"] == "amount" else e["normalized"]
            mark = " (정규화)" if str(norm) != e["text"] else ""
            lines.append(f"- {TYPE_KO[e['type']]}: {e['text']}  →  {norm}{mark}")
        for r in out["rejected"]:
            lines.append(f"- [제외] {TYPE_KO[r['type']]}: {r['text']} ({r['reason']})")
        lines += ["", "=== 감성 분석 과정 ===", f"문장: \"{out['text']}\"", ""]
        if show_trace:
            lines += out["sentiment"]["trace"]
        else:
            lines.append(f"점수 {out['sentiment']['score']:g} → {out['sentiment']['label_name']}")
        return "\n".join(lines)
