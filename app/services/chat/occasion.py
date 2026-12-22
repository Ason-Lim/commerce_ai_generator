"""음식 이름이 없는 첫 마디 — 좋은 날 · 크리스마스 · 명절 · 혼밥 · '아무거나' · '한 끼' (2026-12-22, 세 묶음 측정에서 가장 많이 놓친 것).

무엇이 잘못됐나: '오늘 좋은 일 있었어. 맛있는 걸로 기분 내고 싶다'에 '찾으시는 식품 이름을 알려 주세요'라고 되묻거나,
'기분'·'상차림'·'몰라'를 상품으로 찾았다. 손님은 아직 이름을 모르는 것이 정상이다.

원칙
- 방향이 서로 다른 것을 많아야 셋 보여 주고, 묻는 것은 하나만. '묻지 말고'라고 하면 묻지 않는다.
- 함께 말한 인원 · 도구 · 예산 · 피할 것 · 직접/사기를 state['occ']에 기억하고, 바로 뒤의 말로 고친다.
- 표는 사람이 정리한 흔한 음식이다. 인기·효능·조리 시간은 말하지 않는다. 술은 권하지 않는다. 도착일은 확인하지 못한다고 말한다.
- 음식 이름을 콕 집으면('크리스마스 케이크 추천해줘') 받지 않는다 — 그 이름으로 찾는다. AI 호출·상품 검색 없음.
"""

from __future__ import annotations

import re

