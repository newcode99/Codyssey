"""
4-2 정보 추출 단위 테스트 — 패턴·정규화·충돌 해소·방해 문장
설계 목적: 평가 테스트셋(data/ie_testset.jsonl)과 별도로, 규칙 하나하나의 의도를 고정하는 회귀 방지 테스트.
  규칙을 고칠 때 다른 규칙이 깨지는지(유지보수 어려움) 즉시 드러나게 하기 위함.
"""
import pytest

from ie.extractor import extract_all, extract_amount, extract_date, extract_email, extract_phone, extract_url
from ie.normalizers import parse_korean_amount


def norms(entities):
    return [e.normalized for e in entities]


# ── 이메일 ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,expected", [
    ("user@domain.com", ["user@domain.com"]),
    ("이메일은 Test.User@Sub.Domain.co.kr입니다", ["test.user@sub.domain.co.kr"]),   # 조사 결합 + 소문자화
    ("cs+refund@shop.kr 로", ["cs+refund@shop.kr"]),
    ("멘션 @user 와 잘린 user@ 는 제외", []),
])
def test_email(text, expected):
    assert norms(extract_email(text)) == expected


def test_email_regression_no_word_boundary():
    """\\b를 쓰면 조사 앞에서 매칭이 실패하던 문제(E-00b)의 회귀 방지."""
    assert norms(extract_email("문의는 user@mail.com입니다")) == ["user@mail.com"]


# ── 전화번호 ───────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,expected", [
    ("010-1234-5678", ["010-1234-5678"]),
    ("02-123-4567", ["02-123-4567"]),
    ("031-1234-5678", ["031-1234-5678"]),
    ("01012345678", ["010-1234-5678"]),
    ("051.123.4567", ["051-123-4567"]),
    ("+82-10-1234-5678", ["010-1234-5678"]),
    ("(02)123-4567", ["02-123-4567"]),
    ("1588-1234", ["1588-1234"]),
])
def test_phone_variants(text, expected):
    assert norms(extract_phone(text)) == expected


@pytest.mark.parametrize("text", ["110-123-456789", "123-45-67890", "2024-1234-5678", "010-1234 5678"])
def test_phone_hard_negatives(text):
    """계좌·사업자·주문번호, 구분자 혼용은 전화번호가 아님 (구분자 혼용은 설계상 제외)."""
    assert extract_phone(text) == []


# ── 날짜 ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,expected", [
    ("2024년 1월 15일", ["2024-01-15"]),
    ("2024/01/15", ["2024-01-15"]),
    ("2024-01-15", ["2024-01-15"]),
    ("2024.1.5", ["2024-01-05"]),
])
def test_date_variants(text, expected):
    assert norms(extract_date(text)) == expected


def test_date_invalid_rejected():
    rejected = []
    assert extract_date("2024-02-30", rejected) == []
    assert rejected and rejected[0]["text"] == "2024-02-30"


@pytest.mark.parametrize("text", ["v2.1.15", "2024-03/15", "24.03.15", "3월 15일"])
def test_date_out_of_scope(text):
    assert extract_date(text) == []


# ── 금액 ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,value", [
    ("1억 2천만", 120_000_000), ("1천2백만", 12_000_000), ("3만5천", 35_000), ("50,000", 50_000), ("12억", 1_200_000_000),
])
def test_parse_korean_amount(text, value):
    assert parse_korean_amount(text) == value


@pytest.mark.parametrize("text,expected", [
    ("10,000원", [{"value": 10000, "currency": "KRW"}]),
    ("3억 5천만원", [{"value": 350000000, "currency": "KRW"}]),
    ("₩45,000", [{"value": 45000, "currency": "KRW"}]),
    ("$100", [{"value": 100, "currency": "USD"}]),
    ("$12.5", [{"value": 12, "currency": "USD", "fraction": "50"}]),
    ("120달러", [{"value": 120, "currency": "USD"}]),
])
def test_amount_variants(text, expected):
    assert norms(extract_amount(text)) == expected


@pytest.mark.parametrize("text", ["1,000명", "3원칙", "2배", "3억 년", "삼만 원"])
def test_amount_hard_negatives(text):
    assert extract_amount(text) == []


# ── URL ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,expected", [
    ("https://www.example.com/path?query=value", ["https://www.example.com/path?query=value"]),
    ("<https://x.com/a>", ["https://x.com/a"]),
    ("https://x.com/apply. 여기", ["https://x.com/apply"]),
    ("(https://bit.ly/AbC)", ["https://bit.ly/AbC"]),
    ("www.Shop.KR/Event", ["www.shop.kr/Event"]),
    ("report.pdf 와 shop.kr", []),
])
def test_url(text, expected):
    assert norms(extract_url(text)) == expected


# ── 통합: 충돌 해소 ───────────────────────────────────────────────────
def test_overlap_url_contains_email_and_date():
    res = extract_all("https://x.com/2024-03-15/?c=help@x.com 확인")
    assert [e.type for e in res.entities] == ["url"]
    assert {d["type"] for d in res.dropped_overlap} == {"date", "email"}


def test_spec_example_section8():
    """원문 §8 정보 추출 결과 예시와 같은 결과."""
    res = extract_all("문의: support@company.co.kr, 전화 02-1234-5678 일시: 2024년 3월 15일, 참가비: 50,000원")
    got = {e.type: e.normalized for e in res.entities}
    assert got == {"email": "support@company.co.kr", "phone": "02-1234-5678", "date": "2024-03-15",
                   "amount": {"value": 50000, "currency": "KRW"}}
