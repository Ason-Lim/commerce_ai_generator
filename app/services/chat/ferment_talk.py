"""빵 발효에 대해 묻는 말 — 온도 · 냉장 발효 · 이스트 · 천연 발효종 · 신맛 · 버릴 때 (2026-12-26 사용자가 준 발효 자료).

나눈 일
- 사실은 DB 표 food_report(원본 data/food_reports/fermentation/)에만 있다. 여기는 말을 읽고 답을 고른다 (services/food_report.py).
- 무엇을 묻는지 가르는 정규식도 자료의 topics 에 있다. 위에 적힌 물음이 먼저라, 버릴 때와 안전이 맨 앞이다.
- AI 호출과 상품 검색은 없다. '이스트 추천해줘'처럼 사려는 말, 레시피, 건강·알레르기 이야기는 받지 않는다.
- 빵이 아닌 발효(김치·장·술·요거트)와 부풀리지 않는 반죽(부침개·쿠키·수제비)도 받지 않는다.
"""

from __future__ import annotations

import re

from app.services import food_report
from app.services.chat import mushroom_talk as _mt

TOPIC = STAGE = "fermentation"
MOST = 90

_YEAST = re.compile(
    r"(?<![가-힣])이스트|드라이\s*이스트|(?<!맥주)(?<!맥주\s)효모(?!\s*(?:추출|엑기스|단백|환|가루|정(?![가-힣])))"
)
_BREAD = re.compile(
    r"빵|바게트|치아바타|포카치아|베이글|캄파뉴|깜빠뉴|브리오슈|사워\s*도우|피자\s*(?:도우|반죽)|제빵|베이킹"
)
_FERMENT = re.compile(r"발효|부풀|반죽|도우|유산균|젖산|초산")
_ALONE = re.compile(
    r"반죽|(?:1차|2차|일차|이차|오븐)\s*발효|과\s*발효|젖산.{0,8}초산|초산.{0,8}젖산"
)  # 빵이라는 말이 없어도 빵 이야기
_OTHER = re.compile(
    r"김치|깍두기|동치미|된장|간장|고추장|청국장|쌈장|메주|식초(?!\s*(?:같|냄새|향|맛))|막걸리|맥주|와인|(?<![가-힣])술(?!\s*냄새)|요거트|요구르트|치즈|콤부차|누룩"
    r"|젓갈|액젓|식혜|매실|커피|녹차|홍차|템페|낫토|피클|사료|비료|화장품"
    r"|수제비|칼국수|국수|파스타|부침|튀김|(?<![가-힣])전\s*반죽|쿠키|파이|타르트|만두|머핀|케이크|케잌|핫케익|붕어빵|와플|스콘|떡"
)
_RECIPE = re.compile(r"레시피|인분|밀키트|키트|믹스")
_REPORT = re.compile(r"배송|환불|교환|신고|택배|받았|주문")
_HEALTH = re.compile(r"글루텐|알레르기|알러지|소화|속이|질염|변비|장\s*건강|프로바이오")
_NO_YEAST = re.compile(r"(?:이스트|효모)\S{0,2}\s*(?:없는|안\s*(?:들|넣)|무첨가|프리)\S*\s*(?:\S+\s*)?빵|무\s*발효")
_ASK = re.compile(
    r"\?|법|어떻게|얼마|며칠|언제|몇|왜|뭐|뭘|무슨|어떤|차이|대신|돼|되나|될까|나요|까요?|알려|종류|때|해야|려면|궁금|설명|계산"
)
_IS_WHAT = re.compile(
    r"\W*(?:이?란|이|가|은|는)?\s*(?:뭐(?:야|예요|에요|죠|지|니)|뭔(?:가요?|지|데)|무엇\S*|뭔\s*가요)?\W*(?:알려\s*\S+)?\W*"
)
_SAID = re.compile(r"(?:[았었했였왔갔됐]|있|싶|좋아)[가-힣]{0,3}[.!~\s]*$")
# 이름을 뺀 말('냉장고에 며칠 둬도 돼?')은 모든 낱말이 여기 있을 때만 앞 이야기에 잇는다 — '고기는 며칠?'까지 받지 않게
_FOLLOW = re.compile(
    r"^(?:(?:그럼|그러면|그거|그건|이거|이건|근데|그런데|냉장고?|냉동실?|실온|상온|보관|온도|발효|시간|물|거품|곰팡이|기포|맛|신맛|겨울|여름|집|먹이|비율|종류|차이|풍미|확인"
    r"|1차|2차|며칠|얼마나|언제|몇|어떻게|왜|뭐|무슨|어떤|너무|오래|더|덜|안|다|매일|자주|도|시간|분|일|번|걸|하|해|두|둬|놔|놓|넣|쓰|써|주|줘|버|되|돼|된|됐|괜찮|좋|만드|만들|키우|부풀"
    r"|알려|죽|생기|생겼|나|맞추|계산|방법|법|완성|때|줄이|멈|없|시)[가-힣]{0,5}[?.!~]*\s*)+$"
)


def facts() -> dict:
    return food_report.get(TOPIC)


