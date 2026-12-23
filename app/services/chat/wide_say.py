"""식품 이름 없이 넓게 부탁한 첫 말과 바로 이어지는 조건 (2026-12-22 큐레이션·선물 측정 140차례).

측정에서 '요즘 집에서 먹기 좋은 거 큐레이션해줘'·'부모님 선물로 식품 하나'·'홈카페 디저트 좀 큐레이팅해 줘'에 식품 이름을 되물었고,
'식품 관련해서 좀 도와줘'는 '관련해서'를, '선물용으로도 무난한 거'는 그 말을 그대로 상품으로 찾았다.

- help    : 무엇을 도울 수 있는지와 고를 길
- home    : 한 끼와 간식 가운데 먼저 고르게 한다. 조건을 말하면 그 조건으로 종류를 좁힌다
- gift    : 선물 종류 — 보관·포장·나누기 쉬운지로 견준다. 받는 분의 나이·건강을 짐작하지 않고, 몸에 좋다고 하지 않는다
- dessert : 집에서 차와 먹을 디저트 종류

표에 적은 종류의 흔한 모습만 말한다 (상품마다 다르다고 밝힌다). 인기·판매량을 본 것이 아니다. 상품은 종류를 고른 다음에 찾는다.
알레르기는 저장하지 않는다 — 그 차례에 종류를 덜어 내고 남은 이름만 기억한다. 검색·AI 호출 없음.
"""

from __future__ import annotations

import re