# 이름 · 방향 · 차리는 법(직접/간편/사기) · 꼭 있어야 할 도구(하나면 됨) · 성격 · 설명
#   성격: soup warm cold rice noodle rich(간이나 국물이 진한 편) light greasy seafood hot sweet kid
FOODS: dict[str, tuple] = {
    "소고기 스테이크": ("고기 한 접시", "직접", ["팬"], {"warm", "rich"}, "팬에 구워 바로 차리는 메인"),
    "파스타": ("면 요리", "직접", ["냄비"], {"warm", "noodle", "kid"}, "면을 삶아 소스에 버무리는 한 접시"),
    "밀푀유나베": ("같이 먹는 국물", "간편", ["냄비"], {"warm", "soup", "kid"}, "배추와 고기를 겹쳐 끓이는 전골. 밀키트로도 팔아요"),
    "순살치킨": ("데워서 차리기", "간편", ["에어프라이어", "팬"], {"warm", "greasy", "kid"}, "냉동 제품을 데우거나 가게에서 사 오는 쪽"),
    "케이크": ("사서 바로", "사기", [], {"sweet", "kid"}, "준비 없이 분위기를 내는 디저트"),
    "떡국": ("직접 끓이는 국", "직접", ["냄비"], {"warm", "soup", "kid"}, "떡국떡과 육수로 끓이는 설 음식"),
    "송편": ("사서 바로", "사기", [], {"sweet", "kid"}, "추석에 나눠 먹는 떡"),
    "모둠전": ("사서 데우는 전", "사기", ["팬", "에어프라이어"], {"warm", "greasy", "seafood", "kid"}, "여러 전을 한 번에 담은 완제품"),
    "동그랑땡": ("사서 데우는 전", "사기", ["팬", "에어프라이어"], {"warm", "greasy", "kid"}, "고기로 빚은 전. 해물이 없는지는 원재료 확인"),
    "잡채": ("데워서 차리기", "간편", ["팬", "전자레인지"], {"warm", "noodle", "kid"}, "밀키트나 완제품으로도 차리는 상차림 음식"),
    "갈비찜": ("고기 한 접시", "직접", ["냄비"], {"warm", "rich", "kid"}, "양념에 졸이는 메인. 손이 많이 가는 편"),
    "사골곰탕": ("데워서 차리는 국", "간편", ["냄비", "전자레인지"], {"warm", "soup", "rich"}, "데우는 제품으로 국을 대신하는 쪽"),
    "한과": ("사서 바로", "사기", [], {"sweet"}, "그대로 내는 다과"),
    "국밥": ("국물", "간편", ["냄비", "전자레인지"], {"warm", "soup", "rice", "rich"}, "데워 먹는 제품이 많은 따뜻한 한 그릇"),
    "덮밥": ("밥", "둘다", ["전자레인지", "팬"], {"warm", "rice", "rich"}, "밥에 소스와 건더기를 얹는 한 그릇"),
    "볶음밥": ("밥", "둘다", ["팬", "전자레인지"], {"warm", "rice"}, "밥과 재료를 팬에 볶는 한 그릇. 냉동 제품도 있어요"),
    "비빔밥": ("밥", "직접", [], {"rice"}, "밥에 나물과 양념장을 비비는 한 그릇"),
    "볶음우동": ("면", "둘다", ["팬"], {"warm", "noodle", "rich"}, "국물 없이 팬에 볶는 면"),
    "간장비빔국수": ("면", "직접", ["냄비"], {"noodle"}, "국수를 삶아 간장 양념에 비비는 면"),
    "우동": ("면", "간편", ["냄비"], {"warm", "soup", "noodle"}, "국물이 있는 면"),
    "죽": ("부드러운 한 그릇", "간편", ["전자레인지", "냄비"], {"warm", "light", "soft"}, "데워 먹는 부드러운 한 그릇"),
    "샐러드": ("차가운 한 끼", "사기", [], {"cold", "light"}, "그대로 먹는 가벼운 한 끼"),
    "약과": ("바로 먹는 간식", "사기", [], {"sweet"}, "그대로 먹는 달콤한 간식"),
    "김부각": ("바로 먹는 간식", "사기", [], {"crispy"}, "그대로 먹는 바삭한 간식"),
}  # fmt: skip
SETS = {
    "good": ["소고기 스테이크", "밀푀유나베", "케이크", "파스타", "순살치킨"],
    "christmas": ["소고기 스테이크", "순살치킨", "케이크", "파스타", "밀푀유나베"],
    "holiday": ["갈비찜", "모둠전", "한과", "동그랑땡", "잡채", "사골곰탕"],
    "alone": ["국밥", "덮밥", "우동", "죽", "샐러드", "볶음밥"],
    "meal": ["국밥", "덮밥", "우동", "볶음밥", "죽", "비빔밥", "샐러드", "볶음우동", "간장비빔국수"],
    "any": ["국밥", "덮밥", "약과", "우동", "김부각", "샐러드"],
}
# 메인마다 어울리게 두는 곁들임 — 흔한 짝일 뿐 정답은 아니다
SIDES = {
    "소고기 스테이크": ["구운 채소", "감자"],
    "파스타": ["샐러드", "마늘빵"],
    "밀푀유나베": ["칼국수 사리", "겉절이"],
    "순살치킨": ["양배추 샐러드", "피클"],
    "갈비찜": ["나물", "김치"],
    "떡국": ["전", "김치"],
}
_HOLIDAY = re.compile(r"명절|차례상|제사상|한가위|추석|(?<![가-힣])설(?:날|이야|이에요|이라|에|은|\s|음식)")
_WORDS = (
    ("christmas", re.compile(r"크리스마스|성탄")),
    ("holiday", _HOLIDAY),
    (
        "good",
        re.compile(
            r"기분\S{0,2}\s*(?:\S+\s+)?좋(?:은\s*날|아|은데|다)|좋은\s*일|승진|합격|취직|기념일|기분\s*(?:좀\s*)?내|축하\S{0,3}\s*(?:상|음식|메뉴|파티|할)|(?:홈\s*)?파티"
        ),
    ),
    ("alone", re.compile(r"혼밥")),
    (
        "any",
        re.compile(
            r"(?:몰라|모르겠)\S{0,3}\s*.{0,10}맛있|방향\S{0,2}\s*(?:다른|다르게)\s*(?:거|것|걸)|(?:서로\s*)?다른\s*방향"
        ),
    ),
    ("meal", re.compile(r"^(?:그냥\s*|음\s*)?(?:오늘\s*)?한\s*끼(?:로|만)?\s*[.,!]")),
)
_NOT = re.compile(
    r"선물|레시피|만드는\s*(?:법|방법)|왜|뜨는|핫한|유행|급상승|차이|뉴스|효과|칼로리|환불|주문|배송\s*(?:조회|언제)|꾸준|전통|좋아지|우울|힘들어서|스트레스"
)
_ASKS = re.compile(
    r"추천|뭐|뭘|무엇|무슨|좋을까|없을까|없나|없냐|정하|준비|차리|차릴|먹고\s*싶|내고\s*싶|만한|골라|고르고|고를|보여|찾|개만|좋겠|했으면|별로|쪽"
)
_NAMED = re.compile(r"케이크|쿠키|과자|음료|와인|초콜릿|빵|떡(?!하)|고기|과일")
NAME = {
    "good": "좋은 날",
    "christmas": "크리스마스",
    "holiday": "명절",
    "alone": "혼자 먹는 끼니",
    "meal": "한 끼",
    "any": "한 끼나 간식",
}