def _spans(text: str) -> list[tuple[int, int, str]]:
    yeast = bool(re.search(r"이스트|효모", text))  # '인스턴트 커피'·'액티브한 음식'은 이스트 이야기가 아니다
    items = {n: v for n, v in facts()["items"].items() if yeast or v["about"] != "yeast"}
    found = [(m.start(), m.end(), n) for n, v in items.items() for m in re.finditer(v["say"], text)]
    kept: list[tuple[int, int, str]] = []
    for a, b, n in sorted(found, key=lambda s: s[0] - s[1]):
        if not any(a < y and x < b for x, y, _n in kept):
            kept.append((a, b, n))
    return sorted(kept)


def names_in(text: str | None) -> list[str]:
    return list(dict.fromkeys(n for _a, _b, n in _spans(text or "")))


def _about(t: str, names: list[str]) -> list[str]:
    """어느 이야기인가 — dough · yeast · starter · fruit. 아무것도 아니면 빈 목록."""
    items = facts()["items"]
    out = [items[n]["about"] for n in names]
    rest = t
    for a, b, _n in reversed(_spans(t)):
        rest = rest[:a] + " " + rest[b:]
    if _YEAST.search(rest):
        out.append("yeast")
    if _ALONE.search(t) or (_BREAD.search(t) and _FERMENT.search(t)):
        out.append("dough")
    return list(dict.fromkeys(out))


def read(text: str | None, memo: dict | None = None) -> dict | None:
    """{'kind': topic|compare|what, 'names', 'about', ...} 또는 None(빵 발효 이야기가 아니거나 맡지 않는 말).

    memo: 바로 앞 차례에 답한 이야기 {'about', 'names'} — '냉장고에 넣어도 돼?'를 이어 받는다."""
    t = " ".join((text or "").split())
    if not 2 <= len(t) <= MOST:
        return None
    if _OTHER.search(t) or _RECIPE.search(t) or _REPORT.search(t) or _HEALTH.search(t) or _NO_YEAST.search(t):
        return None
    if _mt._SHOP.search(t.replace("얼마나", "")) or _mt._HEALTH.search(t):
        return None
    names = names_in(t)
    about = _about(t, names)
    if not about:
        if not (memo or {}).get("about") or len(t) > 25 or not _FOLLOW.match(t):
            return None
        about, names = list(memo["about"]), list(memo.get("names") or [])
        rest = t
    else:
        rest = t
        for a, b, _n in reversed(_spans(t)):
            rest = rest[:a] + " " + rest[b:]
    got = {"names": names, "about": about}
    if len(names) == 1 and _IS_WHAT.fullmatch(rest):
        return {**got, "kind": "what"}
    pair = next((p for p in facts()["pairs"] if set(p["of"]) == set(names)), None)
    if pair and _mt._DIFF.search(rest):
        return {**got, "kind": "compare", "pair": pair}
    asks = bool(_ASK.search(t)) or not _SAID.search(t)
    for name, v in facts()["topics"].items():
        if set(v["about"]) & set(about) and (asks or v.get("tell")) and re.search(v["say"], rest):
            return {**got, "kind": "topic", "topic": name}
    if len(names) == 1 and _mt._WHAT.search(rest):
        return {**got, "kind": "what"}
    return None


def _find(names: list[str], outs: list[str]) -> list[str]:
    """상품 찾기 버튼 — 빼 달라고 한 것은 권하지 않는다."""
    words = [facts()["items"][n].get("search") for n in names]
    return [f"{w} 찾아줘" for w in words if w and not any(o in w for o in outs)][:2]


def answer(got: dict, outs: list[str] = ()) -> tuple[str, list[str]]:
    """(답, 이어서 누를 말)"""
    items = facts()["items"]
    if got["kind"] == "topic":
        v = facts()["topics"][got["topic"]]
        return v["md"], list(v.get("chips") or [])
    if got["kind"] == "compare":
        p = got["pair"]
        rows = "\n".join(f"- **{n}**: {_mt._is(items[n]['what'])}. {items[n]['how']}" for n in p["of"])
        return f"{p['say']}\n\n{rows}\n\n**고를 때**\n{p['pick']}", _find(p["of"], list(outs))
    n = got["names"][0]
    v = items[n]
    more = {"yeast": "이스트 종류 알려줘", "starter": "사워도우 스타터 만드는 법", "fruit": "건포도 발효종 만드는 법"}
    md = f"**{n}**{'은' if _mt._jong(n) else '는'} {_mt._is(v['what'])}.\n\n- **쓰는 곳**: {_mt._dot(v['use'])}\n- **알아 두기**: {v['how']}"
    return md, [more.get(v["about"], "사워도우 신맛 줄이는 법"), *_find([n], list(outs))]


def memo(got: dict) -> dict:
    """다음 차례의 '냉장고에 넣어도 돼?'가 이을 것."""
    if got["kind"] == "topic":
        return {
            "about": [a for a in got["about"] if a in facts()["topics"][got["topic"]]["about"]],
            "names": got["names"],
        }
    return {"about": got["about"], "names": got["names"]}
