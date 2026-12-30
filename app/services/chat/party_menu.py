"""홈파티·손님상 메뉴 짜기 — 시작·메인·곁들임·디저트로 나눠 제안하고, 고른 요리의 레시피로 잇는다 (2026-12-24 사용자가 준 Grok 대화 참고).

무엇이 잘못됐나: '크리스마스 홈파티 메뉴 짜줘'에 김치찌개·된장찌개·두부부침을, 이어진 '4명이고 파스타 위주로'에 같은 셋을 다시 보였다.
- 표는 사람이 정리한 흔한 음식이다. 비용·걸리는 시간은 말하지 않는다 (근거 없음). 술은 권하지 않는다.
- 뒤의 말(인원·파스타/고기/가볍게·간단히·뺄 것)로 메뉴를 고친다. 요리를 고르면 그 레시피를 말한 인원으로 연다.
상태: state['party_menu'] = {people, main, easy, avoid[], shown[], cake}. 상품 검색·AI 호출 없음.
"""

from __future__ import annotations

import re

# 이름 · 갈래 · 차리는 법 · 들어 있는 것(뺄 때 봄) · 설명
MAINS = [
    ("까르보나라", "pasta", "직접", "돼지고기 계란 치즈 밀", "계란과 치즈로 소스를 만드는 파스타"),
    ("토마토 파스타", "pasta", "직접", "밀", "소스를 미리 만들어 두기 좋은 파스타"),
    ("새우 크림 파스타", "pasta", "직접", "새우 해산물 우유 밀", "부드러운 크림소스 파스타"),
    ("소고기 스테이크", "meat", "직접", "소고기 고기", "팬에 구워 바로 차리는 메인"),
    ("닭다리구이", "meat", "직접", "닭고기 고기", "오븐이나 에어프라이어에 맡기는 구이"),
    ("밀푀유나베", "meat", "간편", "소고기 고기", "상에서 함께 끓여 먹는 전골. 밀키트로도 팔아요"),
    ("감바스", "light", "직접", "새우 해산물", "새우와 마늘을 올리브유에 익혀 빵과 먹는 요리"),
    ("연어 샐러드", "light", "직접", "연어 해산물 생선", "불을 거의 쓰지 않는 가벼운 메인"),
]
STARTS = [
    ("카프레제", "직접", "치즈 우유", "토마토와 모차렐라를 썰어 담으면 끝이에요"),
    ("브루스케타", "직접", "밀", "구운 빵에 토마토를 올려요"),
    ("올리브와 견과류", "사기", "견과", "그대로 담아 내요"),
]
SIDES = [
    ("그린 샐러드", "직접", "", "기름진 메인과 잘 맞아요"),
    ("마늘빵", "간편", "밀 우유", "소스를 찍어 먹기 좋아요"),
    ("구운 채소", "직접", "", "메인과 같은 오븐이나 팬을 쓸 수 있어요"),
]
MAIN_SAY = {"pasta": "파스타", "meat": "고기", "light": "가벼운 메뉴"}

_WHERE = re.compile(r"(?:홈\s*)?파티|집들이|손님\s*(?:상|초대|맞이|접대)|손님\S{0,2}\s*(?:오|와|초대)|송년회|신년회")
_MENU = re.compile(r"메뉴|상차림|코스|구성|(?:음식|요리)\S{0,2}\s*(?:짜|구성)")
_ASK = re.compile(r"짜|추천|구성|제안|뭐|뭘|어떤|정해|골라|알려|고민|생각")
_NOT = re.compile(
    r"상품|사고\s*싶|살래|주문|최저가|가격|선물|찾아|비교|밀키트|핑거\s*푸드|와인|안주|케이크|쿠키|왜|뜨는|핫한|\d\s*원|만\s*원|배달|외식|레시피|회사|단체"
)
_KO = {"한": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8}
_PEOPLE = re.compile(
    rf"(?<![\d~\-])(?P<n>\d{{1,2}}|{'|'.join(sorted(_KO, key=len, reverse=True))})\s*(?:명|사람|인분|이서|이\s*먹)"
)
_AVOID = re.compile(
    r"(?P<w>[가-힣]{1,6}?)(?:은|는|을|를|이|가|만)?\s*(?:다\s*|좀\s*)?(?:빼|말고|없이|못\s*먹|안\s*먹|싫|제외)"
)
_ALIAS = {
    "해물": "해산물",
    "달걀": "계란",
    "유제품": "우유",
    "육류": "고기",
    "닭": "닭고기",
    "돼지": "돼지고기",
    "소": "소고기",
    "치즈": "치즈",
    "밀가루": "밀",
}
KNOWN = {w for row in MAINS for w in row[3].split()} | {w for r in (*STARTS, *SIDES) for w in r[2].split()} | {*_ALIAS}


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def start(text: str | None) -> dict | None:
    """파티·손님상 메뉴를 짜 달라는 첫 말."""
    t = _t(text)
    if not 5 <= len(t) <= 90 or not (_WHERE.search(t) and _MENU.search(t) and _ASK.search(t)) or _NOT.search(t):
        return None
    if re.search(r"알레르기|알러지|당뇨|임신|임산부|아기|이유식", t):
        return None
    return merge(
        {"xmas": bool(re.search(r"크리스마스|성탄", t)), "place": "홈파티" if "파티" in t else "손님상"}, facts(t)
    )