def _t(text: str) -> str:
    return " ".join((text or "").split())


def start(text: str) -> str | None:
    """음식 이름 없이 상황만 말한 첫 마디의 종류. 이름이 있거나 다른 부탁이면 None."""
    from app.services.chat import search_gate

    t = _t(text)
    if not 4 <= len(t) <= 120 or _NOT.search(t):
        return None
    kind = next((k for k, rx in _WORDS if rx.search(t)), None)
    if kind is None or not (_ASKS.search(t) or kind == "holiday" and facts(t).get("roles")):
        return None
    if _NAMED.search(t) or any(n in t for n in FOODS if len(n) > 1) or search_gate.new_food(t, None):
        return None
    return kind


_HOT = re.compile(r"핫한|뜨는|유행|급상승|트렌드")


def with_hot(text: str) -> str | None:
    """'크리스마스에 먹기 좋은 거랑 요즘 핫한 거 둘 다 궁금해' — 두 가지를 함께 물은 말이면 상황의 종류."""
    t = _t(text)
    if len(t) > 90 or not _HOT.search(t) or not re.search(r"둘\s*다|(?:거|것|음식|메뉴)\s*(?:이랑|랑|하고|과|와)", t):
        return None
    return next((k for k, rx in _WORDS[:3] if rx.search(t)), None)


_KO = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3}
_ROLE = re.compile(
    r"(?<![가-힣])(?P<w>전|국|고기|나물|떡|메인|곁들임|디저트|후식|반찬|잡채)(?:은|는|만)?\s*(?P<h>사고|사서|사려|살래|살\s*거|사올|직접|만들|끓이)"
)
_WINE = re.compile(r"(?:와인|술|맥주|샴페인)\S{0,2}\s*(?:은|는)?\s*(?:안|빼|없|못|말고|싫)")
_NEGA = r"\S{0,3}\s*(?:(?:거|것|건|걸|음식|종류)\S{0,2}\s*)?(?:안|빼|말고|싫|별로|못|제외|부담)"


_MEAT = ["소고기 스테이크", "밀푀유나베", "갈비찜", "동그랑땡", "순살치킨"]
_NO_FOOD = r"\S{0,2}\s*(?:다\s*|좀\s*)?(?:싫|빼|말고|못\s*먹|안\s*먹|별로|제외)"


def dropped(t: str) -> list[str]:
    """'케이크는 빼줘' · '치킨 말고 다른 거' · '고기는 싫어' — 보여 준 메뉴에서 뺄 이름."""
    if re.search(r"(?:빼|버리|지우|제외하)지\s*(?:마|말)", t):
        return []
    out = [n for n in FOODS if re.search(rf"(?<![가-힣])(?:{re.escape(n)}|{re.escape(n.replace('소고기 ', '').replace('순살', ''))}){_NO_FOOD}", t)]
    if re.search(rf"(?<![가-힣])(?:고기|육류){_NO_FOOD}", t):
        out += [x for x in _MEAT if x not in out]
    return out


