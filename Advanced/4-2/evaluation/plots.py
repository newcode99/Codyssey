"""
4-2 평가 결과 그래프 생성
설계 목적: README §5 "평가 결과 (지표 / 표 / 그래프)"에 들어갈 그림을 결과 수치에서 직접 생성함 (수치 손입력 금지).
주석 규격: 명사형 및 개조식(~함, ~임, ~를 위한) 준수함.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")                      # 화면 없는 환경에서 파일로만 저장
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

_FONT = Path("/System/Library/Fonts/AppleSDGothicNeo.ttc")   # macOS 기본 한글 글꼴
if _FONT.exists():
    font_manager.fontManager.addfont(str(_FONT))
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=str(_FONT)).get_name()
plt.rcParams["axes.unicode_minus"] = False  # 한글 글꼴에서 음수 기호 깨짐 방지

C_MAIN, C_SUB, C_GRAY = "#2b6cb0", "#dd6b20", "#a0aec0"


def _bar_labels(ax, bars, fmt="{:.3f}"):
    for b in bars:
        ax.annotate(fmt.format(b.get_height()), (b.get_x() + b.get_width() / 2, b.get_height()),
                    ha="center", va="bottom", fontsize=8)


def make_all(ie, abl, variants, int_scores, tf_rep, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    ko = {"email": "이메일", "phone": "전화", "date": "날짜", "amount": "금액", "url": "URL"}

    # 1) 정보 추출 패턴별 정밀도·재현율
    fig, ax = plt.subplots(figsize=(7, 3.6))
    types = list(ie["per_type"])
    x = range(len(types))
    b1 = ax.bar([i - 0.2 for i in x], [ie["per_type"][t]["precision"] for t in types], 0.4, label="정밀도", color=C_MAIN)
    b2 = ax.bar([i + 0.2 for i in x], [ie["per_type"][t]["recall"] for t in types], 0.4, label="재현율", color=C_SUB)
    _bar_labels(ax, b1); _bar_labels(ax, b2)
    ax.set_xticks(list(x)); ax.set_xticklabels([ko[t] for t in types]); ax.set_ylim(0, 1.12)
    ax.set_title("정보 추출 패턴별 정밀도·재현율 (E-03, 테스트 70문장)"); ax.legend(loc="lower right")
    fig.tight_layout(); fig.savefig(out / "ie_precision_recall.png", dpi=150); plt.close(fig)

    # 2) 감성 ablation — 정확도(strict) / macro F1(strict) / coverage
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    names = list(abl)
    labels = [abl[n]["description"].replace(" (전체)", "\n(전체)") for n in names]
    x = range(len(names))
    for off, key, lab, col in [(-0.27, "accuracy_strict", "정확도", C_MAIN), (0, "macro_f1_strict", "macro F1", C_SUB),
                               (0.27, "coverage", "판정 비율", C_GRAY)]:
        _bar_labels(ax, ax.bar([i + off for i in x], [abl[n][key] for n in names], 0.27, label=lab, color=col))
    ax.set_xticks(list(x)); ax.set_xticklabels(labels, fontsize=8); ax.set_ylim(0, 1.0)
    ax.set_title("감성 분석 규칙 단계별 성능 (E-04, NSMC test 1,000건, 판정 불가=오답)"); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "sentiment_ablation.png", dpi=150); plt.close(fig)

    # 3) 강조어 적용 전후 점수 (판정 부호 대부분 유지, 크기만 변화)
    fig, ax = plt.subplots(figsize=(5, 4.2))
    if int_scores:
        bx, ay = zip(*int_scores)
        ax.scatter(bx, ay, s=12, alpha=0.5, color=C_MAIN)
        lim = max(map(abs, bx + ay)) + 0.5
        ax.plot([-lim, lim], [-lim, lim], ls="--", color=C_GRAY, lw=1)
        ax.axhline(0, color="black", lw=0.6); ax.axvline(0, color="black", lw=0.6)
        ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim)
    ax.set_xlabel("강조어 규칙 전 점수 (A1)"); ax.set_ylabel("강조어 규칙 후 점수 (A3)")
    ax.set_title(f"강조어가 적용된 {len(int_scores)}문장의 점수 변화 (E-05)")
    fig.tight_layout(); fig.savefig(out / "intensifier_scores.png", dpi=150); plt.close(fig)

    # 4) 변형 설정 + TF-IDF 비교
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    rows = [("규칙 전체\n(Okt+KNU+도메인)", abl["A4_full"]), *[(v["description"].replace("전체 규칙, ", "").replace(", ", "\n"), v)
                                                         for v in variants.values()],
            ("TF-IDF+LR\n(학습 1,000건)", tf_rep)]
    x = range(len(rows))
    _bar_labels(ax, ax.bar([i - 0.2 for i in x], [r["accuracy_strict"] for _, r in rows], 0.4, label="정확도(strict)",
                           color=C_MAIN))
    _bar_labels(ax, ax.bar([i + 0.2 for i in x], [r["coverage"] for _, r in rows], 0.4, label="판정 비율", color=C_GRAY))
    ax.set_xticks(list(x)); ax.set_xticklabels([n for n, _ in rows], fontsize=7); ax.set_ylim(0, 1.1)
    ax.set_title("설정별 비교 및 통계 기준선 (E-04 변형, E-06)"); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "variants_vs_tfidf.png", dpi=150); plt.close(fig)
