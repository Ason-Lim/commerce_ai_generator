"""보여 준 목록이나 바로 앞 답에 이어지는 말 (2026-12-23 종합 세트).

무엇이 잘못됐나: '가정용으로 살 만한 것만'이 '가정용 것만'을, '소스만 저렴한 상품은 빼고'가 '소스'를 찾았고,
'조건 안 맞으면 억지로 넣지 마'·'오늘은 안 사. 후보만 남겨줘'·'개인용이랑 단체용 나눠서'를 알아듣지 못했다.

원칙: 새로 찾지 않고 보던 것 안에서 가른다. 상품명에 적힌 것만 근거로 쓰고, 모르는 것은 확인 필요로 적는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_KO = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
_BULK = re.compile(r"업소용|식자재|대용량|벌크|도매|(?<![\d.])(?:[5-9]|\d{2,})(?:\.\d+)?\s*kg", re.I)
_HOME = re.compile(r"가정용|집에서\s*먹을\s*(?:만큼|양)")
STRICT = re.compile(
    r"(?:이\s*|그\s*)?(?:조건\S{0,2}\s*)?(?:에\s*)?(?:안\s*맞|맞지\s*않|맞는\s*(?:게|것이|거)\s*없)\S*\s*(?:상품\S{0,2}\s*)?(?:그냥\s*)?"
    r"(?:억지로\s*(?:넣|채우|추천|보여)\S*\s*(?:마|말)\S*|없다고\s*(?:해|말)\S*(?:\s*줘)?|(?:넣|채우|보여\s*주)지\S{0,2}\s*(?:마|말)\S*)"
)
_AGAIN = re.compile(r"(?:이|그|지금)\s*조건\S{0,4}\s*(?:다시\s*)?(?:골라|찾아|추천|보여)|다시\s*(?:골라|찾아|추천)")
_CHEAP = re.compile(
    r"(?:표시\s*)?(?:상품)?\s*(?:가격|상품가|값|가)\S{0,2}\s*(?:이\s*)?(?:낮은|싼|저렴한)\s*(?:순|것부터|거부터)"
)
_ENDS = re.compile(r"(?:첫\s*번?째|1번|맨\s*위)\S{0,2}\s*(?:이?랑|하고|과|와)?\s*(?:마지막|맨\s*(?:끝|아래))")
_KEEP = re.compile(r"(?P<n>첫|두|세|네|다섯)\s*번?째\S{0,2}\s*(?:\S+\s+){0,2}?(?:보관|남겨|킵)")
_NO_BUY = re.compile(r"(?:오늘은|지금은|이번에는|이번엔|일단)\s*안\s*(?:사|살)")
_LEAVE = re.compile(r"남겨|보관|기록|저장")
_SUM_SHOP = re.compile(
    r"^(?P<a>.{0,24}?정리)(?:하고|한\s*(?:다음|뒤)에?|해\s*주고)\S{0,2}\s*(?P<b>.*(?:상품|후보|제품)\S{0,2}\s*.{0,8}(?:보여|추천|찾아|골라).*)$"
)
_TWO_USE = re.compile(r"개인용?\S{0,3}\s*.{0,6}단체용?|단체용?\S{0,3}\s*.{0,6}개인용?|혼자\s*먹을\s*\S+\s*.{0,8}단체")
_DISLIKE = re.compile(r"느끼|기름진|너무\s*단|딱딱|매운")
_ONLY_SAUCE = re.compile(r"소스|양념|육수|스프|베이스|다대기")
_SWEET_FOOD = re.compile(
    r"쿠키|케이크|초콜릿|젤리|사탕|캔디|탕후루|마카롱|도넛|도너츠|타르트|푸딩|아이스크림|잼|시럽|약과|디저트|와플|크로플|모찌|찹쌀떡|에이드|스무디|라떼"
)
_DOMESTIC = re.compile(r"국내산|국산")
_ORIGIN = re.compile(
    r"국내산|국산|수입|노르웨이|중국|일본|미국|호주|칠레|러시아|캐나다|베트남|태국|스페인|이탈리아|프랑스|독일|페루|아르헨티나|뉴질랜드|[가-힣]{2,4}산(?=\s|$|\))"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def read(text: str | None, state: dict, cards: list[dict], query: str | None, last: str) -> dict | None:
    """{'kind': …} — 앞 답에 이어지는 말이 아니면 None. say 가 있으면 그 말로 다시 읽는다."""
    t = _t(text)
    if not 4 <= len(t) <= 90:
        return None
    if (m := _SUM_SHOP.match(t)) and "조건" in m["a"]:
        return {"kind": "sum_shop", "first": m["a"] + "해 줘", "then": m["b"]}
    if _TWO_USE.search(t) and re.search(r"나눠|구분|따로|정리", t):
        return {"kind": "two_use"}
    if last == "shopping_hot" and re.search(r"(?:너무\s*)?(?:달지\s*않|안\s*단|덜\s*단)", t) and len(t) <= 30:
        return {"kind": "hot_plain"}
    if last == "brief" and len(t) <= 20 and _DISLIKE.search(t) and re.search(r"싫|빼|말고|별로", t):
        if first := _snack_ask(state):
            return {"kind": "again", "say": f"{first}. {t}"}
    if m := STRICT.search(t):
        rest = re.sub(r"^[\s.,!]+|[\s.,!]+$", "", t[: m.start()] + " " + t[m.end() :]).strip()
        if _AGAIN.search(rest) and not re.search(r"\d", rest):
            if first := _snack_ask(state):
                more = [
                    x["text"]
                    for x in (state.get("turns") or [])[-4:]
                    if _DISLIKE.search(x.get("text") or "") and len(x["text"]) <= 24
                ]
                return {"kind": "strict", "say": ". ".join([first, *more])}
            return {"kind": "strict", "say": rest}
        if (
            not query and re.search(r"\d|원", rest) and (first := _snack_ask(state))
        ):  # 앞에서 찾지 못한 간식에 예산을 더한 말
            return {"kind": "strict", "say": f"{first}. {rest}"}
        if re.search(r"\d|원", rest) and query and not re.search(r"후보|명|세트", rest):
            return {"kind": "strict", "say": f"{query} {re.sub(r'만$', '', rest)} 추천해 줘", "query": query}
        return None
    if (
        _TEAM.search(t)
        and re.search(r"간식|다과|먹을\s*(?:거|것)", t)
        and _GIVE.search(t)
        and ((state.get("buy_conds") or {}).get("people") or 0) >= 8
    ):
        return {"kind": "team"}
    if not cards:
        return (
            {"kind": "home_new", "say": f"{query} 추천해 줘"} if query and _HOME.search(t) and _only_home(t) else None
        )
    if _HOME.search(t) and _only_home(t):
        return {"kind": "home"}
    if re.search(r"소스|양념|육수", t) and re.search(r"빼|제외|말고", t) and re.search(r"비교|구성끼리|견줘", t):
        return {"kind": "real_meal"}
    if re.search(r"육수|소스|채소|사리", t) and re.search(r"따로\s*사", t) and re.search(r"키트", query or ""):
        return {"kind": "add_on", "what": re.search(r"육수|소스|채소|사리", t)[0]}
    if _ENDS.search(t) and re.search(r"차이|비교|달라", t) and len(cards) >= 2:
        return {"kind": "ends"}
    if (
        re.search(r"손질", t)
        and re.search(r"빼|제외|말고|적은|없는", t)
        and re.search(r"키트", query or "")
        and len(t) <= 40
    ):
        return {"kind": "prep"}
    if _CHEAP.search(t) and "상품가" in t:
        return {"kind": "again", "say": "가격 낮은 순으로"}
    if _NO_BUY.search(t) and _LEAVE.search(t):
        return {"kind": "hold"}
    if (m := _KEEP.search(t)) and not re.search(r"보관\s*(?:법|방법|어떻게)", t):
        return {"kind": "again", "say": f"{m['n']} 번째를 골라 둬"}
    if (
        re.search(r"국내\S{0,2}\s*(?:에서\s*)?(?:만든|제조|가공)", t)
        and re.search(r"수입", t)
        and re.search(r"말고|빼|제외", t)
    ):
        return {"kind": "made_here"}
    if re.search(r"원산지|산지", t) and re.search(r"모르|미확인|없는|안\s*적", t) and re.search(r"따로|나눠|구분", t):
        return {"kind": "no_origin"}
    return None


_FEW = re.compile(r"(?<![가-힣\d])(?P<n>[1-5]|한|두|세|네|다섯)\s*(?:개|가지|후보|곳)\s*까지")
TODAY = re.compile(r"(?:오늘|당일|지금)\s*.{0,12}(?:받을\s*수|받아\s*볼|도착|배달|배송)")
TODAY_MD = "**오늘 안에 받으실 수 있는지**는 상품 정보로 확인하지 못해요. 주소와 주문 마감 시각에 따라 달라서, 판매처 페이지의 도착 예정일을 먼저 봐 주세요."
_TEAM = re.compile(r"회사|팀(?![가-힣]{2})|사무실|직원|동료|부서|학급|행사")
_GIVE = re.compile(r"돌릴|돌리|나눠|나누어|단체")


_HAVE_ONLY = re.compile(
    r"^(?:집에\s*)?(?P<a>\S{1,8}?)(?:하고|이랑|랑|와|과)\s*(?P<b>\S{1,8}?)만\s*있어(?:요)?[\s.,!]+(?:부족한|없는|모자란)\s*(?:것|거|재료)\S{0,2}\s*(?:추천|알려|보여|골라)"
)


def have_only(text: str | None) -> list[str] | None:
    """'집에 된장하고 두부만 있어. 부족한 것만 추천해줘' → ['된장', '두부']."""
    m = _HAVE_ONLY.search(_t(text))
    return [m["a"], m["b"]] if m else None


def rest_md(md: str, have: list[str]) -> str:
    """재료 정리 답에서 있다고 한 것을 빼고 나머지를 살 것으로 — '두부만 있어'에 두부를 사라고 하지 않는다."""
    m = re.search(r"- 확인 전 \d+개: (?P<x>[^\n]+?) — 부족으로 보지 않았어요", md)
    if not m:
        return md
    names = m["x"].split("·")
    own = [n for n in names if any(h in n for h in have)]
    rest = [n for n in names if n not in own]
    head = md.split("\n", 1)[0].split(" — ")[0]
    return (
        f"{head} — 집에 있다고 하신 **{'·'.join(have)}**{'은' if (ord(have[-1][-1]) - 0xAC00) % 28 else '는'} 뺐어요.\n\n"
        f"**없는 재료 {len(rest)}가지**\n{', '.join(rest)}\n\n"
        "소금·간장처럼 집에 있는 양념이 더 있으면 말씀해 주세요. 그것까지 빼고 상품을 찾아 드릴게요."
    )


ON_SKIN = re.compile(r"피부용|마사지|바디\s*오일|스킨케어|화장품")  # 뜨는 '식품' 목록에 넣지 않는다


def few(text: str | None) -> int | None:
    """'후보 세 개까지' — 넘겨 보여 주지 않을 개수."""
    m = _FEW.search(_t(text))
    return (_KO.get(m["n"]) or {"한": 1}.get(m["n"]) or int(m["n"])) if m else None


def team(bc: dict) -> str:
    """여럿에게 돌릴 간식 — 한 사람 먹을 상품을 바로 늘어놓지 않고 기준부터."""
    from app.services.chat import talk_gate

    rows = talk_gate.cond_lines(bc)
    return (
        "여럿이 나눠 드실 간식이라 **나눠 주기 쉬운지부터** 볼게요. 혼자 드시는 큰 봉지 상품은 바로 보여 드리지 않았어요.\n\n"
        "**고르는 기준**\n- 하나씩 포장되어 있는지\n- 냉장고 없이 둘 수 있는지\n- 가루나 냄새가 적은지\n- 인원보다 조금 넉넉한 개수인지\n\n"
        "**볼 만한 종류**\n- **쿠키·구운 과자** — 하나씩 집어 가기 쉬워요\n- **약과·한과** — 어르신이 계신 자리에도 무난해요\n- **견과 소포장** — 덜 달아요. 견과를 못 드시는 분이 있는지 먼저 확인하세요\n\n"
        + ("지금 조건\n" + "\n".join(f"- {x}" for x in rows) + "\n\n" if rows else "")
        + "**1인당 예산과 받는 날**을 알려 주시면 그에 맞춰 찾아 드릴게요."
    )


def ends(cards: list[dict], shown: list | None) -> str:
    """화면에 보이는 순서로 첫째와 마지막의 구성 — 상품명에 적힌 것만."""
    at = {str(c.get("key")): i for i, c in enumerate(shown or [])}
    rows = sorted((c for c in cards if not at or str(c.get("key")) in at), key=lambda c: at.get(str(c.get("key")), 0))
    a, b = rows[0], rows[-1]

    def row(name: str, c: dict) -> str:
        title = c.get("title") or ""
        amount = re.search(r"\d+(?:\.\d+)?\s*(?:kg|g|ml|L)(?![a-z])", title, re.I)
        pack = re.search(r"\d+\s*(?:봉|팩|개입|개|입|인분|마리)", title)
        return f"**{name}** — {title}\n- 용량: {amount[0] if amount else '표기 없음'}\n- 묶음: {pack[0] if pack else '표기 없음'}\n- 표시 가격: {_price(c)}"

    return (
        "**지금 보이는 순서**로 첫 번째와 마지막을 견줬어요. 상품명에 적힌 것만 봤어요.\n\n"
        + row("첫 번째", a)
        + "\n\n"
        + row("마지막", b)
        + "\n\n속재료의 양이나 배송비는 상품명에 없어 판매처에서 확인하셔야 해요."
    )


def prep(cards: list[dict]) -> tuple[str, list[dict]]:
    """손질이 많은 것을 빼 달라는 말 — 손질을 마쳤다고 적힌 것만 근거가 된다."""
    done = [
        c
        for c in cards
        if re.search(r"손질\s*(?:완료|된|한)|간편|전자레인지|바로\s*조리|데우기만|완조리", c.get("title") or "")
    ]
    if done:
        return (
            f"상품명에 **손질이 끝났거나 간편하다고 적힌 {len(done)}개**만 남겼어요. 나머지는 손질이 얼마나 필요한지 적혀 있지 않아 뺐어요.",
            done,
        )
    return (
        "보던 후보의 상품명에는 **손질이 얼마나 필요한지 적혀 있지 않아요.** 많다고 짐작해서 빼지는 않았고, 앞에서 말씀하신 조건은 그대로예요.\n\n"
        "판매처에서 **채소가 썰려 오는지, 고기에 양념이 되어 있는지, 육수가 따로 들어 있는지** 세 가지를 보시면 손질이 적은 것을 가릴 수 있어요.",
        [],
    )


def _only_home(t: str) -> bool:
    """식품 이름을 새로 대지 않은 '가정용으로 살 만한 것만'."""
    from app.services.chat import search_gate

    return bool(re.search(r"추천|골라|찾아|보여|것만|거만|걸로", t)) and not search_gate.new_food(
        _HOME.sub(" ", t), None
    )


def _snack_ask(state: dict) -> str | None:
    """이 대화에서 처음 한 간식 부탁을 간식 찾기 말로."""
    for x in reversed((state.get("turns") or [])[-5:]):
        s = _t(x.get("text"))
        if re.search(r"간식|디저트", s) and re.search(r"추천|찾아|골라", s):
            return re.sub(r"[.!?~\s]+$", "", re.sub(r"(?:추천|골라)(?:해)?\s*(?:줘|주세요|줄래)", "찾아줘", s))
    return None


def _price(c: dict) -> str:
    return f"{c['price']:,}원" if c.get("price") else "가격 미확인"


def home(cards: list[dict]) -> tuple[str, list[dict]]:
    """업소용·큰 용량을 뺀 후보."""
    keep = [c for c in cards if not _BULK.search(c.get("title") or "")]
    gone = [c for c in cards if c not in keep]
    if not keep:
        return (
            "보던 후보는 모두 **업소용이거나 큰 용량**이라고 적혀 있어요. 가정에서 드실 만한 것이라고 권해 드릴 상품이 없어요.",
            [],
        )
    md = f"보던 후보 안에서 **가정에서 드실 만한 것 {len(keep)}개**만 남겼어요."
    md += (
        f" 업소용이나 큰 용량으로 적힌 **{len(gone)}개**는 뺐어요."
        if gone
        else " 업소용이나 큰 용량으로 적힌 것은 없었어요."
    )
    return md + " 한 번에 드실 양인지는 중량과 마릿수를 보고 골라 주세요. 제철이라서 권하는 것은 아니에요.", keep


def real_meal(cards: list[dict], people: int | None, cap: int | None) -> tuple[str, list[dict]]:
    """소스·육수만 파는 것을 빼고, 한 끼가 되는 구성끼리 몇 팩인지."""
    import math

    from app.services.chat import kit_compare, list_talk

    keep = [
        c
        for c in cards
        if not (_ONLY_SAUCE.search(c.get("title") or "") and not re.search(r"키트|전골|포함", c["title"]))
    ]
    if not keep:
        return "보던 후보에는 소스가 아닌 한 끼 구성이 없어요. 억지로 넣지 않았어요.", []
    rows = []
    for i, c in enumerate(keep[:5]):
        s, fee = kit_compare.servings(c.get("title") or ""), kit_compare._ship(c)
        k = math.ceil(people / s) if people and s else 1
        need = f"{s}인분 표기, {k}팩 필요" if s and people else f"{s}인분 표기" if s else "인분 표기 없음"
        total = (c.get("price") or 0) * k
        money = f"상품값 {total:,}원" + (
            f" + 배송비 {fee:,}원 = **{total + fee:,}원**" if fee is not None else " + 배송비 확인 필요"
        )
        if cap:
            money += " (예산 넘음)" if total + (fee or 0) > cap else " (예산 안)" if fee is not None else ""
        inside = "·".join(w for w in ("고기", "채소") if w in c["title"])
        rows.append(
            f"- **{list_talk.mark(i)}** {c['title'][:32]} — {need} · {money} · {inside + ' 표기 있음' if inside else '고기·채소가 들었는지 확인 필요'}"
        )
    gone = len(cards) - len(keep)
    md = (
        "**소스나 육수만 파는 상품은 빼고** " if gone else "보던 후보에 소스만 파는 상품은 없었어요. "
    ) + "한 끼가 되는 구성끼리 견줬어요.\n\n"
    return md + "\n".join(
        rows
    ) + "\n\n따로 사실 재료가 있으면 그 값도 더해야 해요. 구성은 판매처 상세에서 확인해 주세요.", keep


def add_on(what: str, cards: list[dict], cap: int | None) -> str:
    from app.services.chat import kit_compare, list_talk
    from app.services.chat.talk_gate import josa

    md = f"네, **{what}{josa(what, '은', '는')} 따로 사도 되는 것**으로 볼게요."
    if not cap:
        return md + f" {what} 값까지 합칠 전체 예산을 알려 주시면 남는 금액을 계산해 드려요."
    md += f" **밀키트, {what}, 배송비를 모두 합쳐 {cap:,}원 이하**로 적어 두었어요.\n"
    for i, c in enumerate(cards[:4]):
        fee = kit_compare._ship(c)
        left = cap - (c.get("price") or 0) - (fee or 0)
        md += f"\n- **{list_talk.mark(i)}** {c['title'][:30]} {_price(c)} → "
        md += (
            "예산을 넘어요"
            if left < 0
            else f"{what}에 쓸 수 있는 돈 **{left:,}원**"
            + ("" if fee is not None else " (여기서 배송비를 더 빼야 해요)")
        )
    return md + f"\n\n한 팩 기준이에요. {what} 값은 아직 찾아보지 않았어요."


def hold(cards: list[dict], chosen: dict | None, query: str | None) -> str:
    from app.services.chat import list_talk

    md = "네, **오늘은 사지 않는 것**으로 할게요. 더 찾거나 권하지 않을게요. 이 대화에 남겨 둔 것은 이래요.\n"
    if (chosen or {}).get("title"):
        md += f"\n**보관한 후보**: {chosen['title']}" + (f" ({_price(chosen)})" if chosen.get("price") else "") + "\n"
    md += f"\n**보던 {query or '상품'}**\n" + "\n".join(
        f"- {list_talk.mark(i)} {c['title'][:40]} · {_price(c)}" for i, c in enumerate(cards[:5])
    )
    return md + "\n\n주문한 것은 없어요. 가격은 바뀔 수 있으니 다시 보실 때 확인해 드릴게요."


def made_here(cards: list[dict]) -> str:
    from app.services.chat import list_talk

    good = [(i, c) for i, c in enumerate(cards) if _DOMESTIC.search(c.get("title") or "")]
    md = "네, **국내에서 만들었다는 것과 원재료가 국내산이라는 것은 달라요.** '국내 제조'라고만 적힌 것은 국내산으로 보지 않을게요.\n\n"
    if good:
        return (
            md
            + "상품명에 **국내산**이라고 적힌 후보\n"
            + "\n".join(f"- {list_talk.mark(i)} {c['title']} · {_price(c)}" for i, c in good[:5])
            + "\n\n주문 전에 상세 페이지의 원산지 칸도 확인해 주세요."
        )
    return md + "지금 보던 후보에는 국내산이라고 적힌 것이 없어요."


def origin_split(items: list[dict], query: str) -> tuple[str, list[dict]]:
    """원산지 표기가 있는 것과 없는 것 — 없는 것은 추천에서 빼고 따로."""
    known = [c for c in items if _DOMESTIC.search(c.get("title") or "")]
    dark = [c for c in items if not _ORIGIN.search(c.get("title") or "")]
    md = "**원산지를 모르는 것은 기본 추천에 넣지 않고** 따로 적었어요. 브랜드나 만든 곳으로 산지를 짐작하지 않았어요.\n\n"
    md += f"**국내산이라고 적힌 {query}**\n" + (
        "\n".join(f"- {c['title']} · {_price(c)}" for c in known[:5]) or "- 없어요"
    )
    md += "\n\n**원산지를 확인하지 못한 것** (추천 아님)\n" + (
        "\n".join(f"- {c['title']} · {_price(c)}" for c in dark[:5]) or "- 없어요"
    )
    return md + "\n\n확인하지 못한 상품은 상세 페이지의 **원재료 원산지** 칸을 보셔야 해요.", known


def two_use(state: dict) -> str:
    """혼자 먹을 것과 단체에 돌릴 것의 조건을 따로."""
    from app.services.chat import group_say, wide_say

    w, c = state.get("wide") or {}, dict(state.get("buy_conds") or {})
    mine = [x for x in (wide_say.label(w.get("want") or {}),) if x]
    names = [x for x in w.get("names") or [] if x][:4]
    md = "두 가지는 고르는 기준이 달라서 따로 적을게요.\n\n**개인용**\n"
    md += "\n".join(
        f"- {x}"
        for x in (["조건: " + " · ".join(mine)] if mine else ["아직 말씀하신 조건이 없어요"])
        + (["볼 만한 종류: " + ", ".join(names)] if names else [])
    )
    rows = group_say.summary(c)
    md += "\n\n**단체용**\n" + "\n".join(f"- {x}" for x in rows or ["인원과 한 분당 금액을 아직 말씀하지 않으셨어요"])
    md += "\n- 볼 만한 종류: 약과, 쿠키, 드립백 커피처럼 **하나씩 포장되고 상온에 두는 것**"
    if names:
        md += f"\n- {', '.join(names[:2])} 같은 한 끼 음식은 냉장이나 조리가 필요한 것이 많아 **단체 답례품으로 그대로 권하지 않을게요**"
    return md + "\n\n단체용부터 찾을까요? '약과로 찾아줘'처럼 종류를 말씀해 주세요."


def hot_plain(listed: list[str]) -> str:
    sweet = [k for k in listed if _SWEET_FOOD.search(k)]
    rest = [k for k in listed if k not in sweet]
    md = "식품 종류로만 갈랐어요. 실제 단맛은 제품마다 달라 **당류 표시**를 보셔야 해요.\n\n"
    md += "**달지 않은 쪽**\n" + ("\n".join(f"- {k}" for k in rest) or "- 이번 목록에는 없어요")
    if sweet:
        md += "\n\n**달 수 있어 뺀 것**: " + ", ".join(sweet)
    return md + "\n\n궁금한 것을 고르시면 그 이름으로 찾아 드릴게요."