def facts(text: str) -> dict:
    """이 말에서 읽은 것만 — 말하지 않은 것은 채우지 않는다."""
    from app.services.chat import meal_talk

    t = _t(text)
    f = meal_talk.facts(re.sub(r"불\s*쓰는\s*(?:것|거|일|건|게)\S{0,2}\s*.{0,10}(?:간단|적|줄|짧|최소|덜)\S*", " ", t))      # 쓸 도구가 아니다
    out: dict = {k: f[k] for k in ("people", "tools", "no_tools", "have", "amount") if f.get(k)}
    if won := meal_talk._money(meal_talk._t(t)):
        out["money"] = won
    if re.search(r"(?<![가-힣])설(?:날|이야|이에요|이라|에|은|\s|음식)", t) and not re.search(r"추석", t):
        out["which"] = "설"
    elif re.search(r"추석|한가위", t) and not re.search(r"설날", t):
        out["which"] = "추석"
    if roles := {m["w"]: "직접" if re.match(r"직접|만들|끓이", m["h"]) else "사기" for m in _ROLE.finditer(t)}:
        out["roles"] = roles
    if m := re.search(
        r"메인\S{0,2}\s*(?P<n>하나|한|둘|두|셋|세|\d)\S{0,2}\s*(?:개|가지)?\S{0,2}\s*(?P<no>부담|많|힘들)?", t
    ):
        n = _KO.get(m["n"]) or int(m["n"])
        out["mains"] = max(1, n - 1) if m["no"] else n
    if m := re.search(r"곁들임\S{0,2}\s*(?P<n>하나|한|둘|두|셋|세|\d)", t):
        out["sides"] = _KO.get(m["n"]) or int(m["n"])
    avoid = [k for k, rx in (("seafood", r"해물|해산물|생선|새우"), ("greasy", r"느끼|기름진"), ("hot", r"매운|매콤"), ("sweet", r"단|달달한"), ("soup", r"국물")) if re.search(rf"(?<![가-힣])(?:{rx}){_NEGA}", t)]  # fmt: skip
    if "soup" not in avoid and re.search(r"국물\S{0,2}\s*(?:없는|없이|없었)", t):
        avoid.append("soup")
    if "hot" not in avoid and re.search(r"안\s*(?:매운|맵|매콤)|맵지\s*않", t):
        avoid.append("hot")
    if no := dropped(t):
        out["drop"] = no
    if avoid or re.search(r"느끼하지\s*않|안\s*느끼", t):
        out["avoid"] = avoid or ["greasy"]
    if _WINE.search(t):
        out["no_wine"] = True
    want = [k for k, rx in (("warm", r"따뜻|뜨끈|따끈"), ("rich", r"진한|진하|든든"), ("light", r"가벼|많이\s*먹고\s*싶지\S{0,2}\s*않|조금만|적게"), ("cold", r"시원|차가운")) if re.search(rx, t)]  # fmt: skip
    if want:
        out["want"] = want
    if m := re.search(r"(?P<no>밥|면|국물)\s*(?:은|는)?\s*말고\s*(?P<yes>밥|면|국물)", t):
        out["base"], out["no_base"] = m["yes"], m["no"]
    elif m := re.search(r"(?<![가-힣])(?P<yes>밥|면|국물)\s*(?:메뉴\s*)?(?:쪽|위주|종류)", t):
        out["base"] = m["yes"]
    if re.search(r"완제품|밀키트|간편|기운\S{0,2}\s*(?:은|도)?\s*(?:별로|없)|귀찮|(?:준비|만들|차리)\S*\s*(?:너무\s*|좀\s*)?(?:힘들|싫|번거)", t):  # fmt: skip
        out["easy"] = True
    elif re.search(r"(?:사서|사다가?)\s*(?:차리|차릴|먹|하자|할게|할래|준비)|사\s*(?:먹을|올)\s*(?:래|게|거)|사는\s*(?:쪽|걸로|게)", t) and not out.get("roles"):
        out["easy"] = True      # '직접 만드실까요, 사서 차리실까요?'에 답한 말
    elif re.search(r"직접\s*(?:할지|만들지|하지).{0,6}(?:살지|사)", t):
        out["how_open"] = True
    elif re.search(r"직접\s*(?:만들|할|요리|해)", t) and not out.get("roles"):
        out["how"] = "직접"
    if re.search(r"묻지\s*(?:말|마)|질문\S{0,2}\s*(?:말|하지|그만)", t):
        out["no_ask"] = True
    if re.search(r"아이|애들|어린이", t):
        out["kid"] = True
    if m := re.search(
        r"(?P<d>\d{1,2}\s*월\s*\d{1,2}\s*일|크리스마스|이브|전날|오늘|내일|모레)\S{0,2}\s*까지\s*(?:\S+\s*)?(?:받|와야|도착|필요|배송)",
        t,
    ):
        out["deadline"] = m["d"]
    if re.search(r"알레르기\S{0,2}\s*(?:아니|아냐)|알레르기\S*\s*(?:는|은)\s*없", t):
        out["not_allergy"] = True
    return out


