"""'치즈 추천해 주세요'에 치즈 종류를 나눠 보여 주고, 앞에서 말한 요리를 이어받는다 (2026-12-27 사용자 치즈 대화 PDF).

무엇이 잘못됐나
- '치즈 추천'에 '치즈'라는 낱말로만 찾아 체다 슬라이스와 슈레드 치즈만 가격순으로 나왔다. 어떤 치즈를 어디에 쓰는지 설명이 없었다.
- '카르보나라에 넣는 치즈'를 물은 바로 뒤의 '치즈를 추천해 주세요'에 똑같은 목록이 또 나왔다.

나눈 일
- 종류를 나눠 찾고 보여 주는 일은 간식과 같은 길(shop_ask · snack_wide)을 쓴다. 여기는 말을 읽고 어떤 종류를 보일지만 정한다.
- 용도를 말하지 않으면 data/broad_picks.csv '치즈', 요리나 바라는 맛을 말했으면 cheese_facts.yaml 의 dishes·wants.
- 모르는 낱말이 하나라도 있으면 받지 않는다 ('파티에 쓸 치즈 찾아줘'·'모짜렐라 치즈 추천해줘'는 예전 길). AI 호출 없음.
"""

from __future__ import annotations

import datetime as dt
import re
from functools import lru_cache

from app.services.chat import cheese_talk as ct

GROUP = "치즈"
_HEAD = r"^(?:그럼|그러면|그냥|혹시|음|네|좋아)?\s*"
_ASK = r"(?:추천|골라|찾아|보여|사고\s*싶|살래)[가-힣\s]*[?.!~]*$"
_FILL = r"(?:(?:좀|하나|몇\s*개|이하로?|이내로?|안에서|안으로|정도로?|까지|상품|종류별로|종류)\s*)*"
_PUT = r"(?:넣|쓰|들어가|올리|얹|뿌리|곁들이|먹)는|넣을|쓸|들어갈|올릴|얹을|뿌릴|곁들일|먹을"
_JOIN = r"(?:에다가?|에는|에|용으로|용|이랑|랑|하고|과|와|(?:\s*만들|할)\s*때)?\s*(?:같이|함께)?\s*"
_BARE = re.compile(
    rf"{_HEAD}(?:상품(?:도|을)?\s*)?(?:좀\s*)?(?:추천|찾아|보여|골라)\s*(?:해\s*)?(?:줘|주세요|줄래)\S?[\s?.!~]*$"
)
_PLAIN = re.compile(rf"{_HEAD}(?:맛있는|괜찮은|좋은)?\s*치즈(?:도|를|은|는|로)?\s*{_FILL}{_ASK}")
_KINDS = re.compile(r"종류")
_ELSE = re.compile(
    rf"{_HEAD}(?:이거\s*말고\s*)?다른\s*(?:종류(?:의)?\s*)?치즈(?:도|를|은|는|로)?\s*{_FILL}(?:없\S{{0,3}}|있\S{{0,3}}|{_ASK})[?.!~\s]*$"
)