# (이름, 갈래, 성질, 설명) — 성질: mild 자극 적음 · single 혼자 · hearty 든든 · rich 느끼할 수 있음 · light 가벼움 · sweet · chewy · hot
HOME = [
    ("죽", "한 끼", {"mild", "single", "light"}, "데우기만 하면 되는 순한 한 그릇"),
    ("곰탕", "한 끼", {"mild", "single", "hearty"}, "밥만 있으면 되는 맑은 국물"),
    ("잔치국수", "한 끼", {"mild", "single", "light"}, "맑은 국물에 말아 먹는 국수"),
    ("비빔밥", "한 끼", {"single", "hearty"}, "나물과 밥을 한 그릇에, 장은 조금씩 넣어 맞추기"),
    ("불고기", "한 끼", {"mild", "hearty"}, "밥에 얹거나 반찬으로 먹는 간장 양념 고기"),
    ("김치찌개", "한 끼", {"hearty", "hot"}, "밥과 먹는 얼큰한 국물"),
    ("카레", "한 끼", {"single", "hearty", "rich"}, "밥에 얹는 한 그릇"),
    ("누룽지", "간식", {"mild", "single", "light"}, "그냥 먹거나 끓여 먹는 고소한 것"),
    ("고구마말랭이", "간식", {"mild", "single", "sweet", "chewy"}, "그대로 집어 먹는 쫀득한 것"),
    ("요거트", "간식", {"mild", "single", "light"}, "떠먹는 가벼운 것"),
    ("약과", "간식", {"sweet", "chewy", "rich"}, "기름에 튀겨 꿀·조청을 입힌 달고 쫀득한 과자"),
    ("견과", "간식", {"single", "light"}, "한 줌씩 먹는 고소한 것"),
]
# (이름, 찾을 말, 성질, 보관, 포장, 실속)
GIFT = [
    (
        "전통 간식 세트",
        "한과 선물세트",
        {"sweet", "snack"},
        "실온에 두는 제품이 많아요. 떡이 섞이면 빨리 드셔야 해요",
        "낱개나 칸칸이 담은 상자가 흔해요",
        "조금씩 나눠 드시기 쉬워요",
    ),
    (
        "과일 세트",
        "과일 선물세트",
        {"sweet", "cold"},
        "서늘한 곳이나 냉장고 자리가 필요하고 오래 두기 어려워요",
        "상자가 크고 무거운 편이에요",
        "바로 드실 수 있지만 다 드시는 데 시간이 걸릴 수 있어요",
    ),
    (
        "참기름·들기름 세트",
        "참기름 선물세트",
        {"plain", "kitchen"},
        "자리를 적게 차지해요. 들기름은 냉장 보관하는 제품이 많아요",
        "병을 상자에 담은 구성이 흔해요",
        "집밥을 해 드시는 분이면 두고 쓰시기 좋아요",
    ),
    (
        "김 세트",
        "김 선물세트",
        {"plain", "kitchen"},
        "실온에 두고 습기만 피하면 되는 제품이 많아요",
        "낱봉으로 나뉜 제품이 많아요",
        "끼니마다 조금씩 드시기 쉬워요",
    ),
    (
        "차 세트",
        "차 선물세트",
        {"plain", "snack"},
        "실온에 두는 제품이 많고 자리를 적게 차지해요",
        "티백이면 하나씩 나뉘어 있어요",
        "차를 드시는 분께 맞아요. 카페인이 든 차도 있어요",
    ),
    (
        "견과 세트",
        "견과 선물세트",
        {"plain", "snack", "nut"},
        "개봉한 뒤에는 밀봉해 서늘하게 두어야 해요",
        "한 줌씩 나뉜 제품이 많아요",
        "못 드시는 분이 있어 먼저 여쭤보셔야 해요",
    ),
]
# (이름, 성질, 설명) — nut: 아몬드 같은 견과가 흔히 들어감 · cream: 생크림이 흔함
DESSERT = [
    ("슈톨렌", {"sweet", "yearend", "nut"}, "말린 과일을 넣고 설탕을 입힌 겨울 빵, 얇게 썰어 먹기"),
    ("진저쿠키", {"sweet", "yearend"}, "생강과 계피 향이 나는 바삭한 과자"),
    ("휘낭시에", {"sweet", "nut"}, "버터 향이 나는 작은 구움과자, 크림 없음"),
    ("마들렌", {"sweet"}, "촉촉한 조개 모양 구움과자, 크림 없음"),
    ("브라우니", {"sweet"}, "진한 초콜릿 맛, 작게 잘라 먹기"),
    ("양갱", {"sweet"}, "팥 앙금을 굳힌 것, 버터와 크림이 들어가지 않는 편"),
    ("카스텔라", {"sweet"}, "크림 없이 부드러운 빵"),
    ("생크림케이크", {"sweet", "cream", "rich", "yearend"}, "생크림을 두른 케이크"),
    ("쌀과자", {"plain"}, "단맛이 적은 바삭한 과자"),
]
_ASK = r"큐레이(?:션|팅)|좋겠|추천|골라|고르고\s*싶|고를|찾고|찾아|보여|준비하|보내|사고\s*싶|사려|뭐가\s*좋|뭐\s*(?:하|사)|좋을까|알려"
_CURATE = re.compile(r"큐레이(?:션|팅)")
_HELP = re.compile(
    r"^(?:안녕\S*\s*)?(?:식품|먹거리|먹을\s*거|음식|장보기)\S{0,2}\s*(?:관련(?:해서|된\s*거|으로)?|관해서?|쪽으로|때문에|고르는\s*거)?\s*"
    r"(?:좀|조금|이것저것|뭐\s*좀)?\s*(?:도와\S*|도움\S*(?:\s*\S+)?|상담\S*(?:\s*\S+)?|물어\S*(?:\s*\S+)?)\s*[.!~?]*$"
)
_EAT = re.compile(
    r"먹(?:을|기\s*(?:좋은|편한|괜찮은)|을\s*만한)\s*(?:거|것|걸|게|음식|식품)|먹거리|(?:식품|음식)\S{0,2}\s*(?:좀\s*)?큐레이"
)
_GIFT = re.compile(r"선물")
_DESSERT = re.compile(r"홈\s*카페|디저트")
_NOT = re.compile(
    r"레시피|만드는|만들|차이|효과|왜|환불|조회|취소|(?<!무)가방|검색은|선물\s*(?:받은|들어온)|\d\s*번|핫한\s*거\s*뭐"
)
_WHO = re.compile(
    r"부모님|어머니|어머님|아버지|아버님|엄마|아빠|시부모님|장인어른|장인|장모님|장모|할머니|할아버지|친구|이웃|선생님|은사님|동료|상사|거래처|고객사|협력사|직원들?|지인|아이|남편|아내|언니|오빠|누나|형|동생"
)
_FIRM = re.compile(r"거래처|고객사|협력사|직원|임직원")