_STUFF = r"버터|식용유|기름|올리브유|간장|소금|설탕|고추장|된장|우유|치즈|달걀|계란|양파|김치|마늘|밀가루|소스"
_NOT_NO = re.compile(
    r"(?P<w>[가-힣]{2,8}?)(?:까지|도|가|이|을|를)?\s*(?:다\s*)?싫다는\s*(?:말|뜻|얘기)\S{0,2}\s*(?:아니|아냐)"
)


def _pantry(t: str) -> dict | None:
    """있는 재료와 없는 재료를 따로 — 하나가 없다는 말을 비슷한 것까지 싫다는 말로 넓히지 않는다."""
    if re.search(r"추천|찾아|비교", t):
        return None
    lack = re.findall(rf"(?<![가-힣])({_STUFF})\S{{0,2}}\s*(?:없|떨어졌)", t)
    have = re.findall(rf"(?<![가-힣])({_STUFF})\S{{0,2}}\s*(?:있|남았)", t)
    if not lack and not have:
        return None
    ok = m["w"] if (m := _NOT_NO.search(t)) else None
    return {"lack": lack, "pantry": have, "ok": ok}


def follow(text: str, occ: dict) -> dict | None:
    """상황 이야기 바로 뒤의 말 — {'kind': 'facts'|'back'|'sides'|'split'|'deadline', …}. 다른 부탁이면 None."""
    from app.services.chat import search_gate

    t = _t(text)
    if not t or len(t) > 120 or _NOT.search(re.sub(r"배송\S*", " ", t)):
        return None
    if re.search(r"(?:비용|돈|재료|살\s*것|할\s*것)\S{0,2}\s*.{0,14}(?:나눠|따로|구분)", t) and (
        occ.get("roles") or facts(t).get("roles")
    ):
        return {"kind": "split"}
    if re.search(r"메인\S{0,2}\s*.{0,10}(?:바뀌|바꾸|다르|달라).{0,10}곁들임|곁들임\S{0,2}\s*.{0,10}(?:달라|바뀌)", t):
        return {"kind": "sides"}
    if dropped(t) and not re.search(r"비교|견줘|얼마|가격", t):
        return {"kind": "facts", "got": facts(t)}
    names = [n for n in FOODS if n in t]
    if names and re.search(
        r"(?:지우지|빼지|버리지)\s*(?:마|말)|남겨|그대로\s*(?:둬|두)", t
    ):  # '면 쪽으로 보되 볶음밥 후보는 지우지 마'
        return {"kind": "facts", "got": {**facts(re.sub("|".join(names), " ", t)), "keep": names}}
    if pantry := _pantry(t):  # '버터 없어. 식용유는 있고. 크림소스까지 싫다는 말은 아니야'
        return {"kind": "pantry", "got": pantry}
    if re.search(r"아까|앞에서|처음", t) and re.search(r"돌아|다시", t):
        base = next((w for w in ("국물", "밥", "면") if re.search(rf"(?<![가-힣]){w}", t)), None)
        if base:
            return {"kind": "back_ask" if re.search(r"수\s*있|돼\?|될까", t) else "back", "base": base}
    if search_gate.new_food(t, None) or re.search(r"찾아\s*(?:줘|주|봐)|비교|견줘|얼마|가격", t):
        return None
    got = facts(t)
    if occ.get("kind") == "any" and re.search(r"한\s*끼|식사|밥\s*쪽|든든", t):
        got["to"] = "meal"
    if got.get("deadline"):
        return {"kind": "deadline", "got": got}
    return {"kind": "facts", "got": got} if set(got) - {"not_allergy", "have", "amount"} else None