# 이름에 치즈가 들어도 치즈 자체가 아닌 것
_NOT_CHEESE = re.compile(
    r"케[이익]크|케익|치즈\s*볼|(?:모[짜차]렐라|치즈)\s*스틱|핫도그|돈[까가]스|카츠|소[시세]지|핫바|어묵|떡|빵|토스트|과자|크래커|쿠키|칩|팝콘|스낵|소스|딥|드레싱|"
    r"라면|파스타|스파게티|리[소조]또|만두|김밥|도우|샐러드|샌드위치|(?<!림)버거|피자(?!\s*(?:토핑|치즈|모[짜차]|슈레드|체다))|(?:치즈|렐라|체다|브리|졸라)\s*[맛향](?![가-힣])|"
    r"강판|그라인더|그레이터|나이프|커터|슬라이서|도마|보관|용기|만들기|키트|강아지|애견|반려|고양이|(?<![가-힣])펫|양초|모형|장난감"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


@lru_cache(maxsize=1)
def _dish_words() -> str:
    dishes = ct.facts()["dishes"]
    return "|".join([re.escape(d["name"]) for d in dishes] + [f"(?:{d['say']})" for d in dishes])


@lru_cache(maxsize=1)
def _for_dish() -> re.Pattern:
    return re.compile(
        rf"{_HEAD}(?!피자\s*치즈)(?P<dish>{_dish_words()}){_JOIN}(?:{_PUT})?\s*치즈(?:도|를|은|는|로)?\s*{_FILL}{_ASK}"
    )


@lru_cache(maxsize=1)
def _will_use() -> re.Pattern:
    """'까르보나라에 넣을 거야'·'샌드위치 해 먹으려고' — 여러 종류를 보여 준 뒤 쓸 곳만 말한 문장."""
    return re.compile(
        rf"{_HEAD}(?P<dish>{_dish_words()})(?:에다가?|에|용으로|이랑|랑|하고|과|와|을|를)?\s*(?:같이|함께)?\s*"
        r"(?:(?:넣|쓰|먹|얹|올리|뿌리|만들|해\s*먹)\S{0,2}려\S{1,4}|(?:넣을|쓸|먹을|얹을|올릴|뿌릴|곁들일|만들|해\s*먹을)\s*(?:거|건|생각|예정)\S{0,4})[\s.!~]*$"
    )


def _named(said: str) -> dict | None:
    return next((d for d in ct.facts()["dishes"] if d["name"] == said), None) or ct._dish(said)


def _want(name: str | None) -> dict | None:
    return next((w for w in ct.facts()["wants"] if w["name"] == name), None)


def place(name: str) -> str:
    """'까르보나라에 넣을 치즈' · '와인에 곁들일 치즈'"""
    verb = "곁들일" if "와인" in name else "올릴" if name in ("치즈 플래터", "피자") else "넣을"
    return f"{name}에 {verb} 치즈"


def ask_of(name: str) -> str:
    """요리나 바라는 맛의 이름을 다시 읽을 수 있는 부탁으로 — 버튼과 대화 기억(broad_q)에 쓴다."""
    return f"{name if _want(name) else place(name)} 찾아줘"


def plan(text: str | None) -> dict | None:
    """shop_ask.broad 가 돌려주는 모양의 계획. 치즈를 두루 찾는 말이 아니면 None."""
    from app.services.chat import shop_ask

    t = _t(text)
    if "치즈" not in t or len(t) > 60:
        return None
    said = shop_ask._no_money(t)
    pick = None
    if m := _for_dish().match(said):
        pick = _named(m["dish"])
    elif m := re.match(rf"(?P<n>.+ 치즈|.+까지 강한 치즈)\s+{_FILL}찾아", said):
        pick = _want(m["n"])
    if pick is None and not _PLAIN.match(said):
        return None
    got = shop_ask._plan(t, GROUP, dt.date.today().month)
    if got is None or pick is None:
        return got
    rows = [{"name": n, "query": ct._SEARCH.get(n, n), "must": ct._about(n)["say"], "tags": "", "months": "", "note": _dot(why), "source": ""}
            for n, why in pick["picks"]]  # fmt: skip
    n = shop_ask.SHOW
    return dict(got, rows=rows[:n], more=rows[n:], cheese_for=pick["name"], tip=pick.get("tip"))


def _dot(s: str) -> str:
    return s if s.endswith(".") else f"{s}."


def _last(state: dict | None) -> str:
    return str((((state or {}).get("turns") or [{}])[-1] or {}).get("stage") or "")


def _told(state: dict | None) -> str | None:
    """바로 앞에서 이야기한 요리나 바라는 맛."""
    s = state or {}
    if _last(s) == ct.STAGE:
        return (s.get("cheese") or {}).get("for")
    if _last(s) == "shop_broad" and (before := plan(s.get("broad_q"))):
        return before.get("cheese_for")
    return None


def read(text: str | None, state: dict | None, title: str | None = None) -> dict | None:
    """{'q': 기억할 부탁, 'carried': 앞에서 이어받은 이름} 또는 None. title: 지금 연 레시피 이름."""
    from app.services.chat.budget import parse_budget

    t = _t(text)
    if not t or len(t) > 60:
        return None
    if (got := plan(t)) and got.get("cheese_for"):
        return {"q": t, "carried": None}
    if _last(state) == "shop_broad" and plan((state or {}).get("broad_q")) and (m := _will_use().match(t)):
        return {"q": ask_of(_named(m["dish"])["name"]), "carried": None}
    if _ELSE.match(t) and (told := _told(state)):  # 그 요리에 맞는 치즈를 다 보였으면 두루 보인다
        shown = _last(state) == "shop_broad" and not plan(ask_of(told))["more"]
        return {"q": "치즈 추천해 줘", "carried": None} if shown else None
    name = _told(state) or ((ct._dish(title) or {}).get("name") if title and got else None)
    if name and (got or _last(state) == ct.STAGE and _BARE.match(t)) and not _KINDS.search(t):
        cap = parse_budget(t)
        return {"q": f"{cap['label']} {ask_of(name)}" if cap and not cap.get("none") else ask_of(name), "carried": name}
    return {"q": t, "carried": None} if got else None


def keep(cards: list[dict], row: dict) -> list[dict]:
    """그 종류의 치즈만, 업소용 큰 포장은 뒤로 (판매처 순서는 그대로)."""
    from app.services.chat import explain

    def ok(title: str) -> bool:
        return bool(re.search(row["must"], title)) and not _NOT_CHEESE.search(re.sub(r"\S*용(?![가-힣])", " ", title))

    got = [c for c in cards if ok(c.get("title") or "")]
    return sorted(got, key=lambda c: bool(explain.bulk_size(c, "치즈")))


def intro(plan_: dict) -> str:
    names = "·".join(r["name"] for r in plan_["rows"])
    rows = "\n".join(f"- **{r['name']}**: {r['note']}" for r in plan_["rows"])
    if name := plan_.get("cheese_for"):
        what = name if _want(name) else place(name)
        head = f"{'앞에서 말씀하신 ' if plan_.get('carried') else ''}**{what}**로 **{names}** 상품을 찾아 봤어요."
        return f"{head}\n\n{rows}" + (f"\n\n{plan_['tip']}" if plan_.get("tip") else "")
    return (
        f"**치즈**는 종류마다 맛과 쓰임이 달라서, 먼저 **{names}** 쪽으로 골라 봤어요.\n\n{rows}\n\n"
        "어디에 쓰실지 알려 주시면 그에 맞는 치즈로 다시 골라 드릴게요."
    )


def chips(plan_: dict) -> list[str]:
    each = [f"{r['query']} 추천해 줘" for r in [*plan_["rows"][:3], *plan_["more"][:2]]]
    return [*each, "치즈 종류별로 추천해 줘" if plan_.get("cheese_for") else "까르보나라에 넣을 치즈 추천해 줘"]
