"""
4-2 정보 추출 결과 정규화 모듈
설계 목적: 정규식이 잡은 원문 문자열을 표준 형식으로 변환하고, 형식은 맞지만 의미가 틀린 값을 걸러냄 (R-4-09).
  - 날짜  → ISO 8601 "YYYY-MM-DD" (존재하지 않는 날짜는 None 반환 → 추출 결과에서 제외)
  - 금액  → {"value": 정수, "currency": "KRW"|"USD", ("fraction": "50")} (D-07: 환율 환산 안 함)
  - 전화  → "0XX-XXXX-XXXX" 하이픈 통일 형식 (국제 표기 +82는 0을 복원)
  - 이메일 → 소문자 통일 (실무상 대소문자 구분 없이 처리되는 관행에 따름)
  - URL   → 끝 문장부호 제거 + 스킴·호스트 소문자화 (경로·쿼리는 대소문자 보존)
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Optional

# ── 날짜 ───────────────────────────────────────────────────────────────
YEAR_MIN, YEAR_MAX = 1900, 2100   # 고객 문의 맥락에서 유효한 연도 범위 — 4자리 일련번호 오탐 차단용


def normalize_date(y: str, m: str, d: str) -> Optional[str]:
    """연·월·일 문자열을 ISO 8601로 변환함. 달력에 없는 날짜·범위 밖 연도는 None 반환함."""
    yi, mi, di = int(y), int(m), int(d)
    if not (YEAR_MIN <= yi <= YEAR_MAX):
        return None
    try:
        return _dt.date(yi, mi, di).isoformat()   # 2024-02-30 → ValueError → None
    except ValueError:
        return None


# ── 금액 ───────────────────────────────────────────────────────────────
_SMALL = {"천": 1_000, "백": 100}                              # 만 단위 아래에서 곱해지는 단위
_BIG = {"만": 10_000, "억": 100_000_000, "조": 1_000_000_000_000}  # 앞의 묶음 전체에 곱해지는 단위
_CHUNK = re.compile(r"(\d[\d,]*)([조억만천백]*)")                # 숫자 덩어리 + 뒤따르는 단위열


def parse_korean_amount(text: str) -> int:
    """'1억 2천만', '1천2백만', '3만5천', '50,000' 형태의 원화 금액을 정수로 계산함.

    한국어 수 읽기는 4자리(만) 단위로 묶임. 천·백은 묶음 안에서 곱하고,
    만·억·조를 만나면 지금까지의 묶음을 그 단위로 곱해 총액에 더함.
      1억 2천만 → 1×억 + (2×천)×만         = 120,000,000
      1천2백만  → (1×천 + 2×백)×만         =  12,000,000
    """
    total, section = 0, 0
    for num, units in _CHUNK.findall(text.replace(" ", "")):
        cur = int(num.replace(",", ""))
        for u in units:
            if u in _SMALL:
                cur *= _SMALL[u]
            else:                       # 만·억·조: 묶음 마감
                section += cur
                total += section * _BIG[u]
                section, cur = 0, 0
        section += cur
    return total + section


def normalize_amount(groups: dict) -> Optional[dict]:
    """AMOUNT 패턴의 그룹 사전을 통화별 정수 구조로 변환함."""
    if groups.get("krw"):
        return {"value": parse_korean_amount(groups["krw"]), "currency": "KRW"}
    if groups.get("won_sign"):
        return {"value": int(groups["won_sign"].replace(",", "")), "currency": "KRW"}
    if groups.get("usd"):
        out = {"value": int(groups["usd"].replace(",", "")), "currency": "USD"}
        if groups.get("cents"):
            out["fraction"] = groups["cents"].ljust(2, "0")   # $12.5 → "50"
        return out
    if groups.get("usd_kr"):
        return {"value": int(groups["usd_kr"].replace(",", "")), "currency": "USD"}
    return None


# ── 전화번호 ───────────────────────────────────────────────────────────
def normalize_phone(groups: dict) -> Optional[str]:
    """PHONE 패턴의 그룹 사전을 하이픈 통일 형식으로 변환함."""
    if groups.get("rep"):
        return f"{groups['rep']}-{groups['rlast']}"
    if groups.get("p_area"):
        return f"{groups['p_area']}-{groups['p_mid']}-{groups['p_last']}"
    area = groups.get("area") or ("0" + groups["i_area"])   # +82-10 → 010
    return f"{area}-{groups['mid']}-{groups['last']}"


# ── 이메일 ─────────────────────────────────────────────────────────────
def normalize_email(text: str) -> str:
    """이메일을 소문자로 통일함."""
    return text.lower()


# ── URL ────────────────────────────────────────────────────────────────
_TRAIL = ".,;:!?'\"…"


def trim_url(url: str) -> str:
    """URL 끝에 붙은 문장부호를 제거함. 괄호·대괄호는 짝이 맞지 않을 때만 제거함."""
    while url:
        c = url[-1]
        if c in _TRAIL or c == ">":
            url = url[:-1]
        elif c == ")" and url.count("(") < url.count(")"):
            url = url[:-1]
        elif c == "]" and url.count("[") < url.count("]"):
            url = url[:-1]
        else:
            break
    return url


def normalize_url(url: str) -> str:
    """스킴과 호스트만 소문자화함 (경로·쿼리는 대소문자 구분 대상이라 보존)."""
    m = re.match(r"(?i)(https?://)?([^/?#]+)(.*)", url)
    scheme, host, rest = m.group(1) or "", m.group(2), m.group(3)
    return scheme.lower() + host.lower() + rest
