"""케이크·만들기 키트 대화 — 사는 케이크인지 만드는 키트인지부터 알아듣고, 뒤따르는 말을 잇는다 (2026-12-24 사용자 PDF).

왜: '케익 만들기 키트'에 레시피가, '그냥 케익으로 검색해줘'에 0건이 나왔다. 이어서 '오븐 없어', '사진에 있는 딸기도 오는 거야?'라고
하면 무엇을 찾는지 다시 물었다. 종류 판정은 commerce/bake_kind.py, 여기서는 말만 읽는다.

지키는 것
- 바뀐 조건만 고친다. '그냥 케이크로'는 행사만, '이번엔 만드는 키트야'는 종류만 바꾸고 예산은 그대로 둔다.
- 사진만 보고 과일이나 장식이 들어 있다고 하지 않는다. 상품명에 적힌 것만 말하고 나머지는 확인할 것으로 둔다.
- 배송비를 모르는 상품을 '배송비 포함 예산 안'이라고 하지 않는다.
"""

from __future__ import annotations

import re

from app.services.commerce import bake_kind

STAGE = "bake_"
_MAX = 90
# 상품을 찾아 달라는 말이 아닌 물음
_ASIDE = re.compile(
    r"차이|보관|유통\s*기한|소비\s*기한|버리|재활용|어떻게|왜|언제|칼로리|후기|리뷰|남았|먹어도|\d\s*번|이거|그거"
    r"|알레르기|알러지|주면|줘도|먹이|먹여|(?:안\s*)?될까|되나요?|괜찮(?:지|죠|을까|나요?|은가)"
)
_JUST = re.compile(
    r"그냥|걍|일반|완제품|사는\s*(?:거|것|걸|케이크)|파는\s*(?:거|것|케이크)|말고|제과점|빵집|베이커리|상품으로"
)
_TO_PRODUCT = re.compile(
    r"^(?:그냥\s*)?(?:완?제품|상품)(?:으로|을|를)?\s*(?:좀\s*)?(?:찾아|보여|추천|검색|볼래|볼게|부탁)"
)
_SELLER = re.compile(r"입점\s*(?:한|된|해\s*있는|돼\s*있는)|판매자|파는\s*(?:곳|가게|데)|판매하는\s*(?:곳|가게|데)")
_ANY = re.compile(r"없|있|찾|알려|추천|보여|어디")
_JOIN = re.compile(r"(?:하고|하려|할래|싶|신청|방법|절차|수수료|서류)")
_FROZEN_OK = re.compile(r"냉동\S*\s*(?:이?라도|도|이어도|여도)?\s*(?:괜찮|좋아|좋고|상관\s*없|돼|되고|오케이|ㅇㅋ)")
_PART_WORD = r"딸기|과일|생크림|크림|시트|장식|토퍼|초콜릿|상자|초(?![가-힣])|재료"
_IN_BOX = re.compile(
    rf"(?:사진|이미지|그림).{{0,20}}(?:포함|들어|오는|오나|와요|같이|주는|주나|나온|있는|보이는)|(?:{_PART_WORD})\S*\s*(?:다\s*|같이\s*|함께\s*|따로\s*)*(?:포함|들어|오는|오나|주나|주는|별도|사야|있는\s*거)"
    r"|(?:빠진|부족한|더\s*사야|따로\s*사야|추가로\s*사야|더\s*필요한|따로\s*필요한)"
)
_SHIP = re.compile(r"배송비?\s*(?:까지|포함|해서|합쳐|합해)")
_PEOPLE = re.compile(
    r"혼자|둘이|두\s*(?:명|사람)|셋이|세\s*(?:명|사람)|넷이|네\s*(?:명|사람)|[2-9]\s*(?:명|인)(?![가-힣]*분\s*기)|식구"
)


def _say(text: str | None) -> str:
    t = bake_kind.spell(" ".join((text or "").split()))
    return re.sub(r"케인(?=\s*(?:판매|파는|제과|가게))", "케이크", t)


def live(state: dict) -> dict | None:
    """지금 보고 있는 것이 케이크·키트면 그 조건 — 다른 식품으로 넘어갔으면 None."""
    from app.services.chat import cond_change

    want = (state or {}).get("bake")
    if not want or state.get("mode") != "shopping":
        return None
    return want if bake_kind.spell(cond_change.food_of(state)) == want.get("food") else None


def _switch(want: dict, was: dict | None, t: str) -> dict:
    """앞에서 말한 조건 가운데 이번 말이 건드리지 않은 것은 남긴다."""
    keep = {}
    if was and not re.search(r"그냥|걍", t):
        if was["form"] != want["form"] and was.get("event") and want["form"] in ("done", "kit"):
            keep["event"] = want.get("event") or was["event"]
        if want["form"] == "done" == was["form"] and want.get("maker"):      # '유명 제과점 케이크도 파나요?' — 보던 행사는 그대로
            keep["event"] = want.get("event") or was.get("event")
        if want["form"] == "kit" == was["form"] and want["item"] == was["item"]:
            keep |= {k: want.get(k) or was.get(k) for k in ("no_oven", "decorate")}
            keep["event"] = want.get("event") or was.get("event")
    return dict(want, **keep)