def merge(occ: dict, got: dict) -> dict:
    """앞서 기억한 것에 더한다 — 나중에 한 말이 이긴다."""
    o = dict(occ)
    for k, other in (("tools", "no_tools"), ("no_tools", "tools")):
        if got.get(k):
            o[k] = list(dict.fromkeys([*(o.get(k) or []), *got[k]]))
            o[other] = [x for x in o.get(other) or [] if x not in got[k]]
    for k in ("avoid", "want", "keep", "lack", "pantry", "drop"):
        if got.get(k):
            o[k] = list(dict.fromkeys([*(o.get(k) or []), *got[k]]))
    if got.get("roles"):
        o["roles"] = {**(o.get("roles") or {}), **got["roles"]}
    if got.get("base"):
        o["base"], o["no_base"] = got["base"], got.get("no_base")
    if got.get("to"):
        o["kind"] = got["to"]
    for k in ("people", "money", "which", "mains", "sides", "no_wine", "easy", "how", "how_open", "no_ask", "kid", "deadline"):  # fmt: skip
        if k in got:
            o[k] = got[k]
    if got.get("easy"):
        o.pop("how", None)
    elif got.get("how"):
        o.pop("easy", None)
    return o


_BASE = {"밥": "rice", "면": "noodle", "국물": "soup"}
_AVOID = {"seafood": "해물", "greasy": "느끼한 것", "hot": "매운 것", "sweet": "단것", "soup": "국물"}
_WANT = {"warm": "따뜻하게", "rich": "진하고 든든하게", "light": "양은 가볍게", "cold": "시원하게"}


def _ok(name: str, o: dict) -> bool:
    _way, how, tools, tags, _w = FOODS[name]
    no = set(o.get("no_tools") or [])
    if "불" in no:
        no |= {"팬", "냄비"}
    if tools and all(x in no for x in tools):
        return False
    if name in (o.get("drop") or []):
        return False
    if set(o.get("avoid") or []) & tags or o.get("no_base") and _BASE[o["no_base"]] in tags:
        return False
    if o.get("base") and _BASE[o["base"]] not in tags:
        return False
    if o.get("easy") and how == "직접" or o.get("how") == "직접" and how not in ("직접", "둘다"):
        return False
    want = set(o.get("want") or [])
    if "warm" in want and "warm" not in tags or "cold" in want and "cold" not in tags:
        return False
    return not (o.get("kid") and "kid" not in tags)


def rows(o: dict, n: int = 3) -> list[str]:
    """방향이 서로 다른 것 — 같은 방향은 남는 자리가 있을 때만."""
    names = list(SETS[o["kind"]])
    if o["kind"] == "holiday":
        names = ["떡국", *names] if o.get("which") == "설" else ["송편", *names] if o.get("which") == "추석" else names
    if roles := o.get("roles"):  # 나눠서 정한 것이 있으면 그 자리만 — 전은 사고 국은 직접
        put = {"전": ["모둠전", "동그랑땡"], "국": ["떡국"] if o.get("which") == "설" else ["사골곰탕"], "고기": ["갈비찜"], "떡": ["송편"], "잡채": ["잡채"]}  # fmt: skip
        picked = [next((x for x in put[w] if _ok(x, o)), None) for w in roles if w in put]
        if any(picked):
            return [x for x in picked if x][:n]
    fits = [x for x in names if _ok(x, o)]
    want = set(o.get("want") or [])
    fits.sort(key=lambda x: -len(want & FOODS[x][3]))
    out, used = [], set()
    for x in fits:
        if FOODS[x][0] not in used:
            out.append(x)
            used.add(FOODS[x][0])
    out = (out + [x for x in fits if x not in out])[:n] if o.get("base") else out[:n]
    return out + [x for x in o.get("keep") or [] if x not in out]