def facts(text: str | None) -> dict:
    t = _t(text)
    out: dict = {}
    avoid = [_ALIAS.get(m["w"], m["w"]) for m in _AVOID.finditer(t) if m["w"] in KNOWN]
    if avoid:
        out["avoid"] = avoid
    if m := _PEOPLE.search(t):
        n = _KO.get(m["n"]) or int(m["n"])
        if 1 <= n <= 20:
            out["people"] = n
    rest = _AVOID.sub(" ", t)
    if re.search(r"파스타|면\s*(?:쪽|위주)", rest):
        out["main"] = "pasta"
    elif re.search(r"고기|스테이크|치킨", rest):
        out["main"] = "meat"
    elif re.search(r"가벼|가볍|부담\s*없", rest):
        out["main"] = "light"
    if re.search(r"초급|간단|쉬운|쉽게|요리\s*(?:초보|못)|사서|완제품", rest):
        out["easy"] = True
    elif re.search(r"직접\s*(?:다\s*)?(?:만들|할|요리)|중급|고급|본격", rest):
        out["easy"] = False
    if re.search(r"케이크\S{0,2}\s*(?:완제품|사)", rest):
        out["cake"] = "완제품"
    elif re.search(r"케이크\S{0,2}\s*(?:직접|키트|만들)", rest):
        out["cake"] = "직접"
    return out


def merge(p: dict, got: dict) -> dict:
    out = {**p, **{k: v for k, v in got.items() if k != "avoid"}}
    if got.get("avoid"):
        out["avoid"] = list(dict.fromkeys([*(p.get("avoid") or []), *got["avoid"]]))
    return out


def _free(has: str, p: dict) -> bool:
    return not set(has.split()) & set(p.get("avoid") or [])


def pick(text: str | None, p: dict) -> str | None:
    """'1번 레시피 알려줘' · '까르보나라로 할게' · '감바스 만드는 법' — 보여 준 메인 가운데 고른 것."""
    t = _t(text)
    shown = p.get("shown") or []
    if len(t) > 50 or re.search(r"빼|말고|싫|상품|찾아|차이|왜", t):
        return None
    wants = re.search(r"레시피|만드는\s*(?:법|방법)|할게|할래|하자|좋아|해\s*줘|로\s*(?:해|가)", t)
    if not wants:
        return None
    if (m := re.search(r"(?<!\d)([1-9])\s*번|(첫|두|세)\s*번째", t)) and shown:
        n = int(m[1]) if m[1] else {"첫": 1, "두": 2, "세": 3}[m[2]]
        return shown[n - 1] if n <= len(shown) else None
    flat = t.replace(" ", "")
    names = [x[0] for x in (*MAINS, *STARTS, *SIDES) if x[0].replace(" ", "") in flat]
    return max(names, key=len) if names else None


def turn_main(text: str | None) -> bool:
    """레시피를 본 뒤의 '파스타로 할래'·'고기 쪽으로 바꿔줘' — 메인 갈래만 말한 것."""
    return bool(
        re.fullmatch(
            r"(?:그럼\s*)?(?:파스타|고기|가벼운\s*(?:거|걸|메뉴))\s*(?:쪽)?(?:으로|로)?\s*(?:할래|할게|바꿔\s*줘|해\s*줘|가자)\S{0,2}",
            _t(text),
        )
    )


