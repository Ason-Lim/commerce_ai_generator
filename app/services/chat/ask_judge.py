"""'이거 사도 돼?'·'어디서 구해?'·'진짜 효과 있어?' — 물은 것에 먼저 답한다 (2026-12-17 사용자 시나리오 P·A·H·E).

운영에서 이 질문들은 모두 문장 일부를 상품으로 검색했다('그 과자'·'빵집'·'디저트'·'초록색 음료').
- 대상이 없으면 묻는다. 대상이 앞 대화에 있으면(방금 물은 식품·보여 준 상품) 그것으로 답한다.
- 사도 되는지는 유행이 아니라 값·양·상황으로 답한다. 맛·후기·재구매는 자료가 없다 — 모른다고 말한다.
- 건강 이야기는 아래 FACTS 에 출처를 확인한 것만 말한다. 효과를 단정하지 않는다.
- AI 호출 없음. 순위 점수는 만들지 않는다.
"""

from __future__ import annotations

import csv
import re
import statistics
from functools import lru_cache
from pathlib import Path

from app.services.chat import trend_judge
from app.services.chat.budget import parse_budget

PATH = Path(__file__).resolve().parents[3] / "data" / "trend_asks.csv"
STAGE = "ask_judge"

BUY = re.compile(
    r"(?:사|먹어|마셔)도\s*(?:돼|되|괜찮|될까)|살\s*만\s*(?:해|한가|할까)|돈\s*값|값어치|사는\s*게\s*(?:나|좋)|살까\s*말까|살까\s*\?"
)
_NO_BUY = re.compile(
    r"유통기한|소비기한|상한|상했|곰팡이|냄새|남은|해동|익히|생으로|날것|임신|임산부|수유|당뇨|혈압|알레르기|약이랑|약을"
)
_BUYING = re.compile(r"사도|살\s*만|돈\s*값|값어치|사는\s*게|살까")  # 없으면 먹어도 되는지만 물은 말
_THIS = re.compile(r"이거|그거|저거|이것|그것|이건|그건|요거|이게|그게|이\s*(?:제품|상품)|그\s*(?:제품|상품)")
_PEOPLE = re.compile(r"(\d{1,2})\s*(?:명|인분|식구|사람)")
_KO_N = {"두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8}
_PEOPLE_KO = re.compile(r"(두|둘|세|셋|네|넷|다섯|여섯|일곱|여덟)\s*(?:명|식구|사람|분)?(?:이서|이서요|이|인데|명)")
_SOLO = re.compile(r"혼자|1\s*인분|일\s*인분|나\s*혼자")
_DIET = re.compile(r"다이어트|살\s*(?:빼|찌|안\s*찌|빠)|체중|칼로리")
_ZERO = re.compile(r"제로|무설탕|무가당|무당|저당|대체\s*당|감미료|슈가\s*프리")
_ZERO_ASK = re.compile(r"매일|살\s*(?:안|찌|빠)|괜찮|안전|몸에|건강|다이어트|칼로리|해로|나빠|나쁘")
_OLIVE = re.compile(r"올리브\s*(?:오일|유)")
_OLIVE_ASK = re.compile(r"효과|공복|좋아|좋은가|좋나|괜찮|진짜|정말|되나|돼")
_FIND = re.compile(r"추천|골라|찾아\s*줘|보여\s*줘|최저|레시피|만드는|만들|드레싱|샐러드")
_GREEN = re.compile(r"(?:초록|녹)\s*색?\s*(?:의\s*)?(?:음료|마시는|라떼|주스|차)|초록초록")
_SOME = re.compile(r"(?:그|저|이)\s*(과자|빵|간식|디저트|젤리|음료|아이스크림|라면|초콜릿|케이크|도시락|안주)")
_WHERE = re.compile(r"어디서?\s*(?:구|사|팔|파는|살)|구할\s*수|구하는\s*법|못\s*구|안\s*보이|없던데|없더라")
_BAKERY = re.compile(r"빵집|베이커리|디저트\s*(?:가게|카페)")
_ALT = re.compile(r"비슷한|대체|대신|다른\s*(?:곳|데|집)")
_GIFT = re.compile(r"선물|집들이|사\s*(?:가려|갈|들고)|들고\s*가")
_DESSERT = re.compile(r"디저트|간식|과자|케이크")
_HOT = re.compile(r"트렌디|유행|요즘|핫한|뜨는|인기")
BREADS = {
    "소금빵": r"소금\s*빵",
    "베이글": r"베이글",
    "크루아상": r"크루아상|크로와상",
    "식빵": r"식빵",
    "치아바타": r"치아바타",
    "휘낭시에": r"휘낭시에|피낭시에",
    "에그타르트": r"에그\s*타르트",
    "크림빵": r"크림\s*빵",
}
_FRANK = re.compile(r"솔직(?:히|하게)|사실대로|있는\s*그대로")
_NO_TREND = re.compile(
    r"(?:유행|트렌드|인기)\S*\s*(?:따라\S*\s*(?:느낌|거|것)?\s*말고|말고|상관\s*없|빼고|신경\s*(?:안|쓰지))|유행\s*따라가는"
)
_STILL = re.compile(
    r"(?:그|이|저)\s*중(?:에서?|에)?.{0,12}(?:유행|인기|뜨)|(?:유행|인기|뜨는)\S*\s*(?:것|거|걸)\s*만\s*(?:알려|골라|남겨|보여)"
)
_ONLY_BUY = re.compile(
    r"그럼|그러면|그래도|살\s*만한|살\s*수\s*있는|괜찮은|적당한|무난한|좋은|상품|제품|추천|골라|찾아|보여|있을까|있어|있나|있니|해\s*줘|해\s*주세요|줘|주세요|"
    r"안에서|안으로|에서|으로|이하|정도|예산|원대|거|것|걸|중|좀|요|만|로|의|는|은|[\s.,!?~]"
)
_BUY_WORDS = re.compile(r"살\s*만한|추천|골라|찾아|보여|있어|있나|살\s*수")


def _sp(t: str) -> str:
    return " ".join(re.sub(r"[\"'“”‘’]", " ", t or "").split())


@lru_cache(maxsize=1)
def _rows() -> tuple[dict, ...]:
    with PATH.open(encoding="utf-8", newline="") as fh:
        return tuple(csv.DictReader(fh))


def group(name: str) -> list[dict]:
    return [r for r in _rows() if r["group"] == name]


def people(text: str) -> int | None:
    if _SOLO.search(text or ""):
        return 1
    if m := _PEOPLE.search(text or ""):
        return int(m.group(1)) or None
    m = _PEOPLE_KO.search(text or "")
    return _KO_N[m.group(1)] if m else None


def nth_md(n: int, card: dict | None, cards: list[dict]) -> list[str]:
    """보여 준 n번 상품 — 값·양을 함께 보여 준 상품과 견준다 (새 검색 없음)."""
    if not card:
        return [
            f"방금 보여 드린 목록에 **{n}번**이 없어요. 보여 드린 것은 {len(cards)}개예요. 상품 이름이나 다른 번호로 말씀해 주세요."
        ]
    price = card.get("price")
    out = [f"**{f'{n}번 ' if n else ''}{card['title']}** 말씀이시죠. 값과 양이 맞으면 사셔도 괜찮아요. {NO_TASTE}"]
    facts = []
    if price:
        rest = sorted(c["price"] for c in cards if c.get("price") and c is not card)
        low = sum(p < price for p in rest)
        facts.append(
            f"- **값** — {price:,}원. "
            + (f"함께 보여 드린 {len(rest) + 1}개 가운데 {low + 1}번째로 낮아요." if rest else "")
            + " 확인한 때의 값이라 지금은 다를 수 있어요."
        )
    per = lambda c: c["price"] / c["weight_g"] * 100 if c.get("price") and c.get("weight_g") else None  # noqa: E731
    if mine := per(card):
        all_ = sorted(p for c in cards if (p := per(c)))
        facts.append(
            f"- **양** — {card['weight_g']:,.0f}g, 100g당 {mine:,.0f}원"
            + (f" (양을 아는 {len(all_)}개 중 {all_.index(mine) + 1}번째로 낮아요)." if len(all_) > 1 else ".")
        )
    else:
        facts.append("- **양** — 상품명으로는 전체 양을 확정하지 못했어요. 상세 화면에서 확인해 주세요.")
    return [*out, "\n".join(facts), "몇 분이 드실지, 언제까지 드실지 알려 주시면 양이 알맞은지도 봐 드릴게요."]


# ── 무엇을 물었나 ────────────────────────────────────────────────────────────────────
_CLAUSE = re.compile(
    r"다이어트\s*중\S*|(?:너무\s*)?비싸\S*\s*안\s*사고\s*싶\S*|사람이?\s*\S{1,3}\s*(?:명|분)\S*|\S{1,3}\s*(?:명|식구)\s*(?:이서|인데|이\s*먹)\S*|"
    r"혼자\s*먹\S*|SNS에?서?|인스타(?:그램)?에?서?|유튜브에?서?|틱톡에?서?|난리\s*(?:난|났\S*)|화제의?|핫한|핫하다\S*|요즘|요새|신상(?:품)?|"
    r"편의점(?:에서|표)?|마트(?:에서)?|쿠팡(?:에서)?|유명(?:한)?|줄\s*서\S*|그럼|그러면|근데|지금|진짜|정말|혹시|이\s*(?:제품|상품)|그\s*(?:제품|상품)|"
    r"[가-힣]*(?:던데|라던데|라는데|인데|다는데)(?=\s|$)|원대|원",
    re.I,
)
_TAIL = re.compile(r"(?:이|가|은|는|을|를|도|요|의)$")


def target(text: str) -> str | None:
    """물건 이름 — '편의점 신상 말차 크림빵 4,500원인데 이거 사도 돼?' → '말차 크림빵'. 없으면 None."""
    t = _sp(text)
    bud = parse_budget(t)
    if bud and bud.get("span"):
        t = t[: bud["span"][0]] + " " + re.sub(r"^\S*", " ", t[bud["span"][1] :], count=1)
    cut = BUY.search(t)
    t = t[: cut.start()] if cut else t
    t = _CLAUSE.sub(" ", _THIS.sub(" ", t))
    words = [w for w in re.split(r"[\s,.!?~]+", t) if re.search(r"[가-힣A-Za-z]{1}", w)]
    if not words:
        return None
    words[-1] = _TAIL.sub("", words[-1]) if len(words[-1]) > 2 else words[-1]
    name = " ".join(words[-4:]).strip()
    return name if len(re.sub(r"\s", "", name)) >= 2 else None


def _last_stage(state: dict) -> str:
    return ((state.get("turns") or [{}])[-1] or {}).get("stage") or ""


def subject(state: dict) -> dict | None:
    """방금 유행인지 물은 식품 — 바로 앞이 그 답이거나, 그 식품의 상품을 보고 있을 때만."""
    tr = (state or {}).get("trend")
    if not tr:
        return None
    if _last_stage(state) in ("trend_judge", STAGE):
        return tr
    seen = (state.get("seen") or [None])[-1] or {}
    flat = trend_judge._flat(seen.get("query") or "")
    return tr if flat and any(trend_judge._flat(a) in flat for a in tr["keywords"]) else None


def detect(text: str, state: dict) -> dict | None:
    from app.services.chat import brief, eat_safe, shown_ask

    t = _sp(text)
    if not t or len(t) > 120 or eat_safe.read(t):
        return None
    if re.search(r"제철\S{0,2}\s*(?:언제|몇\s*월|맞|이야|인가|이니|일까)", t):
        return None  # 2026-12-22 '복숭아 제철 언제야? 지금 사도 돼?' — 제철부터 답한다 (season_answer)
    sub, shown = subject(state), shown_ask.base(state)
    buy = BUY.search(t) and not _NO_BUY.search(t)
    if (
        buy
        and re.search(r"매일|날마다|하루에?\s", t)
        and re.search(r"먹어도|마셔도", t)
        and not re.search(r"사도|살까|살\s*만", t)
    ):
        buy = None  # '바나나는 매일 먹어도 괜찮아?' — 사는 일이 아니라 먹는 양을 물은 것
    if (state.get("pending") or {}).get("kind") == "buy_target" and not buy and len(t) <= 40 and not _FIND.search(t):
        if name := target(t):
            return {"kind": "buy_named", "name": name, "budget": parse_budget(t), "people": people(t), "diet": False}
    if _OLIVE.search(t) and "레몬" in t and _OLIVE_ASK.search(t) and not _FIND.search(t):
        return {"kind": "facts", "topic": "olive"}
    top = (
        re.search(r"(?:맨|제일|가장)\s*(위|앞|아래|밑|끝|마지막)(?:에|의)?\s*(?:있는\s*)?(?:거|것|상품|제품|꺼)", t)
        if buy and shown
        else None
    )
    if (
        buy and shown and (n := shown_ask.nth(t) or (top and (1 if top[1] in "위앞" else len(shown["cards"]))))
    ):  # '1번 이거 사도 돼?' — '1번'을 찾지 않고 그 상품을 본다
        return {"kind": "buy_nth", "n": n}
    if buy:
        name = target(t)
        if name:
            bud = parse_budget(t)
            return {
                "kind": "buy_named",
                "name": name,
                "budget": None if not bud or bud.get("none") else bud,
                "people": people(t),
                "diet": bool(_DIET.search(t)),
                "collab": bool(re.search(r"콜라보|협업|셰프|쉐프", t)),
                "eat": not _BUYING.search(t) and not _DIET.search(t),
            }
        if shown and _last_stage(state) not in ("trend_judge", STAGE):
            return {"kind": "buy_shown", "people": people(t)}
        if sub:
            return {"kind": "buy_subject", "sub": sub, "people": people(t)}
        if shown:
            return {"kind": "buy_shown", "people": people(t)}
        return {"kind": "buy_unknown"}
    if _ZERO.search(t) and _ZERO_ASK.search(t) and not _FIND.search(t):
        return {"kind": "facts", "topic": "zero"}
    if _GREEN.search(t) and re.search(r"뭐|무엇|이름|뭘까|맛있", t) and not _FIND.search(t):
        return {"kind": "green"}
    if _WHERE.search(t) and (m := _SOME.search(t)):
        return {"kind": "where", "what": m.group(1)}
    if _BAKERY.search(t) and _ALT.search(t) and not any(re.search(rx, t) for rx in BREADS.values()):
        return {"kind": "bakery"}
    if _GIFT.search(t) and _DESSERT.search(t) and _HOT.search(t):
        return {"kind": "gift", "housewarming": "집들이" in t, "budget": parse_budget(t)}
    if len(t) > 60:
        return None
    if (
        shown
        and _last_stage(state) in ("ask_shown", "brief_ask")
        and len(t) <= 20
        and people(t)
        and not _FIND.search(t)
    ):
        return {"kind": "buy_shown", "people": people(t)}  # '4명이 먹어요'
    if sub and _FRANK.search(t):
        return {"kind": "frank", "sub": sub}
    if _NO_TREND.search(t) and (shown or sub):
        return {"kind": "no_trend", "sub": sub, "brief": bool(brief.active(state))}
    if _STILL.search(t) and (shown or sub):
        return {"kind": "still", "sub": sub, "brief": bool(brief.active(state))}
    bud = parse_budget(t)
    if sub and _BUY_WORDS.search(t):
        span = bud["span"] if bud and bud.get("span") else None
        rest = t[: span[0]] + " " + t[span[1] :] if span else t
        for a in sub["keywords"]:
            rest = rest.replace(a, " ")
        if not _ONLY_BUY.sub("", rest):  # 다른 식품 이름이 없을 때만
            return {"kind": "subject_budget", "sub": sub, "label": t[span[0] : span[1]] if span else ""}
    return None


# ── 출처를 확인한 사실 (2026-12-17 확인) ─────────────────────────────────────────────
SOURCES = {
    "mfds_sweet": {
        "query": "식품의약품안전처 — 설탕을 대신하는 감미료",
        "url": "https://mfds.go.kr/brd/m_580/view.do?seq=144",
        "check": "2025-05-30 · 감미료 섭취 수준과 주의할 사람",
    },
    "mfds_zero": {
        "query": "식품의약품안전처 — 무당(제로슈거)·무가당 차이",
        "url": "https://www.mfds.go.kr/brd/m_61/view.do?seq=54457",
        "check": "2026-09-11 · 100g당 당류 0.5g 미만이면 무당",
    },
    "who": {
        "query": "세계보건기구 — 체중 조절용 감미료 지침",
        "url": "https://www.who.int/news/item/15-05-2023-who-advises-not-to-use-non-sugar-sweeteners-for-weight-control-in-newly-released-guideline",
        "check": "2023-05-15 · 영어",
    },
    "kca": {
        "query": "한국소비자원 저당·제로 아이스크림 11개 시험 (아시아경제 보도)",
        "url": "https://view.asiae.co.kr/article/2025072410425297046",
        "check": "2025-07-24 · 열량·포화지방·당알코올",
    },
    "niddk": {
        "query": "미국 국립당뇨병·소화기·신장질환연구소 — 위식도 역류와 음식",
        "url": "https://www.niddk.nih.gov/health-information/digestive-diseases/acid-reflux-ger-gerd-adults/eating-diet-nutrition",
        "check": "영어 · 신 음식과 기름진 음식이 증상을 일으킬 수 있음",
    },
    "healthline": {
        "query": "Healthline — 올리브유와 레몬즙",
        "url": "https://www.healthline.com/nutrition/olive-oil-and-lemon-juice",
        "check": "영어 · 연구 정리와 열량",
    },
}


def sources(keys: list[str]) -> dict:
    from app.services.chat import blocks as B

    return B.search_links(
        [SOURCES[k] for k in keys], title="확인한 자료", badge="제휴 아님 · 수수료 없음", note="자료 화면으로 연결돼요."
    )


CARE = "일반 정보예요. 앓는 병이 있거나 약을 드시면 의사나 약사와 먼저 상의해 주세요."


def zero_lines() -> list[str]:
    return [
        "**'저당'·'제로'는 당류 이야기예요.** 무당(제로슈거)은 100g당 당류가 0.5g 미만이라는 뜻이고, 열량이 낮다는 뜻은 아니에요.",
        "**단맛은 감미료로 내요.** 세계보건기구는 2023년에 체중 조절을 위해 감미료를 쓰는 것을 권하지 않는다고 했어요.",
        "**배가 불편할 수 있어요.** 에리스리톨·말티톨 같은 당알코올은 많이 먹으면 설사나 복통이 생길 수 있어요.",
    ]


def facts_md(topic: str) -> tuple[str, str, list[str]]:
    """(첫 답, 자세한 줄, 출처)."""
    if topic == "olive":
        return (
            "**특별한 효과가 있다고 말하기는 어려워요.** 올리브유와 레몬즙을 섞어 공복에 마신 효과를 직접 확인한 연구는 찾지 못했어요.",
            "- **올리브유** — 좋다고 알려진 연구는 대부분 식사에서 다른 기름 대신 쓴 경우예요. 공복에 따로 마셔야 한다는 근거는 찾지 못했어요.\n"
            "- **열량** — 1큰술이 약 120kcal예요. 평소 식사에 더하면 그만큼 늘어요.\n"
            "- **속이 불편할 수 있어요** — 신 음식과 기름진 음식은 위식도 역류 증상을 일으킬 수 있어요. 속이 쓰리면 멈추세요.\n"
            "- **드시고 싶다면** — 공복에 마시기보다 샐러드나 나물에 뿌려 드시는 쪽이 부담이 적어요.",
            ["healthline", "niddk"],
        )
    return (
        "**살이 안 찐다고는 할 수 없어요.** 감미료 자체는 보통 먹는 양이면 안전한 수준으로 평가되지만, 제로 디저트에는 열량이 있어요.",
        "- **제로 탄산** — 식품의약품안전처는 우리 국민의 감미료 섭취가 하루 허용량보다 크게 적어 안전한 수준이라고 설명해요.\n"
        "- **제로 디저트** — 한국소비자원이 시험한 저당·제로 아이스크림 11개는 1개에 57~201kcal였어요. 초코바 모양은 일반 아이스크림과 비슷했고, "
        "포화지방이 하루 기준치의 절반을 넘는 제품도 있었어요.\n"
        "- **체중** — 세계보건기구는 2023년에 체중 조절을 위해 감미료를 쓰는 것을 권하지 않는다고 했어요.\n"
        "- **배** — 에리스리톨·말티톨 같은 당알코올은 많이 먹으면 설사나 복통이 생길 수 있어요.\n"
        "- **페닐케톤뇨증**이 있으면 아스파탐이 든 제품을 조심하셔야 해요.\n\n"
        "매일 드신다면 탄산보다 **디저트의 열량과 한 번에 먹는 양**을 먼저 보세요.",
        ["mfds_sweet", "kca", "who"],
    )


# ── 사도 되는지 ──────────────────────────────────────────────────────────────────────
NO_TASTE = "맛과 재구매 평가는 저희가 받는 자료에 없어서 말씀드리지 못해요."


def stage_advice(pos: dict | None) -> str:
    st = (pos or {}).get("stage")
    if st in ("over", "cooling"):
        return "유행 때문이라면 서둘러 사실 필요는 없어요. 드시고 싶은 맛이면 사셔도 되고, 아니면 넘기셔도 괜찮아요."
    if st in ("holiday", "season"):
        return "유행을 타는 식품은 아니라서, **드실 날이 정해져 있으면** 사셔도 괜찮아요."
    if st in ("peak", "rising", "growing"):
        return "찾는 사람은 많지만 그것만으로 사실 이유는 안 돼요. 값과 양이 맞으면 사셔도 괜찮아요."
    if st:
        return "꾸준히 찾는 식품이라 유행은 걱정하지 않으셔도 돼요. 드실 계획이 있으면 사셔도 괜찮아요."
    return "유행은 확인하지 못했으니, 값과 양으로 정하시는 편이 좋아요."


def prices(cards: list[dict]) -> dict | None:
    got = [c for c in cards if c.get("price")]
    if not got:
        return None
    per = sorted(c["per100g"] for c in got if c.get("per100g"))
    return {
        "n": len(got),
        "lo": min(c["price"] for c in got),
        "hi": max(c["price"] for c in got),
        "per": (per[0], per[-1], int(statistics.median(per)), len(per)) if len(per) >= 2 else None,
    }


def price_md(name: str, p: dict | None) -> str:
    if not p:
        return f"**값** — 지금 견줄 만한 {name} 상품을 찾지 못했어요."
    out = f"**값** — 지금 쿠팡에서 찾은 {name} {p['n']}개는 **{p['lo']:,}원~{p['hi']:,}원**이에요."
    if p["per"]:
        out += f" 양이 적힌 {p['per'][3]}개는 100g당 {p['per'][0]:,}원~{p['per'][1]:,}원이에요."
    return out + " 배송비는 빼고 본 값이에요."


_MEAT = re.compile(r"갈비|한우|소고기|쇠고기|돼지|삼겹|목살|등심|안심|스테이크|차돌|불고기")
PER_PERSON_G = (150, 200)  # service.PER_PERSON_G 와 같은 어림 (뼈 없는 고기)


def shown_md(cards: list[dict], n: int | None, budget: dict | None) -> str:
    """보여 준 상품을 양·값·사람 수로 — 양을 모르면 모른다고."""
    from app.services.chat.ref_intent import circled

    cards = cards[:6]
    no = lambda c, i: circled(int(c.get("rank") or i))  # noqa: E731
    known = [(c, i) for i, c in enumerate(cards, 1) if c.get("weight_g")]
    meat = any(_MEAT.search(c.get("title") or "") for c in cards)
    need = (n or 0) * PER_PERSON_G[0], (n or 0) * PER_PERSON_G[1]
    bone = any("갈비" in (c.get("title") or "") for c in cards)
    fit = []
    if n and meat:
        fit = [(c, i) for c, i in known if c["weight_g"] >= need[1] * (1.25 if bone else 1)]
    elif n == 1:
        small = min(known, key=lambda x: x[0]["weight_g"], default=None)
        fit = [small] if small and small[0]["weight_g"] <= 1000 else []
    who = "혼자 드시기" if n == 1 else f"{n}명이 드시기" if n else ""
    if n and fit:
        best = min(fit, key=lambda x: x[0]["price"] or 10**9)
        head = (
            f"{who}에는 양이 가장 적은 **{no(*best)}번**이 편해 보여요. 사셔도 괜찮아요."
            if n == 1
            else f"{who}에는 양만 보면 **{no(*best)}번**이 맞아 보여요. 사셔도 괜찮아요."
        )
    elif n and known:
        head = f"{who}에 **{'양이 넉넉한지 확신할 수 없어요' if n > 1 else '많을 수 있어요'}.** 사시기 전에 양을 먼저 맞춰 보세요."
    elif n:
        head = f"**양을 먼저 확인하셔야 해요.** 보여 드린 상품 이름에 중량이 없어 {who}에 맞는지 알 수 없어요."
    else:
        head = "**값과 양이 맞으면 사셔도 괜찮아요.** 몇 분이 드실지 알려 주시면 양이 맞는지도 봐 드릴게요."
    lines = [head, ""]
    for i, c in enumerate(cards, 1):
        g = c.get("weight_g")
        bit = f"{c['price']:,}원" if c.get("price") else "값 모름"
        if g:
            bit += f" · {g / 1000:g}kg" if g >= 1000 else f" · {g:g}g"
            if n and n > 1:
                bit += f" · 한 명에 약 {round(g / n):,}g"
            if c.get("per100g"):
                bit += f" · 100g당 {c['per100g']:,}원"
        else:
            bit += " · 양이 안 적혀 있어요"
        title = re.sub(r"\s+", " ", c.get("title") or "")
        lines.append(f"- {no(c, i)} {title[:28]}{'…' if len(title) > 28 else ''} — {bit}")
    if n and n > 1 and meat:
        lines.append(
            f"\n고기만 한 명에 {PER_PERSON_G[0]}~{PER_PERSON_G[1]}g으로 보면 {n}명에 약 {need[0]:,}~{need[1]:,}g이에요."
            + (" 갈비는 뼈 무게가 있어 그보다 넉넉해야 해요." if bone else "")
        )
    if budget and budget.get("max"):
        over = [no(c, i) for i, c in enumerate(cards, 1) if (c.get("price") or 0) > budget["max"]]
        if over:
            lines.append(f"\n{' '.join(over)}번은 말씀하신 **{budget['label']}**를 넘어요.")
    return "\n".join(lines)


def named_md(d: dict, p: dict | None, pos: dict | None = None) -> list[str]:
    """이름을 말한 상품 — 첫 답 · 값 · 확인할 것."""
    name, bud, out = d["name"], d["budget"], []
    asked = (bud.get("label") or "").replace(" 정도", "") if bud else ""
    if d.get("collab"):
        out.append(
            "**어느 제품인지 알아야 돈값을 하는지 말씀드릴 수 있어요.** 유명한 이름은 맛을 보장하지 않으니, 아래를 먼저 보세요."
        )
        low = (bud or {}).get("min") or (bud or {}).get("max")
        if bud and bud.get("soft") and low:  # '4,900원인데' 는 10% 여유를 붙인 5,390원이 아니라 4,900원
            low = round(low / 1.1)
        share = (
            f" {low:,}원이면 2인분일 때 한 사람에 약 {round(low / 2, -2):,.0f}원, 3인분일 때 약 {round(low / 3, -2):,.0f}원부터예요."
            if low
            else ""
        )
        out.append(
            f"- **몇 인분인지** —{share or ' 값을 인분으로 나눠 보세요.'}\n"
            "- **내용량** — 고기나 해산물이 몇 g인지, 국물·소스 무게가 대부분은 아닌지\n"
            "- **손이 가는 정도** — 조리 시간, 따로 사야 하는 재료, 필요한 도구\n"
            "- **후기** — 최근 사진 후기에서 실제 양과 '다시 샀다'는 말이 있는지"
        )
        out.append(f"{NO_TASTE} 제품 이름을 알려 주시면 값과 양을 견줘 드릴게요.")
        return out
    if d.get("eat"):  # '두부 먹어도 돼?' — 먹어도 되는지를 물었는데 '사셔도 괜찮아요'라고 답하지 않는다 (2026-12-24)
        out.append(
            f"**{name}** — 저희는 실물과 보관 상태를 볼 수 없어 먹어도 된다고 말씀드릴 수 없어요. "
            "포장의 소비기한과 보관 방법을 먼저 확인해 주세요. 언제 샀고 어디에 두었는지 모르면 드시지 않는 편이 좋아요."
        )
        return out
    if d["diet"] and _ZERO.search(name):
        out.append(
            f"**드셔도 되지만, 살이 안 찌는 {'아이스크림' if '아이스크림' in name else '간식'}은 아니에요.** 양을 정해 두고 드시는 조건으로 사세요."
        )
        lines = ["- " + x for x in zero_lines()]
        if "아이스크림" in name:
            lines.insert(
                0,
                "- **열량** — 한국소비자원이 시험한 저당·제로 아이스크림 11개는 1개에 57~201kcal였어요. 컵 모양은 일반 아이스크림보다 낮았고, 초코바 모양은 비슷했어요.",
            )
        out.append("\n".join(lines))
        out.append(
            "**포장에서 볼 것** — ① 한 개 열량 ② 포화지방 ③ 원재료에 '~톨'로 끝나는 이름이 앞쪽에 있는지\n\n"
            "말씀하신 제품이 무엇인지 몰라 그 제품의 열량은 말씀드리지 못해요."
        )
        return out
    head = stage_advice(pos) if pos else "값과 양이 맞으면 사셔도 괜찮아요."
    out.append(f"**{name}** — {head} {NO_TASTE}")
    if asked and (won := (bud.get("min") or (round(bud["max"] / 1.1) if bud.get("soft") else bud["max"]))):
        cmp_ = ""
        if p and p["per"]:
            mid = p["per"][2]
            cmp_ = f" 지금 쿠팡의 비슷한 상품은 100g당 {p['per'][0]:,}원~{p['per'][1]:,}원(가운데 {mid:,}원)이라, **{round(won / mid * 100 / 10) * 10:,}g 안팎**이면 비슷한 값이에요."
        out.append(
            f"**양으로 따져 보기** — {won:,}원짜리가 100g이면 100g당 {won:,}원, 150g이면 {round(won / 1.5):,}원이에요. 포장의 중량을 보세요.{cmp_}"
        )
    elif p:
        out.append(price_md(name, p))
    return out


ASK_WHAT = (
    "**어떤 식품인지 알려 주시면 같이 봐 드릴게요.**\n\n"
    "- **이름** — 포장에 적힌 그대로면 가장 좋아요\n- **값과 양** — 예: 4,500원, 120g\n- **몇 분이 언제 드실지**\n\n예: '말차 크림빵 4,500원'"
)

WHERE_APPS = (
    "- **CU** — 포켓CU 앱의 **재고조회**로 가까운 점포에 몇 개 있는지 볼 수 있어요. 자주 품절되는 상품은 예약구매도 있어요.\n"
    "- **GS25** — 우리동네GS 앱의 **상품찾기**로 가까운 매장에 재고가 있는지 볼 수 있어요.\n"
    "- **들어오는 시간** — 점포마다 달라 저희가 알 수 없어요. 자주 가는 점포에 물어보시는 게 가장 정확해요."
)

BAKERY = (
    "**어느 빵집의 어떤 빵인지 알려 주시면 비슷한 것을 찾아볼게요.** 맛은 저희가 먹어 보고 견준 자료가 없어, 빵 종류와 식감으로 찾아요.\n\n"
    "- **겉은 바삭, 버터 향** — 소금빵 · 크루아상\n- **쫄깃하고 담백** — 베이글 · 치아바타\n- **촉촉하고 부드러움** — 식빵 · 크림빵\n- **진한 버터 과자** — 휘낭시에 · 에그타르트\n\n"
    "가까운 빵집의 위치나 대기 시간은 아직 안내하지 못해요. 집으로 받는 빵은 바로 찾아 드릴 수 있어요."
)


def green_md(rows: list[dict], order: list[dict]) -> str:
    by = {r["name"]: r for r in rows}
    top = [by[o["name"]] for o in order if o["name"] in by] or rows
    first = top[0]
    lines = [
        f"**{first['name']}**일 가능성이 가장 커 보여요. 사진을 본 것은 아니라서 확실하지는 않아요."
        if order
        else "초록색 음료는 여러 가지라 하나로 말씀드리기 어려워요. 아래에서 비슷한 것을 골라 보세요.",
        "",
    ]
    lines += [f"{i}. **{r['name']}** — {r['note']} {r['watch']}" for i, r in enumerate(top[:5], 1)]
    return "\n".join(lines)


GREEN_ASK = "**불투명한 연두색**인지, **투명한 탄산**인지, **짙은 채소색**인지 알려 주시면 더 좁혀 드릴게요. 맛있는지는 입맛에 따라 달라서, 쌉싸름한 맛을 좋아하시면 말차라떼가 무난해요."


def pick_gifts(order: list[dict], looks: dict[str, dict | None]) -> list[dict]:
    """선물하기 쉬운 것 둘 + 요즘 관심이 늘어난 것 하나 — 표 순서(나누기·보관이 쉬운 것 먼저)와 검색 관심으로."""
    rows = {r["name"]: r for r in group("선물")}
    rank = {o["name"]: i for i, o in enumerate(order)}
    easy = sorted(["슈톨렌", "휘낭시에", "화과자"], key=lambda n: rank.get(n, 99))[:2]
    up = [o["name"] for o in order if o["name"] in ("머랭롤", "과일모찌")]
    return [dict(rows[n], easy=n in easy) for n in easy + up[:1]]


def alternatives(pos: dict | None) -> bool:
    return bool(pos) and pos["stage"] in ("over", "cooling")
