"""포장지 표기 정보로 '이 과자에 우유가 들었나' 보기 (2026-12-30 · 한국식품안전관리인증원, 공공데이터포털 15033307).

자료: var/nutrition/haccp_label.csv (scripts/fetch_haccp_label.py, 약 1만 4천 제품).
맥에서 재어 보니 우리 상품명과 품목보고번호로는 하나도 이어지지 않았고, 이름만 견주면 다른 회사의 '하루견과'가 걸렸다. 그래서
1. **이름만으로 어느 제품인지 아는 과자**(BRANDS)는 그 회사 제품끼리만 본다. 과자 세트 이름에 적힌 것도 찾는다.
2. 그 밖에는 상품명에 제조사가 있고, 남는 말 없이 제품 이름이 같을 때만 쓴다.
- '알수없음'·'없음'은 안 들었다는 뜻이 아니다('없음' 41줄 중 2줄은 원재료에 새우가 있었다). **있다고 적힌 것**만 쓴다.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

from app.services.commerce import ingredients

PATH = Path(__file__).resolve().parents[3] / "var/nutrition/haccp_label.csv"
FROM = "식품안전관리인증원 포장 표시"
# 회사(제조원·판매원에 있는 말) → 그 회사만 쓰는 과자 이름
BRANDS = {
    "해태": "홈런볼 오예스 에이스 맛동산 허니버터칩 후렌치파이 오사쯔 버터링 자유시간 사브레 구운감자",
    "크라운": "쿠크다스 초코하임 화이트하임 빅파이 죠리퐁 카라멜콘땅콩 버터와플 참크래커 크라운산도 뽀또 콘칩",
    "롯데": "빼빼로 칸초 꼬깔콘 몽쉘 카스타드 마가렛트 빈츠 엄마손파이 제크 빠다코코낫 야채크래커 롯데샌드 크런키 하비스트",
    "오리온": "초코파이 포카칩 고래밥 초코송이 촉촉한초코칩 예감 후레쉬베리 다이제 오뜨 참붕어빵 스윙칩 오감자 꼬북칩 고소미 오징어땅콩 썬칩 눈을감자",
    "농심": "새우깡 양파링 꿀꽈배기 바나나킥 포테토칩 오징어집 조청유과 감자깡 고구마깡",
    "동서": "오레오 리츠",
}
_NEED_MAKER = {
    "초코파이",
    "구운감자",
    "포테토칩",
    "콘칩",
    "야채크래커",
    "카스타드",
    "참붕어빵",
    "자유시간",
}  # 다른 회사도 쓰는 이름
_WORD_ONLY = {
    "예감",
    "제크",
    "에이스",
    "리츠",
    "오뜨",
    "빈츠",
    "사브레",
    "고소미",
    "다이제",
}  # 다른 말에 끼는 짧은 이름
_SAY = {"칸초": "칸쵸", "초코하임": "쵸코하임"}  # 견줄 때는 쵸를 초로 맞춘다
AGREE = 2 / 3  # 같은 이름의 맛·포장이 여럿이면 이만큼은 같은 말을 해야 쓴다
_NOT_IN = re.compile(r"시설|혼입|미\s*함유|무\s*첨가|알\s*수\s*없|없음|해당")


def flat(s: str | None) -> str:
    return (
        re.sub(r"[^0-9a-z가-힣]", "", (s or "").lower())
        .replace("쵸", "초")
        .replace("마가렛뜨", "마가렛트")
        .replace("카레멜", "카라멜")
    )


@lru_cache(maxsize=2)
def _load(_mtime: float, path: str) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return [dict(r, flat=flat(r["name"]), who=flat(r["maker"] + r["seller"])) for r in csv.DictReader(f)]


def table() -> list[dict]:
    try:
        return _load(PATH.stat().st_mtime, str(PATH))
    except OSError:
        return []


@lru_cache(maxsize=512)
def _of_brand(_mtime: float, maker: str, name: str) -> tuple[dict, ...]:
    return tuple(r for r in table() if name in r["flat"] and maker in r["who"])


def brands(title: str | None) -> list[tuple[str, str]]:
    """상품명에 적힌 [(회사, 과자 이름)]."""
    whole, out = flat(title), []
    for maker, names in BRANDS.items():
        for name in names.split():
            if name not in whole or name in _NEED_MAKER and maker not in whole:
                continue
            if name in _WORD_ONLY and not re.search(rf"(?<![가-힣]){name}(?![가-힣])|{maker}\s*{name}", title or ""):
                continue
            out.append((maker, name))
    return out


def told(row: dict, allergen: str, also: str | None = None) -> str | None:
    """이 제품 표시에 그 성분이 있다고 적혀 있으면 적힌 말. also 는 알레르기 칸에서 같은 뜻으로 볼 표기."""
    if hit := ingredients.written(allergen, row["raw"]):
        return hit
    listed = row["allergy"]
    return "알레르기 표시" if not _NOT_IN.search(listed) and re.search(also or re.escape(allergen), listed) else None


def _exact(title: str) -> list[dict]:
    """상품명에 회사 이름이 있고, 중량·개수를 떼면 제품 이름만 남는 줄 ('해표 압착 올리브유 500ml' ↔ 해표 압착올리브유[사조해표])."""
    from app.services.commerce import ingredient_search, page_check

    whole, out = flat(ingredient_search.clean(title)), []
    if len(whole) < 4:
        return out
    for r in table():
        if len(r["flat"]) < 3 or r["flat"] not in whole:
            continue
        brand = whole.replace(r["flat"], " ", 1)
        brand = re.sub(r"\s+", "", page_check._EXTRA.sub(" ", brand))
        if len(brand) >= 2 and brand in r["who"] or not brand and r["flat"][:2] in r["who"]:
            out.append(r)
    return out


def _taste(name: str, rows: tuple[dict, ...], title: str) -> tuple[dict, ...]:
    """상품명에 맛이 적혀 있으면 그 맛의 제품끼리만 ('홈런볼 초코' → 홈런볼초코)."""
    whole = flat(title).replace(name, " ")
    kinds = [(r, re.sub(r"\d+[a-z]*|맛$", "", r["flat"].replace(name, ""))) for r in rows]
    best = max((len(k) for _r, k in kinds if len(k) >= 2 and k in whole), default=0)
    return tuple(r for r, k in kinds if best and len(k) == best and k in whole) or rows


def _look(title: str | None, allergen: str, also: str | None) -> list[tuple[str, tuple[dict, ...], list[str]]]:
    """[(과자 이름, 견준 제품, 그 성분이 적힌 말)]"""
    if not title or not table():
        return []
    mtime = PATH.stat().st_mtime
    groups = [(_SAY.get(n, n), _taste(n, _of_brand(mtime, maker, n), title)) for maker, n in brands(title)]
    if not groups and (same := tuple(_exact(title))):
        groups = [(same[0]["name"], same)]
    return [(name, rows, [s for r in rows if (s := told(r, allergen, also))]) for name, rows in groups]


def find(title: str | None, allergen: str, also: str | None = None) -> dict | None:
    """{'product', 'as', 'from'} — 표시에 그 성분이 **있다고 적혀 있을 때만**."""
    for name, rows, said in _look(title, allergen, also):
        if said and len(said) >= len(rows) * AGREE:
            return {"product": name, "as": max(dict.fromkeys(said), key=said.count), "from": FROM}
    return None


def some(title: str | None, allergen: str, also: str | None = None) -> str | None:
    """맛에 따라 들기도 하고 아니기도 한 과자 이름."""
    return next((n for n, rows, said in _look(title, allergen, also) if said and len(said) < len(rows) * AGREE), None)