def read(text: str | None, state: dict) -> dict | None:
    """{"kind": "find", "want": …} · {"kind": "box"|"frozen"|"in_box"|"ship"} · {"kind": "again", "text": …}. 맡지 않으면 None."""
    from app.services.chat import explain
    from app.services.chat.budget import parse_budget

    t = _say(text)
    if not t or len(t) > _MAX or explain.looks_like_title(t):
        return None
    was, turns = live(state), state.get("turns") or []
    last = turns[-1] if turns else {}
    if _TO_PRODUCT.search(t) and last.get("stage") == "recipe_dish_or_product" and last.get("text"):
        return {"kind": "again", "text": f"{last['text']} 상품 추천해 줘"}
    if (
        was and _TO_PRODUCT.search(t) and bake_kind.read(t) is None
    ):  # 이미 상품을 보고 있을 때 — 되묻지 않고 같은 조건으로 다시 찾는다
        return {"kind": "find", "want": was, "was": was}
    if bake_kind.no_kit(t) and not _ASIDE.search(t) and (was or bake_kind.read(t)):
        return _without_kit(t, was)
    if was and (_IN_BOX.search(t)) and not re.search(r"찾아|추천", t) and not (_SHIP.search(t) and parse_budget(t)):
        return {"kind": "in_box", "want": was}
    want = bake_kind.read(t)
    if want is None and bake_kind.bare_kit(t) and (item := (was or state.get("bake") or {}).get("item")):
        want = {"form": "kit", "item": item, "event": None, "no_oven": False, "decorate": False, "maker": False}
    seller = bool(_SELLER.search(t) and _ANY.search(t) and not _JOIN.search(t))
    if seller and (want is None or want["form"] == "done") and (want or was or re.search(r"제과점", t)):
        want = dict(
            want or {"form": "done", "item": "케이크", "event": None, "no_oven": False, "decorate": False}, maker=True
        )
        return {"kind": "find", "want": want, "was": was, "seller": True}
    if want and not _ASIDE.search(t):
        if want["form"] == "box":
            return {"kind": "box"}
        if want["form"] != "done" or _JUST.search(t) and not re.search(r"케이크\s*말고", t):
            want = _switch(want, was, t)
            if want["form"] == "done" and (name := _flavor(t)):
                want["name"] = name
            return {"kind": "find", "want": want, "was": was, "famous": bool(want.get("maker") and _FAMOUS.search(t))}
    if not was or len(t) > 60:
        return None
    if was["form"] == "kit" and (bake_kind._NO_OVEN.search(t) or bake_kind._DECORATE.search(t)):
        more = {"no_oven": was.get("no_oven") or bool(bake_kind._NO_OVEN.search(t)),
                "decorate": was.get("decorate") or bool(bake_kind._DECORATE.search(t))}  # fmt: skip
        return {"kind": "find", "want": dict(was, **more), "was": was}
    if _SHIP.search(t) and parse_budget(t):
        return {
            "kind": "find",
            "want": was,
            "was": was,
            "ship": True,
            "people": (m := _PEOPLE.search(t)) and m.group(0),
        }
    if _FROZEN_OK.search(t):
        return {"kind": "frozen", "want": was}
    return None


_MORE = re.compile(r"더\s*(?:보여|찾아|추천|알려|있)|다른\s*(?:것|거|케이크)")
_FAMOUS = re.compile(r"유명|이름\s*난|인기|잘\s*나가|맛집")


def _without_kit(t: str, was: dict | None) -> dict:
    """'만들기 키트는 빼고 케이크만 더 보여 주세요' — 보던 행사와 맛은 그대로 두고 완제품만."""
    now = bake_kind.read(t)
    want = {"form": "done", "item": "케이크", "event": None, "no_oven": False, "decorate": False, "maker": False}
    want |= {k: v for k, v in (now or {}).items() if v and k in ("event", "maker")}
    want["event"] = want["event"] or (was or {}).get("event")
    if name := _flavor(t) or (was or {}).get("name"):
        want["name"] = name
    return {"kind": "find", "want": want, "was": was, "no_kit": True, "more": bool(was and was["form"] == "done" and _MORE.search(t))}


_FLAVOR = re.compile(
    r"(초코|초콜릿|딸기|치즈|생크림|고구마|당근|녹차|말차|망고|블루베리|티라미수|레드벨벳|아이스크림|쌀)\s*케이크"
)


def _flavor(t: str) -> str | None:
    m = _FLAVOR.search(t)
    return f"{m.group(1)} 케이크" if m else None


def food_name(want: dict) -> str:
    """다음 말을 이을 때 쓸 이름 — 이 이름으로 다시 찾아도 같은 종류가 나온다."""
    return bake_kind.ask_of(dict(want, event=None, no_oven=False, decorate=False, maker=False), "").strip()