_TRAITS = (  # (성질, 원하는 말, 싫다는 말)
    ("mild", re.compile(r"자극\S{0,3}\s*(?:않|안|없|적|덜)|안\s*매운|맵지\s*않|순한|담백|심심"), None),
    ("single", re.compile(r"혼자|혼밥|1인|일인|나\s*혼자"), None),
    ("hearty", re.compile(r"든든|배부|포만|한\s*끼\s*(?:되|될)"), None),
    ("light", re.compile(r"가볍|가벼운|부담\s*(?:없|적|덜)"), None),
    (
        "rich",
        None,
        re.compile(
            r"느끼\S*\s*(?:(?:거|것|건|걸|쪽)\S{0,2}\s*)?(?:딱\s*)?(?:제외|빼|말고|싫|질색|별로|않|안)|덜\s*느끼|안\s*느끼"
        ),
    ),
    (
        "sweet",
        re.compile(
            r"(?:안\s*(?:달|단)\S*\s*(?:(?:거|것|건|걸)\S{0,2}\s*)?(?:별루|별로|싫))|(?<!덜\s)(?<!안\s)(?:달달|달콤)(?!\S*\s*(?:않|안|말고|빼|싫|별))"
        ),
        re.compile(
            r"덜\s*(?:달|단)|(?<!너무\s)(?:달지\s*않|안\s*(?:달|단)(?!\S*\s*(?:(?:거|것|건|걸)\S{0,2}\s*)?(?:별|싫)))|너무\s*달지\s*않|단\s*(?:거|것|건)\S{0,2}\s*(?:싫|빼|별로|말고)"
        ),
    ),
    (
        "hot",
        re.compile(r"매콤|얼큰|칼칼|매운\s*(?:거|것|걸)\s*(?:좋|로)"),
        re.compile(r"안\s*매운|맵지\s*않|매운\s*(?:거|것|건)\S{0,2}\s*(?:빼|싫|말고|못)"),
    ),
    ("chewy", re.compile(r"쫀득|쫄깃"), None),
)
_SAY = {
    ("mild", 1): "자극적이지 않은 것",
    ("single", 1): "혼자 먹기 좋은 것",
    ("hearty", 1): "든든한 것",
    ("light", 1): "가벼운 것",
    ("rich", 0): "느끼한 것 빼기",
    ("sweet", 1): "달콤한 것",
    ("sweet", 0): "덜 단 것",
    ("hot", 1): "매콤한 것",
    ("hot", 0): "매운 것 빼기",
    ("chewy", 1): "쫀득한 것",
}


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def traits(text: str | None) -> dict:
    """이번 말의 바람 — {'mild': 1, 'rich': 0 …} (1 원함, 0 싫음)."""
    t, out = _t(text), {}
    for key, yes, no in _TRAITS:
        if no and no.search(t):
            out[key] = 0
        elif yes and yes.search(t):
            out[key] = 1
    return out


