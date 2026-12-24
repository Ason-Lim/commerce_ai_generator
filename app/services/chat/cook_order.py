"""고른 메뉴의 조리 순서 (2026-12-21 밤 사용자: '고른 메뉴의 조리 순서를 짜 주는 기능').

레시피가 이미 가진 단계를 **묶고 차례를 정할 뿐**, 새 조리법·새 시간을 만들지 않는다.
- 한 가지: 불 켜기 전 → 불 켠 뒤 → 마무리
- 두세 가지: 재료 손질을 모아서 먼저 → 끓이거나 조리는 요리부터 → 그 사이 다른 요리 → 함께 내기
- 전날·당일: 채소 썰기·양념 섞기처럼 미리 할 수 있는 문장만 전날로 (계란·밥·두부는 당일)
시간은 레시피에 적힌 것만 옮긴다. 전체 몇 분이 걸린다고 말하지 않는다.
"""

from __future__ import annotations

import re

_HEAT = re.compile(
    r"볶(?!음)|끓|굽|구워|구운\s*뒤|부쳐|부치|지져|지지|지진|지짐|부친|데쳐|데치|데친|튀긴|쪄|찐\s*(?:다|뒤|후)|찐다|팬에|팬을|냄비에|냄비를|화력|찌고|튀기|튀겨|삶아|삶는|삶고|익혀|익히|졸여|졸이|조려|조리다|조린|달구|달군"
    r"|불을\s*켜|센\s*불|중불|중약불|약불|전자레인지|오븐|에어프라이어|토스터|예열"
)
_COLD = re.compile(r"물기|식힌|식혀|찬물|준비해|덩어리")
_WAIT = re.compile(r"뚜껑|끓여|끓인(?!\s*(?:국물|물|육수|뒤\s*건))|끓이|졸여|졸이|조려|조린|쪄|찐다|삶아|삶는")
_STIR = re.compile(r"볶(?!음)|저으|저어|뒤집|부쳐|부치|지져")
_SOUP = re.compile(r"국물|육수|물\s*\d|끓")
_TIME = re.compile(r"\d+(?:\.\d+)?(?:\s*[~\-–]\s*\d+)?\s*(?:시간|분)(?:\s*반)?")
_NIGHT = re.compile(
    r"썰|다져|다지|다진\s*뒤|채\s*썬|껍질|씻|양념장|양념을\s*(?:섞|만들)|섞어\s*(?:양념|소스)|재워|재우|불려|불린|육수를\s*(?:내|끓)"
)
_SAME_DAY = re.compile(r"계란|달걀|밥|두부|감자|사과|아보카도|부침가루|반죽|드세요|그릇에\s*담")

