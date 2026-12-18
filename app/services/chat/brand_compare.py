"""브랜드·종류 두 가지 비교 — 'A vs B'·'A랑 B 중에 뭐가 나아?'·'A 맛 어때?' (2026-12-18 사용자 요청).

공통 로직:
  1. 두 이름(브랜드든 종류든)과 함께 말한 식품('닭가슴살')을 읽는다.
  2. 이름마다 한 번 검색해 **확인할 수 있는 사실만** 견준다:
       후보 수 · 결제 금액 범위 · 100g당 최저 · 상품명에 보이는 맛 이름 · 형태(스팀·훈제·슬라이스…) · 표기(저당·저염…) · 로켓배송 표시 수
  3. 맛·식감·'촉촉하다' 같은 평가는 하지 않는다 — 우리에게 리뷰·시식 자료가 없다. 대신 처음이면 소량·여러 맛 구성으로
     맛을 보라고 하고, 고르면 망설임 대응(buy_help: 비싸다·맛보기·대량…)으로 이어진다.

받아들이지 않은 의견(사용자가 보낸 비교 문서): '진짜 촉촉하다'·'리뷰 평가가 많다'·'점유율 높음'·'1순위' 같은 평가와
공정(진공 텀블링 등)·할인 조건 — 지금 확인한 자료가 아니다.
"""

from __future__ import annotations

import re

_CUE = re.compile(
    r"\s*(?:둘\s*중(?:에서?)?\s*|중(?:에서?|엔)?\s*)?"
    r"(?:비교(?:해\s*(?:줘|주세요|봐|줄래)|해|하면|좀)?|뭐가\s*(?:더\s*)?(?:나아|나을까|좋아|좋을까|맛있어|맛있을까|낫|싸)\S*|"
    r"어디(?:가|께)\s*(?:더\s*)?(?:나아|좋아|맛있어|낫)\S*|어느\s*(?:쪽|게|거)\S*\s*\S*|차이(?:가|는)?\s*\S*)\s*[?？!.]*$"
)
_JOIN = re.compile(r"^(?P<a>.+?)(?:\s*(?:vs\.?|VS|Vs|대)\s*|(?:이랑|랑|하고|와|과)\s+)(?P<b>.+)$")
_NUM = re.compile(r"\d+\s*번|첫|두\s*번째|세\s*번째|이거|그거|저거")
# 요리법 차이·판매처 비교·서비스 질문은 다른 흐름이 받는다
_SKIP = re.compile(
    r"레시피|만드|만들|끓이|끓여|조리|요리법|쿠팡|네이버|컬리|이마트|홈플러스|롯데마트|트렌드\s*가이드|trendguide|챗GPT|GPT"
)
_TASTE_ONE = re.compile(
    r"^(?P<a>[가-힣A-Za-z0-9]{2,12})\s*(?:은|는)?\s*(?:맛(?:은|이)?\s*(?:어때|어떄|어떤가요|괜찮아|있어|좋아)\S*|맛있어\S*)\s*[?？!.]*$"
)


def _known_food(name: str) -> bool:
    """식품·요리 이름이면 True — 브랜드 비교로 받지 않는다 ('허닭'의 '닭'처럼 일부만 맞는 것은 식품이 아님: 낱말 전체로 본다)."""
    from app.services.chat import guess, hot
    from app.services.recipe_chat import approx, discover

    n = re.sub(r"\s+", "", name)
    rxs = [*hot._FOOD_CAT.values(), approx._MEAT, approx._GREEN, approx._DRIED]
    if n in discover.RAW_FOODS or any(rx.fullmatch(n) for rx in rxs):
        return True
    if n in {f["name"] for f in guess.foods()}:
        return True
    return bool(
        re.search(r"(?:찌개|국|탕|면|밥|죽|전|떡|빵|김치|볶음|구이|조림|무침|수제비|칼국수|만두|과일|채소|고기)$", n)
    )