def _named(t: str) -> bool:
    """콕 집은 식품 이름이 있나 — 있으면 그 이름으로 찾는다."""
    from app.services.chat import group_say, search_gate

    s = re.sub(
        r"선물\s*세트|건강\s*식품|디저트|간식|과자|먹거리|홈\s*카페|(?:생크림|콩고물)\s*범벅|견과류?\s*알러?레?르?지",
        " ",
        t,
    )
    s = re.sub(r"[^,.!?]*?(?:말고|빼고|제외|싫|질색|별루|별로|몰진)\S*", " ", s)
    return bool(group_say.foods(s) or search_gate.new_food(s, None))


# 선물 부탁에서 식품을 가리키지 않는 낱말 — 이것만으로 된 말이어야 종류부터 고르게 한다 ('선물용 사과'·'지역 특산물'은 그 말로 찾는다)
_GIFT_WORD = re.compile(
    rf"(?:{_WHO.pattern})|선물|(?:건강\s*)?식품|먹거리|먹을|음식|세트|명절|추석|설날?|생신|생일|연말|연초|새해|집들이|집에|갈\s*때|가져갈|들고\s*갈|방문|(?:한|두|세|네|\d)\s*분|드실|잡수실|덜\s*(?:단|달)|너무\s*(?:단|달지)|쪽이면|않은|않게|겠어|감사|인사|기념|답례|"
    r"추천|골라|고르|고를|찾|보여|보내|드리|드릴|준비|사고|사려|싶|좋|괜찮|무난|실패|뭐|뭘|무엇|어떤|하나|정도|무조건|쪽|몰진|몰지|"
    r"부탁|알려|주세요|줘|해|할|한|만한|없는|있|거|것|걸|게|건|마|말|좀|용|꾸준|오래|두고|그냥|처음|이번|에게|한테|께|"
    r"으로도|으로|로도|로|을까|까요|까|을|를|은|는|이|가|에|도|요|고|면|다|야|어|아|지"
)


_WON = re.compile(
    r"\d[\d,.]*\s*(?:만|천)?\s*원?\s*(?:에서|~)?\s*\d[\d,.]*\s*(?:만|천)\s*원?대?(?:로|쯤)?|\d[\d,.]*\s*(?:(?:만|천)\s*원?|원)대?(?:\s*(?:이하|이내|미만|안쪽|안|정도|쯤))?(?:으?로)?"
)


def _gift_only(t: str) -> bool:
    return not re.search(r"[가-힣]", _GIFT_WORD.sub("", t))


def start(text: str | None) -> str | None:
    """'help' · 'home' · 'gift' · 'dessert' · None."""
    t = _t(text)
    if not 3 <= len(t) <= 110:
        return None
    if _GIFT.search(t) and re.search(r"집들이", t):
        t = re.sub(r"집들이", " ", t)
    if _HELP.match(t):
        return "help"
    if _NOT.search(t) or re.search(r"\d+\s*(?:명|곳|세트|인분)", t) or _named(t):
        return None
    if (
        _GIFT.search(t)
        and _gift_only(plain := _WON.sub(" ", t))  # '부모님 선물 5만 원대로 추천해줘' — 금액은 예산으로 따로 적힌다
        and not re.search(r"\d", plain)
        and (
            re.search(_ASK, t) or re.search(r"선물\s*(?:식품|용)|선물(?:용)?(?:으로|로)?\S{0,2}\s*(?:무난|괜찮|좋)", t)
        )
    ):
        return "gift"
    if _DESSERT.search(t) and _CURATE.search(t):
        return "dessert"
    if re.search(r"홈\s*카페", t) and re.search(_ASK, t):
        return "dessert"
    if _CURATE.search(t) and (_EAT.search(t) or not re.search(r"간식|반찬|안주|과자|밀키트", t)):
        return "home"
    return None


def _ro(w: str) -> str:
    end = (ord(w[-1]) - 0xAC00) % 28 if "가" <= w[-1] <= "힣" else 0
    return "으로" if end not in (0, 8) else "로"


def _line(name: str, what: str) -> str:
    return f"- **{name}** — {what}"