_ASK = re.compile(
    r"순서\S{0,3}\s*(?:.{0,10}(?:짜|알려|정리|정해|적어|나눠|어떻|어떤|뭐|좀|보여)|[?？]?$)|(?:짜|알려|정리해)\s*(?:줘|주세요)\s*.{0,6}순서"
    r"|(?:뭐|뭘|무엇|무엇을|뭣|어떤\s*(?:것|거|요리)|어느\s*(?:것|거|요리))\s*(?:부터|먼저)|먼저\s*(?:뭐|뭘|무엇|어떤)"
    r"|(?:지금|이제)\s*할\s*(?:순서|차례|일)"
)
_AHEAD = re.compile(
    r"(?:전날|미리|(?:오늘|어제)?\s*밤에|저녁에\s*미리)\s*.{0,12}(?:할|해\s*(?:둘|놓을|두)|준비)\S{0,3}\s*.{0,20}(?:나눠|구분|알려|정리|뭐|있|어떤|가능|돼|되|\?)"
    r"|(?:오기|오시기|차리기|시작하기)\s*전에\s*.{0,12}(?:해|준비해)\s*(?:두|둘|놓)"
)
_NOT = re.compile(r"상품|추천\s*순|가격|정렬|최저|배송|순위|주문|낮은|높은|싼|인기|후기|검색|선물|살까|사야|살지|사면")
_BURNER = re.compile(
    r"(?:화구|버너|가스\s*레인지|인덕션|불)\S{0,2}\s*(?:가|이|는|은)?\s*(?:하나|한\s*(?:개|구|칸)|1\s*(?:개|구))\S{0,3}"
)
_BOTH = re.compile(
    r"둘\s*다|셋\s*다|세\s*(?:개|가지)\s*다|두\s*(?:개|가지)\s*다|다\s*(?:할래|할게|만들|해\s*먹)|모두\s*(?:할래|할게|만들)|전부\s*(?:할래|할게|만들)"
)
_CHOOSE = re.compile(
    r"할래|할게|하자|하고\s*싶|할\s*(?:거|건데|거야)|만들|해\s*먹|먹을래|먹자|고를|골랐|정했|부탁|같이|함께|로\s*(?:해|갈)"
)
_DROP = re.compile(r"별로|싫|말고|빼|안\s*(?:먹|할)|아니|차이|비교|뭐가\s*(?:나|좋)|중에|찾아|추천|상품|레시피\s*말고")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def asks(text: str | None) -> str | None:
    """order(순서) · ahead(전날과 당일) · burner(화구 하나). 상품을 늘어놓는 순서면 None."""
    t = _t(text)
    if not t or len(t) > 100 or _NOT.search(t):
        return None
    if re.search(r"(?:가능하고|가능해|가능한데|돼\s|되고|괜찮고)", t) and not re.search(r"나눠|구분|알려|정리|뭐|\?", t):
        return None  # '전날 밤 준비는 가능하고 아침엔 불 안 써' — 순서를 묻는 말이 아니라 조건 (2026-12-23)
    if _AHEAD.search(t) or re.search(r"(?:전날|밤)\S{0,2}\s*.{0,12}(?:당일|아침).{0,12}(?:나눠|구분|정리)", t):
        return "ahead"
    if _BURNER.search(t):
        return "burner"
    return "order" if _ASK.search(t) else None


def picks(text: str | None, shown: list[str], known: list[str] = ()) -> list[str]:
    """두 가지 넘게 고른 말 — '김치찌개랑 두부부침 할래' · '1번이랑 3번' · '셋 다 할래'. 아니면 빈 목록."""
    t = _t(text)
    if not t or len(t) > 80 or _DROP.search(t):
        return []
    if not (_CHOOSE.search(t) or asks(t)):
        return []
    flat = re.sub(r"\s", "", t)
    found: list[tuple[int, str]] = []
    for d in sorted(
        {*shown, *known}, key=lambda d: (-len(d), d)
    ):  # 긴 이름부터 — '두부김치찌개'에서 '김치찌개'만 읽지 않게
        if (i := flat.find(d)) >= 0:
            found.append((i, d))
            flat = flat[:i] + "□" * len(d) + flat[i + len(d) :]
    names = [d for _i, d in sorted(found)]
    if len(names) < 2 and shown:
        nos = [int(x) for x in re.findall(r"(?<!\d)([1-9])\s*번", t)]
        if len(set(nos)) >= 2:
            names = [shown[n - 1] for n in dict.fromkeys(nos) if n <= len(shown)]
        elif not names and _BOTH.search(t):
            want = 2 if re.search(r"둘|두\s*(?:개|가지)", t) else 3
            names = list(shown) if len(shown) == want or not re.search(r"둘|셋|두\s|세\s", t) else []
    return names[:3] if len(names) >= 2 else []


def both_unclear(text: str | None, shown: list[str]) -> bool:
    """'둘 다 할래'인데 보여 준 것이 셋이라 어느 둘인지 모르는 말."""
    t = _t(text)
    return bool(
        t
        and shown
        and len(t) <= 40
        and _BOTH.search(t)
        and _CHOOSE.search(t)
        and not _DROP.search(t)
        and not picks(t, shown)
    )


def _sentences(step: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!])\s+", _t(step)) if s.strip()]


def _hot(step: str) -> bool:
    return bool(_HEAT.search(_COLD.sub(" ", step)))


def parts(steps: list[str]) -> dict:
    """단계 번호(1부터)를 불 켜기 전 · 불 켠 뒤 · 마무리로. 레시피의 차례는 바꾸지 않는다."""
    hot = [i for i, s in enumerate(steps) if _hot(s)]
    if not hot:
        return {"prep": list(range(1, len(steps) + 1)), "cook": [], "end": []}
    a, b = hot[0], hot[-1]
    return {"prep": list(range(1, a + 1)), "cook": list(range(a + 1, b + 2)), "end": list(range(b + 2, len(steps) + 1))}