def read(text: str) -> dict | None:
    """{'a','b','food'} 또는 한 이름 맛 질문 {'a','food':'','one':True}. 아니면 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 50 or _NUM.search(t) or _SKIP.search(t):
        return None
    if m := _TASTE_ONE.match(t):
        return {"a": m["a"], "b": None, "food": "", "one": True}
    cue = _CUE.search(t)
    if not cue:
        return None
    head = t[: cue.start()].strip()
    m = _JOIN.match(head)
    if not m:
        return None
    left, right = m["a"].split(), m["b"].split()
    if not left or not right:
        return None
    a, b = left[-1], right[0]
    if _known_food(a) or _known_food(b):
        return None  # 두 식품('고등어랑 갈치'·'수제비와 칼국수')은 원래 두 품목 비교·요리 흐름이 받는다
    food = " ".join(left[:-1] + right[1:])
    if a == b or len(a) < 2 or len(b) < 2 or len(food) > 12:
        return None
    return {"a": a, "b": b, "food": food, "one": False}


FLAVORS = (
    "오리지널",
    "허니소이",
    "소이",
    "갈릭",
    "마늘",
    "블랙페퍼",
    "후추",
    "훈제",
    "스모크",
    "데리야끼",
    "치폴레",
    "바베큐",
    "BBQ",
    "양념",
    "매콤",
    "매운",
    "불닭",
    "고추",
    "청양",
    "깻잎",
    "탄두리",
    "칠리",
    "카레",
    "레몬",
    "허브",
    "크림",
    "치즈",
    "갈비",
    "간장",
    "마라",
    "로제",
    "고추장",
    "숯불",
    "짜장",
    "와사비",
    "트러플",
    "바질",
    "마요",
)
FORMS = (
    "스팀",
    "수비드",
    "그릴",
    "통살",
    "슬라이스",
    "큐브",
    "볼",
    "소시지",
    "스테이크",
    "실온",
    "냉동",
    "냉장",
    "혼합",
    "모음",
)
MARKS = ("저당", "저염", "무항생제", "국내산", "국산", "HACCP", "동물복지", "무첨가")


def _found(cards: list[dict], words: tuple[str, ...], n: int = 6) -> list[str]:
    out: list[str] = []
    for c in cards:
        title = c.get("title") or ""
        for w in words:
            if w in title and w not in out:
                out.append(w)
    out = [w for w in out if not any(w != o and w in o for o in out)]  # '허니소이'가 있으면 '소이'는 뺀다
    return out[:n]


def _pay(c: dict) -> int | None:
    p = c.get("total") or c.get("price")
    return int(p) if isinstance(p, (int, float)) and p > 0 else None


def summary(name: str, cards: list[dict]) -> dict:
    pays = sorted(p for c in cards if (p := _pay(c)))
    per = sorted(c["per100g"] for c in cards if isinstance(c.get("per100g"), (int, float)))
    return {
        "name": name,
        "n": len(cards),
        "pay": (pays[0], pays[-1]) if pays else None,
        "per100g": int(per[0]) if per else None,
        "flavors": _found(cards, FLAVORS),
        "forms": _found(cards, FORMS, 4),
        "marks": _found(cards, MARKS, 4),
        "rocket": sum(1 for c in cards if c.get("rocket")),
    }


def _won(n: int) -> str:
    return f"{n:,}원"


def _line(s: dict) -> str:
    if not s["n"]:
        return f"**{s['name']}** — 상품을 찾지 못했어요."
    bits = [f"후보 {s['n']}개"]
    if s["pay"]:
        lo, hi = s["pay"]
        bits.append(f"결제 금액 {_won(lo)}" + (f"~{_won(hi)}" if hi != lo else ""))
    if s["per100g"]:
        bits.append(f"100g당 최저 약 {_won(s['per100g'])}")
    bits.append(f"로켓배송 표시 {s['rocket']}개")
    lines = [f"**{s['name']}** — " + " · ".join(bits)]
    lines.append("  - 상품명에 보이는 맛: " + (", ".join(s["flavors"]) if s["flavors"] else "표기 없음"))
    if s["forms"]:
        lines.append("  - 형태: " + ", ".join(s["forms"]))
    if s["marks"]:
        lines.append("  - 표기: " + ", ".join(s["marks"]))
    return "\n".join(lines)


def compare_md(sa: dict, sb: dict) -> str:
    parts = [
        f"**{sa['name']}**, **{sb['name']}** 두 가지를 지금 찾은 상품으로 견줬어요. 상품 정보로 확인할 수 있는 것만 적었어요.",
        _line(sa),
        _line(sb),
    ]
    if sa["per100g"] and sb["per100g"] and sa["per100g"] != sb["per100g"]:
        low = sa if sa["per100g"] < sb["per100g"] else sb
        parts.append(f"100g당 가격만 보면 **{low['name']}** 쪽 후보가 더 낮아요 (찾은 후보 기준).")
    only_a = [f for f in sa["flavors"] if f not in sb["flavors"]]
    only_b = [f for f in sb["flavors"] if f not in sa["flavors"]]
    if only_a or only_b:
        parts.append(
            "맛 이름이 겹치지 않는 것: "
            + " / ".join(
                x
                for x in (
                    f"{sa['name']} {', '.join(only_a)}" if only_a else "",
                    f"{sb['name']} {', '.join(only_b)}" if only_b else "",
                )
                if x
            )
        )
    parts.append(
        "**맛·식감(촉촉한지, 간이 센지)은 저희가 확인할 수 있는 자료가 없어서 비교하지 못해요.** "
        "처음이시면 여러 맛이 들어 있는 작은 구성으로 맛을 보고 고르시는 게 후회가 적어요. "
        "소스가 있는 상품은 당류·나트륨을 상품 상세에서 확인해 주세요."
    )
    return "\n\n".join(parts)


def taste_md(s: dict) -> str:
    head = (
        f"**{s['name']}**의 맛이 어떤지는 저희가 확인할 수 있는 자료(시식·리뷰)가 없어서 말씀드리지 못해요. "
        "대신 지금 찾은 상품으로 확인되는 것을 적었어요."
    )
    return head + "\n\n" + _line(s) + ("\n\n처음이시면 여러 맛이 든 작은 구성으로 먼저 맛을 보세요." if s["n"] else "")


def query(name: str, food: str) -> str:
    return f"{name} {food}".strip() if food and food not in name else name