def lines(o: dict) -> list[str]:
    out = []
    if o.get("which"):
        out.append(o["which"])
    if o.get("people"):
        out.append(f"{o['people']}명")
    if o.get("money"):
        out.append(f"예산 {o['money']}" + (" (모두 합쳐)" if (o.get("people") or 0) > 1 else ""))
    if o.get("tools"):
        out.append("쓸 도구: " + "·".join(o["tools"]))
    if o.get("no_tools"):
        out.append("없는 도구: " + "·".join(o["no_tools"]))
    if o.get("mains"):
        out.append(f"메인 {o['mains']}가지" + (f" + 곁들임 {o['sides']}가지" if o.get("sides") else ""))
    if o.get("roles"):
        out += [f"{w} {'직접 하기' if h == '직접' else '사기'}" for w, h in o["roles"].items()]
    if o.get("base"):
        out.append(f"{o['base']} 쪽" + (f" ({o['no_base']} 말고)" if o.get("no_base") else ""))
    out += [_WANT[w] for w in o.get("want") or []]
    if o.get("avoid"):
        out.append("빼기: " + "·".join(_AVOID[a] for a in o["avoid"]))
    if o.get("drop"):
        meat = all(x in o["drop"] for x in _MEAT)
        out.append("안 볼 메뉴: " + "·".join([*(["고기 메뉴"] if meat else []), *(x for x in o["drop"] if not (meat and x in _MEAT))]))
    if o.get("keep"):
        out.append("남겨 둔 후보: " + "·".join(o["keep"]))
    if o.get("lack"):
        out.append("없는 재료: " + "·".join(o["lack"]))
    if o.get("pantry"):
        out.append("있는 재료: " + "·".join(o["pantry"]))
    if o.get("no_wine"):
        out.append("술 없이")
    if o.get("easy"):
        out.append("준비 적게")
    elif o.get("how"):
        out.append("직접 만들기")
    if o.get("kid"):
        out.append("아이도 함께")
    if o.get("deadline"):
        out.append(f"{o['deadline']}까지 받기")
    return out


OPEN_MD = {
    "good": "기분 내기 좋게 방향이 다른 것으로 나눠 봤어요.",
    "christmas": "크리스마스 상은 **준비가 얼마나 드는지**로 나눠 보면 고르기 쉬워요.",
    "holiday": "명절 상은 **직접 할 것과 사서 낼 것**을 나누면 한결 수월해요.",
    "alone": "혼자 한 끼로 먹기 좋은 쪽을 방향이 다르게 골라 봤어요.",
    "meal": "말씀하신 느낌에 맞춰 방향이 다른 한 끼를 골라 봤어요.",
    "any": "이름을 모르셔도 괜찮아요. 방향이 다른 것으로 나눠 볼게요.",
}


def ask(o: dict) -> str | None:
    """빠진 것 하나만."""
    if o.get("no_ask"):
        return None
    if o["kind"] == "holiday" and not o.get("which"):
        return "**설과 추석 중 어느 쪽**을 준비하세요?"
    if o["kind"] in ("holiday", "christmas") and not o.get("people"):
        return "**몇 분**이 드시나요?"
    if o["kind"] in ("good", "christmas") and not (o.get("easy") or o.get("how") or o.get("tools")):
        return "**직접 만드실까요, 사서 차리실까요?**"
    if o["kind"] == "any":
        return "**든든한 한 끼와 간식 중** 어느 쪽이 당기세요?"
    if o["kind"] in ("alone", "meal") and not o.get("base"):
        return f"**{'밥과 면' if 'soup' in (o.get('avoid') or []) else '밥, 면, 국물'} 중** 당기는 쪽이 있으세요?"
    return "하나 고르시면 그 이름으로 상품을 찾아 드릴게요."


_CHEER = re.compile(r"승진|합격|취직|좋은\s*일|기념일|축하")


def answer(
    o: dict, changed: bool = False, not_allergy: bool = False, said: str = ""
) -> tuple[str, list[str], list[str]]:
    names = rows(o)
    cond = lines(o)
    md = "네, 기억해 둘게요." if changed else OPEN_MD[o["kind"]]
    if not changed and _CHEER.search(said):
        md = "축하드려요! " + md
    if not_allergy:
        md += " 알레르기가 아니라 **입맛**으로만 적어 둘게요."
    if cond:
        md += f"\n지금 기억한 조건: {' · '.join(cond)}"
    if names:
        md += "\n\n" + "\n".join(
            f"- **{x}** ({FOODS[x][0]}) — {FOODS[x][4]}"
            + (f" · 곁들임: {' · '.join(SIDES[x][: o['sides']])}" if o.get("sides") and x in SIDES else "")
            for x in names
        )
        if o.get("mains") == 1:
            md += "\n\n이 가운데 **메인은 하나만** 고르시면 돼요."
    else:
        md += "\n\n말씀하신 조건을 모두 지키는 것을 제 목록에서 찾지 못했어요. 조건 하나를 바꿔 말씀해 주시면 다시 볼게요."
    if "seafood" in (o.get("avoid") or []):
        md += "\n\n해물이 들었는지는 이름만으로 알 수 없어요. 고르실 때 원재료를 확인해 주세요."
    if o.get("money"):
        md += "\n\n예산에 맞는지는 아직 상품을 찾아보지 않아 확인하지 못했어요."
    if q := ask(o):
        md += "\n\n" + q
    return md, [f"{x} 찾아줘" for x in names], names