def wait_step(steps: list[str]) -> int | None:
    """손을 떼고 기다리는 단계 — 레시피에 끓이기·조리기·찌기로 적혀 있고 계속 젓는 단계가 아닌 마지막 것."""
    cook = parts(steps)["cook"]
    got = [
        n
        for n in cook
        if any(
            _WAIT.search(s) and not _STIR.search(s) and not re.search(r"모자라|부족하|덜\s*익|확인", s)
            for s in _sentences(steps[n - 1])
        )
    ]
    return got[-1] if got else None


def _time(step: str) -> str | None:
    s = [x for x in _sentences(step) if _WAIT.search(x) and _TIME.search(x)]
    return " ".join(_TIME.findall(s[-1])[-1].split()) if s else None


def _span(ns: list[int]) -> str:
    return f"{ns[0]}단계" if len(ns) == 1 else f"{ns[0]}~{ns[-1]}단계"


def _brief(steps: list[str], ns: list[int]) -> str:
    """그 단계들의 첫 문장 — 레시피 말 그대로."""
    return "\n".join(f"   - {_sentences(steps[n - 1])[0]}" for n in ns if _sentences(steps[n - 1]))


def _has_jong(w: str) -> bool:
    return "가" <= w[-1] <= "힣" and bool((ord(w[-1]) - 0xAC00) % 28)


def _obj(w: str) -> str:
    return f"**{w}**" + ("을" if _has_jong(w) else "를")


BASE = "레시피에 적힌 단계를 묶은 것이고, 조리법과 시간은 새로 만들지 않았어요."


def _base(items: list[dict]) -> str:
    out = BASE
    if any(i.get("scaled") for i in items):
        out += " 단계 안에 적힌 양은 원래 분량 기준이니, 바뀐 인분의 양은 재료 목록에서 봐 주세요."
    return out


def single(item: dict) -> str:
    steps = item["steps"]
    p = parts(steps)
    if not p["cook"]:
        return (
            f"**{item['title']}**{'은' if _has_jong(item['title']) else '는'} 레시피에서 불을 쓰는 단계를 찾지 못했어요. 적힌 차례대로 하시면 돼요.\n\n"
            + "\n".join(f"{n}. {_sentences(steps[n - 1])[0]}" for n in p["prep"])
            + "\n\n"
            + BASE
        )
    rows = []
    for key, name in (("prep", "불 켜기 전에"), ("cook", "불을 켠 뒤에"), ("end", "마무리")):
        if p[key]:
            rows.append((name, p[key]))
    md = f"{_obj(item['title'])} 만드는 순서예요.\n\n"
    md += "\n".join(f"{i}. **{name}** ({_span(ns)})\n{_brief(steps, ns)}" for i, (name, ns) in enumerate(rows, 1))
    if p["prep"]:
        md += "\n\n불을 켜면 손이 바빠지니 1번을 다 끝내고 시작하세요."
    if (w := wait_step(steps)) is not None:
        md += f" {w}단계는 기다리는 단계라 그동안 불을 살펴보면서 상을 차릴 수 있어요."
    return md + "\n\n" + _base([item])


def _arrange(items: list[dict]) -> list[dict]:
    """끓이거나 조리는 요리부터. 국물 요리는 다시 데우기 쉬워 맨 앞."""

    def key(i):
        w = wait_step(i["steps"])
        return 0 if w and _SOUP.search(i["steps"][w - 1]) else 1 if w else 2 if parts(i["steps"])["cook"] else 3

    return sorted(items, key=key)


