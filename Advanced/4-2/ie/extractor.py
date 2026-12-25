"""
4-2 정보 추출기 — 5패턴 추출, 정규화, 구간 충돌 해소
설계 목적: 패턴별 추출 함수(R-4-02)와 통합 추출 함수를 제공함.
  - 패턴별 함수: extract_email / extract_phone / extract_date / extract_amount / extract_url
  - 통합 함수: extract_all — 5패턴을 모두 돌린 뒤 겹치는 구간을 하나만 남김
    (원문에 없는 요구지만, 없으면 URL 속 이메일·날짜가 중복 추출되어 정밀도가 무너짐 — README §4.1)
  - 정규화 실패(존재하지 않는 날짜 등)는 추출 결과에서 제외하고 rejected 목록에 사유와 함께 남김
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from . import normalizers as nz
from .patterns import AMOUNT, DATE, EMAIL, PHONE, PRIORITY, URL


@dataclass
class Entity:
    """추출 결과 1건 — 유형, 원문 문자열, 위치(span), 정규화 값."""
    type: str
    text: str
    start: int
    end: int
    normalized: Any

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ExtractionResult:
    """통합 추출 결과 — 채택된 엔티티, 정규화 실패로 버린 후보, 충돌로 버린 후보."""
    entities: list[Entity] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    dropped_overlap: list[dict] = field(default_factory=list)


# ── 패턴별 추출 함수 ────────────────────────────────────────────────────
def extract_email(text: str, rejected: Optional[list] = None) -> list[Entity]:
    """이메일 추출 + 소문자 정규화."""
    return [Entity("email", m.group(0), m.start(), m.end(), nz.normalize_email(m.group(0)))
            for m in EMAIL.finditer(text)]


def extract_phone(text: str, rejected: Optional[list] = None) -> list[Entity]:
    """전화번호 추출 + 하이픈 통일 정규화."""
    return [Entity("phone", m.group(0), m.start(), m.end(), nz.normalize_phone(m.groupdict()))
            for m in PHONE.finditer(text)]


def extract_date(text: str, rejected: Optional[list] = None) -> list[Entity]:
    """날짜 추출 + ISO 8601 정규화. 달력에 없는 날짜는 rejected로 보냄."""
    out = []
    for m in DATE.finditer(text):
        g = m.groupdict()
        y, mo, d = (g["ky"], g["km"], g["kd"]) if g["ky"] else (g["ny"], g["nm"], g["nd"])
        iso = nz.normalize_date(y, mo, d)
        if iso is None:
            if rejected is not None:
                rejected.append({"type": "date", "text": m.group(0), "reason": "달력에 없는 날짜 또는 연도 범위 밖"})
            continue
        out.append(Entity("date", m.group(0), m.start(), m.end(), iso))
    return out


def extract_amount(text: str, rejected: Optional[list] = None) -> list[Entity]:
    """금액 추출 + {value, currency} 정규화."""
    out = []
    for m in AMOUNT.finditer(text):
        norm = nz.normalize_amount(m.groupdict())
        if norm is None or norm["value"] == 0:
            if rejected is not None:
                rejected.append({"type": "amount", "text": m.group(0), "reason": "금액 계산 불가 또는 0원"})
            continue
        out.append(Entity("amount", m.group(0).strip(), m.start(), m.end(), norm))
    return out


def extract_url(text: str, rejected: Optional[list] = None) -> list[Entity]:
    """URL 추출 + 끝 문장부호 제거 + 스킴·호스트 소문자화."""
    out = []
    for m in URL.finditer(text):
        raw = nz.trim_url(m.group("url"))
        if len(raw) <= len("www.") or raw.rstrip("/").endswith("://"):
            continue
        start = m.start("url")
        out.append(Entity("url", raw, start, start + len(raw), nz.normalize_url(raw)))
    return out


EXTRACTORS = {"email": extract_email, "phone": extract_phone, "date": extract_date,
              "amount": extract_amount, "url": extract_url}


# ── 구간 충돌 해소 ─────────────────────────────────────────────────────
def resolve_overlaps(cands: list[Entity]) -> tuple[list[Entity], list[Entity]]:
    """겹치는 후보 중 하나만 남김.

    규칙: ① 더 긴 구간 우선 (URL이 그 안의 이메일·날짜를 포함하는 경우)
          ② 길이가 같으면 PRIORITY 순 (url > email > phone > date > amount)
          ③ 그래도 같으면 앞선 위치 우선
    """
    order = sorted(cands, key=lambda e: (-(e.end - e.start), PRIORITY[e.type], e.start))
    kept, dropped = [], []
    for e in order:
        if any(e.start < k.end and k.start < e.end for k in kept):
            dropped.append(e)
        else:
            kept.append(e)
    return sorted(kept, key=lambda e: e.start), dropped


def extract_all(text: str, types: Optional[list[str]] = None) -> ExtractionResult:
    """지정 유형(기본: 5패턴 전부)을 추출하고 충돌을 해소한 통합 결과를 반환함."""
    res = ExtractionResult()
    cands: list[Entity] = []
    for t in types or list(EXTRACTORS):
        cands.extend(EXTRACTORS[t](text, res.rejected))
    res.entities, dropped = resolve_overlaps(cands)
    res.dropped_overlap = [d.to_dict() for d in dropped]
    return res