def sides_md(o: dict) -> tuple[str, list[str]]:
    names = [x for x in [*rows(o, 5), "소고기 스테이크", "파스타", "밀푀유나베"] if x in SIDES and _ok(x, o)]
    names = list(dict.fromkeys(names))[:3]
    md = "메인에 따라 곁들임도 이렇게 달라져요. 흔한 짝일 뿐이라 바꾸셔도 괜찮아요.\n"
    md += "\n".join(f"- **{x}** ({FOODS[x][1]}) — {' · '.join(SIDES[x])}" for x in names)
    if cond := lines(o):
        md += f"\n\n기억한 조건은 그대로예요: {' · '.join(cond)}"
    return md, [f"{x} 찾아줘" for x in names]


# 직접 할 때 흔히 필요한 재료 — 분량은 말하지 않는다
_NEED = {
    "국": ("떡국", ["떡국떡", "소고기나 사골 육수", "달걀", "대파"]),
    "고기": ("갈비찜", ["갈비", "간장 양념", "무·당근"]),
}


def split_md(o: dict) -> tuple[str, list[str]]:
    """직접 할 것의 재료와 사서 낼 것을 나눈다 — 값은 찾기 전이라 비워 두고 그렇게 말한다."""
    make = [w for w, h in (o.get("roles") or {}).items() if h == "직접"]
    buy = [w for w, h in (o.get("roles") or {}).items() if h == "사기"]
    md, chips = "직접 하실 것과 사실 것을 나눠 적었어요.\n", []
    for w in make:
        dish, need = _NEED.get(w, (w, []))
        md += f"\n- **직접: {w}** — " + (
            f"{dish}이라면 {' · '.join(need)}. 집에 있는 재료를 말씀해 주시면 살 것에서 뺄게요."
            if need
            else "어떤 요리인지 알려 주시면 재료를 적어 드릴게요."
        )
        if need:
            chips.append(f"{dish} 재료 알려줘")
    for w in buy:
        name = "모둠전" if w == "전" else w
        md += f"\n- **사기: {w}** — 상품을 찾으면 값과 배송비를 나눠 적어 드릴게요."
        chips.append(f"{name} 찾아줘")
    money = f"**{o['money']}**" if o.get("money") else "**미정**"
    return md + f"\n\n아직 상품을 찾지 않아 금액은 비워 뒀어요. 예산은 {money}으로 둘게요.", chips


def pantry_md(o: dict, got: dict) -> str:
    said = [f"**{'·'.join(got[k])}** {w}" for k, w in (("lack", "없음"), ("pantry", "있음")) if got.get(k)]
    md = f"네, {', '.join(said)}으로 따로 적어 둘게요."
    if got.get("ok"):
        md += f" **{got['ok']}**는 싫다는 말씀이 아닌 걸로 볼게요. 빼지 않아요."
    return (
        md
        + f"\n기억한 조건: {' · '.join(lines(o))}"
        + (f"\n\n보던 메뉴는 그대로예요: {' · '.join(o['shown'])}" if o.get("shown") else "")
    )


def deadline_md(o: dict) -> str:
    return (
        f"**{o['deadline']}까지** 받으셔야 하는 걸로 기억할게요. 도착 예정일은 제가 확인하지 못해서, 지금은 **확정이라고 말씀드릴 상품이 없어요.** "
        "빠른 배송 표시만으로 도착을 단정하지 않을게요. 판매처의 도착 예정일이 그 날짜 안으로 나오는 것만 최종으로 고르세요."
    )