def together(items: list[dict], one_burner: bool = False) -> str:
    """두세 가지를 함께 할 때의 차례."""
    fire = [i for i in _arrange(items) if parts(i["steps"])["cook"]]
    cold = [i for i in items if not parts(i["steps"])["cook"]]
    rows: list[str] = []
    prep = [(i, parts(i["steps"])["prep"]) for i in [*fire, *cold]]
    if any(ns for _i, ns in prep):
        rows.append(
            "**재료 손질을 한꺼번에** 해 두세요.\n"
            + "\n".join(
                f"   - {i['title']} {_span(ns)}: {_sentences(i['steps'][ns[0] - 1])[0]}" for i, ns in prep if ns
            )
        )
    first = fire[0] if fire else None
    w = wait_step(first["steps"]) if first else None
    rest = fire[1:]

    def run(i):
        p = parts(i["steps"])
        return f"{_obj(i['title'])} 하세요 ({_span([*p['cook'], *p['end']])})."

    if first and rest and w and not one_burner:
        c = [n for n in parts(first["steps"])["cook"] if n <= w]
        rows.append(f"{_obj(first['title'])} 먼저 불에 올리세요 ({_span(c)}).")
        t = _time(first["steps"][w - 1])
        rows.append(
            f"{first['title']}{'이' if _has_jong(first['title']) else '가'} 익는 동안"
            + (f" (레시피에 적힌 시간 {t})" if t else "")
            + " "
            + " 이어서 ".join(run(i) for i in rest)
            + " 중간중간 먼저 올린 요리도 살펴봐 주세요."
        )
        after = [n for n in range(w + 1, len(first["steps"]) + 1)]
        rows.append((f"{first['title']} {_span(after)}를 마치고 " if after else "") + "함께 상에 내세요.")
    elif first and rest:
        rows.append(run(first))
        for i in rest:
            rows.append(f"이어서 {run(i)}")
        warm = w and _SOUP.search(first["steps"][w - 1])
        rows.append(
            f"먹기 직전에 {_obj(first['title'])} 다시 한 번 끓여 함께 내세요."
            if warm
            else "만든 차례대로 바로 상에 내세요."
        )
    elif first:
        rows.append(run(first))
        rows.append("다 되면 함께 상에 내세요.")
    else:
        rows.append("모두 불을 쓰지 않아 어느 것부터 하셔도 돼요.")
    names = "·".join(i["title"] for i in items)
    md = f"**{names}** 함께 만드는 순서예요" + (" (화구 하나 기준)" if one_burner else "") + ".\n\n"
    md += "\n".join(f"{n}. {r}" for n, r in enumerate(rows, 1))
    if first and rest and not w:
        md += "\n\n둘 다 불 앞을 지켜야 하는 요리라 겹치지 않게 하나씩 두었어요. 먼저 한 쪽이 조금 식을 수 있어요."
    elif first and rest and not one_burner:
        md += "\n\n화구를 두 개 쓰는 차례예요. 하나뿐이면 말씀해 주세요."
    return md + "\n\n" + _base(items)


def _can_wait(s: str) -> bool:
    """전날 해도 되는 문장 — 무엇을 손질하는지 적혀 있고, 날고기·생선은 양념에 재우는 것만."""
    if (
        not _NIGHT.search(s)
        or _SAME_DAY.search(s)
        or not re.match(r"(?:[가-힣·()]+(?<![로에서]),?\s){0,2}[가-힣·()]+(?:은|는|을|를|도)\s", s)
    ):
        return False
    return not re.search(r"고기|닭|생선|새우|오징어|조개|해물|멸치", s) or bool(re.search(r"재워|재우", s))


def ahead(items: list[dict]) -> str:
    """전날 해 둘 것과 당일 할 것 — 미리 해도 되는 문장만 전날로."""
    out = []
    any_night = False
    for i in items:
        p = parts(i["steps"])
        night = [s for n in p["prep"] for s in _sentences(i["steps"][n - 1]) if _can_wait(s)]
        left = [n for n in p["prep"] if any(s not in night for s in _sentences(i["steps"][n - 1]))]
        rest = [s for n in left for s in _sentences(i["steps"][n - 1]) if s not in night]
        later = [*p["cook"], *p["end"]]
        any_night |= bool(night)
        out.append(
            f"**{i['title']}**\n- 전날: "
            + (" ".join(night) if night else "따로 해 둘 단계가 없어요.")
            + "\n- 당일: "
            + (" ".join(rest) if rest else "")
            + (
                (" 그다음 " if rest else "") + f"{_span(later)}를 차례대로 하세요."
                if later
                else ""
                if rest
                else "꺼내서 드시면 돼요."
            )
        )
    md = "전날 해 둘 것과 당일 할 것으로 나눴어요.\n\n" + "\n\n".join(out)
    if any_night:
        md += "\n\n미리 손질한 재료는 뚜껑 있는 통에 담아 냉장 보관하고, 생고기와 생선은 다른 재료와 닿지 않게 따로 두세요."
    return md + "\n\n" + BASE + " 며칠까지 두어도 되는지는 확인한 기준이 없어 말씀드리지 못해요."