def _fits(tags: set, want: dict) -> bool:
    return all((k in tags) == bool(v) for k, v in want.items() if k in _KNOWN and not (v == 1 and k == "light"))


_KNOWN = {"mild", "single", "hearty", "light", "rich", "sweet", "hot", "chewy"}


def label(want: dict) -> str:
    return " · ".join(s for (k, v), s in _SAY.items() if want.get(k) == v)


def home_rows(w: dict) -> list[tuple]:
    want = w.get("want") or {}
    rows = [r for r in HOME if (not w.get("part") or r[1] == w["part"]) and _fits(r[2], want)]
    if want.get("light"):
        rows.sort(key=lambda r: "light" not in r[2])
    return rows


def _josa(word: str, a: str, b: str) -> str:
    from app.services.chat.talk_gate import josa

    return josa(word, a, b)


def _ro(word: str) -> str:
    from app.services.chat.meal_talk import ro

    return ro(word)


COMMON = "종류의 흔한 모습이라 상품마다 달라요."


def home(w: dict, n: int = 0) -> tuple[str, list[str], list[str]]:
    want, said = w.get("want") or {}, label(w.get("want") or {})
    if not want and not w.get("part"):
        rows = [next(r for r in HOME if r[0] == x) for x in ("곰탕", "비빔밥", "누룽지", "고구마말랭이")]
        md = "지금은 고르는 **기준**부터 잡아 볼게요. 방향은 크게 두 가지예요.\n\n"
        md += "\n".join(f"- **{p}** — {', '.join(r[0] for r in rows if r[1] == p)} 같은 것" for p in ("한 끼", "간식"))
        if w.get("mine"):
            md += "\n\n유행보다 **입맛**을 먼저 볼게요."
        return md + "\n\n**한 끼와 간식 중 어느 쪽**이 당기세요?", ["한 끼로", "간식으로", "자극적이지 않은 쪽으로"], []
    rows = home_rows(w)
    if not rows:
        return (
            f"**{said}**에 모두 맞는 종류가 제 표에는 없어요. 조건 하나를 빼고 다시 말씀해 주시겠어요?",
            ["한 끼로", "간식으로"],
            [],
        )
    if n or len(rows) > 4:  # 한쪽으로 몰리지 않게 한 끼 둘에 간식 하나 비율로
        meals, snacks = [r for r in rows if r[1] == "한 끼"], [r for r in rows if r[1] == "간식"]
        top = n or 4
        k = min(len(snacks), max(top // 3, top - len(meals)))
        rows = (meals[: top - k] + snacks[:k])[:top]
    head = f"**{said or w['part']}**{_josa(said or w['part'], '을', '를')} 기준으로 "
    md = head + (f"**{len(rows)}가지**를 골랐어요.\n\n" if n else "좁혀 봤어요.\n\n")
    if n and len(rows) < n:
        md = head + f"맞는 것은 **{len(rows)}가지**뿐이에요. 억지로 채우지 않았어요.\n\n"
    md += "\n".join(_line(r[0], f"{r[3]} ({r[1]})") for r in rows)
    md += f"\n\n{COMMON} 인기나 판매량을 보고 고른 것은 아니에요. 하나 고르시면 그 이름으로 상품을 찾아 드릴게요."
    names = [r[0] for r in rows]
    return md, [f"{x} 찾아줘" for x in names[:4]], names


def gift_rows(w: dict) -> list[tuple]:
    want, out = w.get("want") or {}, set(w.get("out") or [])
    rows = [r for r in GIFT if r[0] not in out]
    if want.get("sweet") == 0:
        rows.sort(key=lambda r: "sweet" in r[2])
    if want.get("sweet") == 1:
        rows.sort(key=lambda r: "sweet" not in r[2])
    if w.get("firm") or w.get("look"):
        rows = [r for r in rows if "cold" not in r[2]]
    return rows


def _gift_conds(w: dict, budget: str | None) -> str:
    out = [x for x in (w.get("who"), label(w.get("want") or {}), budget) if x]
    return " · ".join(out)


def gift(w: dict, text: str = "", budget: str | None = None, first: bool = False) -> tuple[str, list[str], list[str]]:
    t, rows, lead = _t(text), gift_rows(w)[:3], []
    who = w.get("who")
    if first:
        lead.append(f"**{who} 선물**을 함께 골라 볼게요." if who else "**선물하기 무난한 종류**부터 볼게요.")
    if re.search(r"건강", t):
        lead.append(
            "건강식품 쪽으로 몰지 않고 볼게요."
            if re.search(r"몰|말고|빼|아니", t)
            else "**몸에 좋다**는 말은 확인할 수 없어 드리지 않아요. 대신 단맛이 적고 두고 드시기 쉬운 쪽으로 볼게요."
        )
    if (w.get("want") or {}).get("sweet") == 0 and re.search(r"달|단", t):
        lead.append(
            "**덜 단 쪽을 먼저** 볼게요."
            + (" 무설탕만 고르지는 않을게요." if re.search(r"무설탕", t) else "")
            + " 실제 단맛은 상품의 당류 표시로 확인하셔야 해요."
        )
    if m := re.search(r"(?:두|세|네|[2-9])\s*분", t):
        w["eat"] = m[0]
        lead.append(f"**{m[0]}**이 함께 드시는 것으로 볼게요.")
    if budget and re.search(r"원", t):
        lead.append(f"**{budget}**{_ro(budget)} 볼게요.")
    if re.search(r"가방|쇼핑백|추가비|포장비", t):
        lead.append(
            "선물가방 값은 상품 정보에 없는 때가 많아요. 추가비가 있으면 **상품값·배송비와 합쳐** 예산 안인지 보셔야 하고, 무료라고 짐작하지 않을게요."
        )
    if re.search(r"싸\s*보이|고급|포장\S*\s*(?:괜찮|예쁜|좋은|으로)", t):
        lead.append(
            "**포장이 어때 보이는지**는 제가 판단하지 못해요. 상품명에 **선물세트**라고 적힌 것부터 찾고, 상품 사진을 함께 봐 주세요."
        )
    if re.search(r"날짜|도착|언제까지|까지\s*받", t):
        lead.append(
            "**도착 날짜는 제가 확인하지 못해요.** 그래서 어떤 상품도 그날 도착한다고 확정해 추천하지 않을게요. 받으실 날짜가 언제인지 알려 주시고, 주문 전에 판매처의 도착 예정일을 확인해 주세요."
        )
        if not first:
            return " ".join(lead), [f"{r[1]} 찾아줘" for r in rows], [r[1] for r in rows]
    md = " ".join(lead)
    if not first and (c := _gift_conds(w, budget)):
        md += f"\n\n지금 조건: {c}"
    names = [r[1] for r in rows]
    if not first and names == w.get("names"):
        md += f"\n\n고를 종류는 그대로예요: {', '.join(f'**{r[0]}**' for r in rows)}."
    else:
        md += "\n\n" + "\n".join(_line(r[0], f"{r[3]}. {r[5]}.") for r in rows)
    md += f"\n\n{COMMON} "
    if w.get("firm"):
        md += "**몇 곳에 보내시는지**와 **한 세트에 얼마 정도**인지 알려 주세요."
    elif not budget:
        md += "**예산은 얼마쯤** 생각하세요? 마음에 드는 종류를 먼저 고르셔도 돼요."
    else:
        md += "하나 고르시면 그 이름으로 상품을 찾아 드릴게요."
    return md.strip(), [f"{r[1]} 찾아줘" for r in rows], [r[1] for r in rows]


def _gift_named(t: str) -> list[tuple]:
    rx = {
        "전통 간식 세트": r"전통\s*(?:간식|과자)|한과",
        "과일 세트": r"과일",
        "참기름·들기름 세트": r"참기름|들기름",
        "김 세트": r"(?<![가-힣])김\s*(?:세트|이|은|과|랑)",
        "차 세트": r"(?<![가-힣])차\s*(?:세트|랑|와|는)",
        "견과 세트": r"견과",
    }
    return [r for r in GIFT if re.search(rx[r[0]], t)]


def gift_compare(rows: list[tuple]) -> tuple[str, list[str], list[str]]:
    md = "선물할 때를 기준으로 **" + "**, **".join(r[0] for r in rows) + "**를 같은 칸으로 견줘 봤어요.\n"
    for r in rows:
        md += f"\n**{r[0]}**\n- 보관: {r[3]}\n- 포장: {r[4]}\n- 실속: {r[5]}\n"
    keep = [r for r in rows if "cold" not in r[2]]
    if len(keep) == 1:
        md += f"\n받는 분의 **보관 부담**을 먼저 보면 **{keep[0][0]}** 쪽이 편해요."
    md += f"\n{COMMON} 어느 쪽이 몸에 더 좋다는 뜻은 아니에요."
    return md, [f"{r[1]} 찾아줘" for r in rows], [r[1] for r in rows]


_NUT = re.compile(r"견과|아몬드|호두|피스타치오|땅콩|캐슈|헤이즐넛")
ALLERGY = re.compile(r"알러지|알레르기|알러르기|앨러지")


def dessert(w: dict, text: str = "", budget: str | None = None) -> tuple[str, list[str], list[str]]:
    t, want = _t(text), w.get("want") or {}
    rows = [r for r in DESSERT if not w.get("names") or r[0] in w["names"]]
    lead = []
    if want.get("sweet") == 1:
        rows = [r for r in rows if "sweet" in r[1]]
    elif want.get("sweet") == 0:
        rows = [r for r in rows if "sweet" not in r[1]] or rows
    if want.get("rich") == 0 or re.search(r"생크림\S*\s*.{0,12}(?:싫|질색|빼|말고|별로)", t):
        rows = [r for r in rows if not r[1] & {"rich", "cream"}]
    if _NUT.search(t) and re.search(r"빼|제외|말고|못\s*먹|안\s*먹|알러|알레", t):
        gone = [r[0] for r in rows if "nut" in r[1]]
        rows = [r for r in rows if "nut" not in r[1]]
        lead.append(
            (
                f"견과가 흔히 들어가는 **{'·'.join(gone)}**{_josa(gone[-1], '은', '는')} 뺐어요."
                if gone
                else "견과가 흔히 들어가는 종류는 없어요."
            )
            + " 남은 종류에도 견과가 들어가거나 같은 시설에서 만든 상품이 있을 수 있어요. 사시기 전에 **알레르기 표시**를 꼭 확인해 주세요."
        )
    if budget and re.search(r"원", t):
        lead.append(f"예산은 **{budget}**{_ro(budget)} 볼게요.")
    if w.get("yearend"):
        rows.sort(key=lambda r: "yearend" not in r[1])
    rows = rows[:4]
    if said := label({k: v for k, v in want.items() if k in ("sweet", "rich")}):
        lead.insert(0, f"**{said}**{_josa(said, '을', '를')} 기준으로 골랐어요.")
    md = " ".join(lead) or "집에서 차와 먹기 좋은 종류예요."
    md += "\n\n" + "\n".join(_line(r[0], r[2]) for r in rows)
    md += f"\n\n{COMMON} 하나 고르시면 그 이름으로 상품을 찾아 드릴게요."
    names = [r[0] for r in rows]
    return md, [f"{x} 찾아줘" for x in names], names


HELP = (
    "네, 이런 것을 도와드려요. 하나만 골라 말씀해 주세요.\n\n"
    "- **먹을 것 고르기** — '혼자 먹기 좋은 거 큐레이션해줘'\n"
    "- **상품 비교하기** — '닭가슴살 3개만 비교해줘'\n"
    "- **선물·단체 준비** — '부모님 선물로 뭐가 좋아?'\n"
    "- **레시피와 재료** — '된장찌개 레시피 알려줘'"
)
HELP_CHIPS = ["집에서 먹기 좋은 거 큐레이션해줘", "부모님 선물로 뭐가 좋아?", "요즘 뜨는 식품"]

_PICK = re.compile(
    r"(?<!\d)(?P<n>[1-5]|한|하나|두|둘|세|셋|네|넷)\s*(?:개|가지|종류)?\s*(?:만|로)?\s*(?:골라|추려|뽑아|정해|추천|보여)|(?:기준|조건)\S{0,3}\s*.{0,6}(?:골라|추려|뽑아|추천|정해)"
)
_N = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4}


def count(text: str | None) -> int:
    m = _PICK.search(_t(text))
    return (_N.get(m["n"]) or int(m["n"])) if m and m["n"] else 3 if m else 0


def begin(kind: str, text: str) -> dict:
    t = _t(text)
    w: dict = {"kind": kind}
    if got := traits(t):
        w["want"] = got
    if kind == "home":
        if re.search(r"입맛|취향", t) and re.search(r"우선|먼저|보다", t):
            w["mine"] = True
        if re.search(r"한\s*끼|식사|끼니", t):
            w["part"] = "한 끼"
        elif re.search(r"간식", t):
            w["part"] = "간식"
    if kind == "gift":
        if m := _WHO.search(t):
            w["who"] = m[0]
        if _FIRM.search(t):
            w["firm"] = True
    if kind == "dessert" and re.search(r"연말|크리스마스|겨울|송년", t):
        w["yearend"] = True
    return w


def follow(text: str | None, w: dict) -> dict | None:
    """넓은 부탁 바로 뒤의 말 — {'w': 새 기억, 'n': 몇 가지, 'rows': 견줄 선물}. 받지 않는 말이면 None."""
    t = _t(text)
    if not 2 <= len(t) <= 110 or re.search(r"레시피|왜|차이", t) or re.search(r"\d+\s*(?:명|곳|세트)", t):
        return None
    if re.search(r"(?:찾아|보여)\s*(?:줘|주세요)", t) and _named(t):
        return None
    kind, got = w["kind"], traits(t)
    new = dict(w, want={**(w.get("want") or {}), **got})
    if kind == "home":
        if re.search(r"원(?![가-힣])|배송", t) or _named(t):
            return None
        part = re.match(r"(?P<p>한\s*끼|식사|간식)(?:으로|로|이요?|요)?\s*[.!]*$", t)
        if part:
            new["part"] = "간식" if part["p"] == "간식" else "한 끼"
        n = count(t)
        return {"w": new, "n": n} if got or part or n else None
    if kind == "gift":
        rows = _gift_named(t)
        if len(rows) >= 2 and re.search(r"비교|견줘|중에|뭐가|어느", t):
            return {"w": new, "rows": rows}
        if rows and re.search(r"빼|제외|말고", t):
            return None  # 빼 달라는 말은 out_say 가 적는다
        if _named(t):
            return None
        if got or re.search(
            r"건강|원(?![가-힣])|원대(?:로요?|에서|면|요|이요|만)?(?![가-힣])|원\s*(?:이하|이내|미만|안쪽|정도|까지|밑)|원으로|포장|가방|날짜|도착|두\s*분|싸\s*보이|고급|무난",
            t,
        ):
            if re.search(r"싸\s*보이|고급|포장", t):
                new["look"] = True
            return {"w": new, "n": 0}
        return None
    if kind == "dessert":
        if ALLERGY.search(t) or got or _NUT.search(t) and re.search(r"빼|제외", t) or re.search(r"원(?![가-힣])", t):
            return {"w": new, "n": 0}
    return None
