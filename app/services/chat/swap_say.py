"""'피스타치오 스프레드로 딸기잼을 대신해서 쿠키 속에 쓰려고' — 한 식품을 다른 식품 자리에 쓰려는 이야기 (2026-12-23).

전에는 '피스타치오'를 찾아 볶은 통견과를 1번으로 보였다. 무엇을(use) 무엇 대신(old) 어디에(where) 쓰려는지 적고,
같은 양으로 바꿔도 된다고 말하지 않는다. 제품을 찾아 달라고 하면 둘을 하나씩 찾는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_SWAP = re.compile(
    r"(?P<use>[가-힣A-Za-z]+(?:\s[가-힣A-Za-z]+)?)(?:으로|로)\s+(?P<old>[가-힣A-Za-z]{1,8}?)(?:을|를)?\s*(?:대신|대체)\S*\s*(?P<rest>.*)"
)
_WHERE = re.compile(r"(?P<w>[가-힣]{1,8}(?:\s*속|\s*안|\s*위)?)\s*에\s*(?:넣|쓰|쓸|바르|올리|채우)")
_JUNK = re.compile(r"공병|유리병|빈\s*병|용기|통\s*견과|볶음|생\s*피스타치오|원물|알맹이|메이커|틀|스푼")


def read(text: str | None, now: dict | None) -> dict | None:
    from app.services.chat import say_trim

    t = " ".join((text or "").split())
    if not 6 <= len(t) <= 90:
        return None
    if (
        (m := _SWAP.search(t))
        and not re.search(r"추천|찾아|레시피|식단", t)
        and say_trim.is_food(m["use"])
        and say_trim.is_food(m["old"])
    ):
        w = _WHERE.search(m["rest"])
        return {"kind": "new", "swap": {"use": m["use"], "old": m["old"], "where": w["w"] if w else None}}
    if not now:
        return None
    if re.search(r"각각|하나씩|둘\s*다", t) and re.search(r"찾|골라|보여|추천", t):
        return {"kind": "find"}
    if re.search(r"확정|같은\s*(?:양|\d+\s*g)|\d+\s*g|비율|얼마나", t):
        return {"kind": "amount", "none": bool(re.search(r"없", t))}
    return None


def _where(s: dict) -> str:
    return f"**{s['where']}**에" if s.get("where") else "말씀하신 곳에"


def new_md(s: dict) -> str:
    from app.services.chat.talk_gate import josa

    return (
        f"**{s['old']} 대신 {s['use']}**{josa(s['use'], '을', '를')} {_where(s)} 쓰시려는 것으로 적었어요. 상품은 아직 찾지 않았어요.\n\n"
        "바꿀 때 달라지는 것은 이래요.\n"
        "- **되기**: 잼은 물기가 있고, 견과 스프레드는 기름이 많아 구울 때 퍼지거나 흐르는 모습이 달라요\n"
        "- **단맛과 신맛**: 과일의 새콤함이 빠지고 고소한 맛이 늘어요\n"
        f"- **알레르기**: {s['use']}에 견과나 우유 성분이 들었는지 봐야 해요\n\n"
        "**레시피가 있으신가요, 쓰실 제품은 정하셨나요?** 둘 중 하나를 알면 양을 어떻게 볼지 말씀드릴 수 있어요."
    )


def amount_md(s: dict) -> str:
    return (
        f"네, **같은 무게로 바꿔도 된다고 정하지 않을게요.** {_where(s)} 쓸 {s['use']}의 양은 아직 알 수 없어요.\n\n"
        "**정하려면 필요한 것**\n- 레시피에 적힌 잼의 양과 반죽 크기\n- 두 제품의 당류와 지방 (포장의 영양표시)\n- 스프레드가 얼마나 단단한지\n\n"
        "**지금 하실 수 있는 것**: 쿠키 한두 개만 먼저 만들어, 적은 양부터 넣고 흐르는지 보세요."
    )


def query(name: str) -> str:
    return name


def keep(items: list[dict], name: str) -> tuple[list[dict], str]:
    """그 식품 이름이 모두 들어 있고 빈 병·통견과가 아닌 것 하나."""
    words = name.split()
    ok = [c for c in items if all(w in (c.get("title") or "") for w in words) and not _JUNK.search(c["title"])]
    return ok[:1], "빈 병과 통견과를 빼고 나니 맞는 상품을 찾지 못했어요"


def find_md(s: dict) -> str:
    return (
        f"{_where(s)} 쓸 것으로 **하나씩**만 찾았어요. 빈 병과 통견과는 뺐어요. "
        "100g당 당류·지방과 되기를 나란히 보시면 돼요. 같은 양으로 바꿔도 되는지는 이것만으로 정할 수 없어요."
    )