def lead(got: dict, conds: list[str]) -> str:
    """무엇이 바뀌었고 무엇을 그대로 두었는지."""
    want, was = got["want"], got.get("was") or {}
    name = food_name(want)
    ro = "로" if not bake_kind._batchim(name) else "으로"
    out = []
    if got.get("no_kit"):
        out.append(f"만들기 키트는 빼고 **{want['event'] + ' ' if want.get('event') else ''}{name}**만 찾았어요.")
    elif got.get("ship"):
        out.append(f"예산만 바꾸고 **{name}** 조건은 그대로 두고 다시 봤어요.")
    elif was.get("event") and not want.get("event"):
        out.append(f"{was['event']} 조건은 빼고 **{name}**{ro} 넓혀서 찾았어요.")
    elif was and was.get("form") != want["form"]:
        out.append(f"이번에는 **{name}**{ro} 바꿔 찾았어요.")
    elif want.get("no_oven") or want.get("decorate"):
        out.append("**오븐 없이 꾸미기만** 한다는 조건으로 키트를 다시 봤어요.")
    else:
        out.append(f"**{want['event'] + ' ' if want.get('event') else ''}{name}**{ro} 찾았어요.")
    if want["form"] == "deco":
        out.append("먹을 수 있는 장식만 봤어요. 초나 토퍼처럼 먹지 않는 장식은 여기서 찾아 드리지 않아요.")
    if got.get("famous"):
        out.append(
            "얼마나 유명한지는 제가 확인할 수 없어서, 상품명에 제과점이나 호텔, 카페 이름이 적힌 케이크를 찾아봤어요. 찾는 곳이 있으면 이름을 말씀해 주세요."
        )
    if got.get("seller"):
        out.append(
            "판매자 이름으로 가게를 찾아 드리는 기능은 없어요. 대신 케이크 상품을 찾아봤어요. 어느 가게가 직접 파는지는 판매처에서 확인해 주세요."
        )
    if conds:
        out.append(f"지금 조건: {' · '.join(conds)}.")
    if got.get("ship"):
        out.append(
            "배송비가 확인되지 않은 상품은 상품값만 견줬어요. 배송비를 더해도 예산 안인지는 주문 화면에서 꼭 확인해 주세요."
        )
    if got.get("people"):
        out.append("몇 명이 먹을 크기인지는 가게마다 달라서, 상품명에 적힌 호수나 인분만 참고해 주세요.")
    return " ".join(out)


BOX_MD = (
    "케이크 상자나 틀, 받침 같은 도구는 식품이 아니라서 여기서는 찾아 드리지 않아요. "
    "케이크나 만들기 키트, 먹을 수 있는 장식은 찾아 드릴 수 있어요."
)
BOX_CHIPS = ["케이크 만들기 키트 보기", "케이크 장식 보기"]


def _short(title: str) -> str:
    t = re.sub(r"\([^)]*\)", " ", title or "")
    t = " ".join(t.split())
    return t if len(t) <= 34 else t[:33] + "…"


def frozen_md(cards: list[dict]) -> str:
    from app.services.chat import explain

    hit = [c for c in cards if explain.is_frozen(c.get("title") or "")]
    head = "냉동도 괜찮다고 기억해 둘게요. 다른 조건은 그대로예요."
    if not hit:
        return head + " 지금 보신 상품에는 상품명에 냉동이라고 적힌 것이 없어요."
    rows = "\n".join(f"- {_short(c['title'])}" for c in hit[:3])
    return f"{head} 지금 목록에도 냉동 상품을 함께 넣어 견줬어요. 상품명에 냉동이라고 적힌 것은 {len(hit)}개예요.\n{rows}\n\n해동 시간과 보관 방법은 판매처에서 확인해 주세요."


def in_box_md(text: str, cards: list[dict]) -> str:
    """구성을 묻는 말 — 상품명에 적힌 것만 답하고, 사진으로 짐작하지 않는다."""
    t = _say(text)
    fruit = bool(re.search(r"딸기|과일|사진|이미지|그림", t))
    out = ["사진만으로는 들어 있다고 말씀드릴 수 없어요. 사진 속 과일이나 장식은 연출일 때가 많아요." if re.search(r"사진|이미지|그림", t)
           else "저는 상품명에 적힌 구성만 확인할 수 있어요."]  # fmt: skip
    rows = []
    for c in cards[:4]:
        have = bake_kind.parts(c.get("title"))
        said = " · ".join(have) or "구성이 적혀 있지 않아요"
        tail = " (과일 표기 없음)" if fruit and "과일" not in have else ""
        rows.append(f"- **{_short(c.get('title') or '')}**: {said}{tail}")
    if rows:
        out.append("상품명에 적힌 것은 이래요.\n\n" + "\n".join(rows) + "\n")
    out.append(
        "판매처의 '구성품' 칸에서 시트, 크림, 과일, 초, 상자가 들어 있는지 확인하고, 없는 것만 따로 준비하시면 돼요."
    )
    return "\n\n".join(out)