def follow(text: str | None, p: dict) -> dict | None:
    """메뉴를 고치는 말 — 조건만 있는 짧은 말. 다른 부탁이면 None."""
    t = _t(text)
    if len(t) > 60 or re.search(r"레시피|만드는|찾아|상품|차이|왜|얼마|가격|비교|추천해", t):
        return None
    got = facts(t)
    if not got:
        return None
    return got


def answer(p: dict, changed: bool = False) -> tuple[str, list[str], dict]:
    mains = [m for m in MAINS if _free(m[3], p)]
    if p.get("easy"):
        mains.sort(key=lambda m: m[2] == "직접")
    want = p.get("main")
    if want and (same := [m for m in mains if m[1] == want]):
        mains = same[:3]
    else:
        first = [next((m for m in mains if m[1] == k), None) for k in ("pasta", "meat", "light")]
        mains = [m for m in first if m]
    starts = [s for s in STARTS if _free(s[2], p)][:2]
    sides = [s for s in SIDES if _free(s[2], p)][:2]
    if p.get("easy"):
        starts.sort(key=lambda s: s[1] == "직접")
    know = [f"{p['people']}명" if p.get("people") else "", f"{MAIN_SAY[want]} 위주" if want else "", "간단하게" if p.get("easy") else "",
            f"{'·'.join(p['avoid'])} 빼기" if p.get("avoid") else ""]  # fmt: skip
    head = f"{'크리스마스 ' if p.get('xmas') else ''}{p.get('place') or '홈파티'} 메뉴"
    md = (
        f"말씀하신 조건으로 **{head}**를 다시 짰어요."
        if changed
        else f"**{head}**를 이렇게 짜 봤어요. 메인은 하나만 고르시면 돼요."
    )
    if any(know):
        md += f"\n기억한 조건: {' · '.join(k for k in know if k)}"
    if mains:
        md += "\n\n**메인**\n" + "\n".join(f"{i}. **{m[0]}**: {m[4]}" for i, m in enumerate(mains, 1))
    else:
        md += "\n\n**메인**\n말씀하신 것을 모두 빼면 제 목록에 맞는 메인이 없어요. 조건을 하나 바꿔 주세요."
    if starts:
        md += "\n\n**시작**\n" + "\n".join(f"- {s[0]}: {s[3]}" for s in starts)
    if sides:
        md += "\n\n**곁들임**\n" + "\n".join(f"- {s[0]}: {s[3]}" for s in sides)
    cake = {"직접": "케이크 만들기 키트로 함께 꾸미기", "완제품": "완제품 케이크"}.get(
        p.get("cake") or "", "케이크 (완제품이나 만들기 키트)"
    )
    hot = "따뜻한 차" if {"우유"} & set(p.get("avoid") or []) else "핫초코"
    md += f"\n\n**디저트와 음료**\n- {cake}\n- {hot}나 탄산수"
    if p.get("avoid"):
        md += "\n\n뺄 재료는 음식 이름으로만 가렸어요. 사서 쓰는 소스나 완제품은 원재료 표시를 확인해 주세요."
    ask = (
        "몇 분이 드시나요?"
        if not p.get("people")
        else "파스타, 고기, 가벼운 메뉴 중 어느 쪽이 좋으세요?"
        if not want
        else "메인을 고르시면 레시피를 이어 드릴게요."
    )
    names = [m[0] for m in mains]
    chips = [f"{n} 레시피 알려줘" for n in names[:3]] + ([] if want else ["파스타 위주로 해줘"]) + ["장보기 체크리스트 만들어줘"]
    course = [*names[:1], *(s[0] for s in starts), *(s[0] for s in sides), "케이크"] if names else []
    return f"{md}\n\n{ask}", chips, dict(p, shown=names, course=course, picked=None)


def settle(p: dict, dish: str) -> dict:
    """고른 메인을 장보기에 쓸 메뉴에 적는다 (shop_list.py). 시작·곁들임을 고른 것이면 메뉴는 그대로다."""
    if not p.get("course") or dish not in [m[0] for m in MAINS]:
        return p
    return dict(p, course=[dish, *p["course"][1:]], picked=dish)
