"""품목별 '고를 때 볼 기준'과 상품명에서 읽는 선택지 (2026-12-01 — claude/trend_post_types_design_2026-12-01.md 3단계).

외부 검토: '② 이번에 볼 기준'이 어떤 식품에도 맞는 말(양·배송·구성)뿐이었다. 꿀은 밀원·용기, 회는 손질 상태·부위처럼
품목마다 볼 것이 다르다.
* 기준 문장은 data/buying_criteria.csv (사람이 고치는 표) — '판매 페이지·상품명에서 확인할 것'만, 판단·효능·평가 없음.
* 선택지(FACTS)는 **이번 상품들의 상품명에 적힌 표기만** 모은다 — '이번 상품에는 아카시아·밤 꿀, 병·튜브·스틱이 있어요'.
* 표에 없는 품목은 None → 지금 기준(frame.criteria, 행사 유형별) 그대로.
"""
from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TABLE = ROOT / "data" / "buying_criteria.csv"

# 품목 → [(축 이름, 고를 수 있는 축인지, [(보일 값, 정규식)])] — 상품명에서 이 표기가 보이면 그 값.
# '고를 수 있는 축'(밀원·용기·맛·종류·크기)만 선택 도움형 글·제목에 쓴다. 손질·원산지 같은 표기는 사실 줄에만.
# 값 이름은 상품명 표기 그대로에 가깝게 — '국산'을 '국산 콩'으로 늘려 쓰지 않는다.
FACTS: dict[str, list[tuple[str, bool, list[tuple[str, str]]]]] = {
    "honey": [("밀원", True, [("아카시아", r"아카시아"), ("밤", r"밤\s*꿀|(?<![가-힣])밤(?![가-힣])"), ("잡화", r"잡화"),
                             ("야생화", r"야생화"), ("유채", r"유채")]),
              ("용기", True, [("병", r"(?<![가-힣])병(?![가-힣])|유리병"), ("튜브", r"튜브"), ("스틱", r"스틱")])],
    "frozen_bread": [("맛", True, [("플레인", r"플레인|plain"), ("갈릭", r"갈릭|마늘"), ("버터", r"버터"), ("치즈", r"치즈"),
                                  ("어니언", r"어니언|양파")])],
    "seafood_raw": [("손질 표기", False, [("껍질 손질", r"껍질\s*손질|껍질\s*제거"), ("손질 완료", r"손질\s*완료"),
                                         ("횟감", r"횟감")])],
    "seafood_fillet": [("종류", True, [("고등어", r"고등어"), ("갈치", r"갈치"), ("삼치", r"삼치"), ("임연수", r"임연수"),
                                      ("연어", r"연어")]),
                       ("원산지 표기", False, [("국산", r"국산|국내산"), ("노르웨이", r"노르웨이"), ("칠레", r"칠레")])],
    "jang": [("원산지 표기", False, [("국산", r"국산|국내산")]), ("방식 표기", False, [("재래", r"재래")])],
    "fruit": [("크기", True, [("대과", r"대과|특대|로얄"), ("중과", r"중과"), ("소과", r"소과|꼬마")])],
}


@lru_cache(maxsize=1)
def _rows(path: str = str(TABLE)) -> tuple[dict, ...]:
    p = Path(path)
    if not p.exists():
        return ()
    lines = [x for x in p.read_text(encoding="utf-8-sig").splitlines() if x.strip() and not x.lstrip().startswith("#")]
    out = []
    for r in csv.DictReader(lines):
        try:
            out.append({"kind": r["kind"].strip(), "label": r["label"].strip(), "re": re.compile(r["pattern"], re.I),
                        "criteria": [c.strip() for c in (r.get("criteria") or "").split("|") if c.strip()]})
        except (KeyError, re.error):
            continue
    return tuple(out)


def kind_of(topic: str, titles: list[str] = ()) -> dict | None:
    """품목 — 주제에 걸리면 그것, 아니면 상품명 절반 이상이 같은 품목일 때. {'kind','label','criteria'} 또는 None."""
    rows = _rows()
    for r in rows:
        if r["re"].search(topic or ""):
            return r
    titles = [t for t in titles if t]
    if not titles:
        return None
    for r in rows:
        if sum(1 for t in titles if r["re"].search(t)) * 2 >= len(titles):
            return r
    return None


def facts(kind: str, titles: list[str]) -> list[tuple[str, list[str]]]:
    """[(축, [값…])] — 상품명에 실제로 적힌 값만, 표 순서대로."""
    out = []
    for axis, _choice, values in FACTS.get(kind, []):
        got = [name for name, pat in values if any(re.search(pat, t or "", re.I) for t in titles)]
        if got:
            out.append((axis, got))
    return out


def _choice_axes(kind: str, titles: list[str]) -> list[tuple[str, list[str]]]:
    choice = {a for a, c, _ in FACTS.get(kind, []) if c}
    return [(a, v) for a, v in facts(kind, titles) if a in choice and len(v) >= 2]


def facts_line(kind: str, titles: list[str]) -> str | None:
    got = facts(kind, titles)
    if not got:
        return None
    return "이번 상품의 상품명에 적힌 것 — " + " / ".join(f"{a}: {'·'.join(v)}" for a, v in got) + " (상품명 표기)."


def has_choices(kind: str, titles: list[str]) -> bool:
    """선택 도움형 글의 조건 — '고를 수 있는 축'(밀원·용기·맛·종류·크기) 하나에 값이 둘 이상."""
    return bool(_choice_axes(kind, titles))


def choice_phrase(kind: str, titles: list[str]) -> tuple[str, str] | None:
    """제목에 쓸 말 — (값 묶음, 축 이름 묶음). 예) ('아카시아·밤', '밀원·용기'). 고를 축이 없으면 None."""
    got = _choice_axes(kind, titles)
    if not got:
        return None
    return "·".join(got[0][1][:3]), "·".join(a for a, _ in got[:2])


def same_choices(kind: str, a: str, b: str) -> bool:
    """두 상품이 '고를 수 있는 축'(밀원·종류·맛…)에서 같은가 — 다르면 같은 기준의 '두 상품 비교'가 아니다
    (예: 순살 고등어 vs 순살 갈치는 비교가 아니라 고를 선택지)."""
    choice = {a_ for a_, c, _ in FACTS.get(kind, []) if c}
    fa = {x: tuple(v) for x, v in facts(kind, [a]) if x in choice}
    fb = {x: tuple(v) for x, v in facts(kind, [b]) if x in choice}
    return fa == fb
