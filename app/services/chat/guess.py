"""'내 마음을 맞춰봐' — 짧게 묻고, 추측하고, 반응을 듣고 방향을 바꾸는 대화 (2026-12-17 사용자 승인 · claude/guess_my_mind_plan_2026-12-17.md).

- 많아야 두 번 묻고 첫 추측을 말한다. '질문하지 말고'면 바로 추측한다.
- 이 대화 안에서는 상품을 찾지 않는다. 손님이 '찾아줘'·'만드는 법'이라고 할 때만 기존 길로 넘긴다 (pass).
- '아니야'는 그 추측만 뺀다. '초콜릿은 싫어'처럼 직접 말한 것만 뺄 것으로 기억한다 — 이 대화가 끝나면 함께 지운다.
- 마음을 읽는다거나 음식이 기분을 낫게 한다고 말하지 않는다. 많이 힘들다는 말이면 놀이를 멈춘다.
- 알아듣는 일은 모두 규칙이다(AI 를 부르지 않는다). 새 부탁이면 놀이를 닫고 평소 길로 보낸다.
추측에 쓰는 음식과 성격은 data/guess_foods.csv.
"""

from __future__ import annotations

import csv
import re
import zlib
from functools import lru_cache
from pathlib import Path

from app.services.chat import guess_talk

PATH = Path(__file__).resolve().parents[3] / "data" / "guess_foods.csv"
MAX_ASK = 2  # 첫 추측 전에 묻는 수
MAX_TRY = 5  # 이만큼 빗나가면 후보를 보여 주고 고르게 한다

DIMS = {
    "hunger": ("meal", "snack"),
    "texture": ("crisp", "chewy", "soft"),
    "temp": ("hot", "cold"),
    "taste": ("sweet", "salty", "spicy", "sour", "mild"),
    "form": ("drink",),
}
DIM_OF = {v: d for d, vs in DIMS.items() for v in vs}
OPPOSITE = {
    "meal": "snack",
    "snack": "meal",
    "crisp": "soft",
    "soft": "crisp",
    "hot": "cold",
    "cold": "hot",
    "sweet": "salty",
    "salty": "sweet",
    "spicy": "mild",
    "mild": "spicy",
    "sour": "salty",
}
SAY = {
    "meal": "든든한",
    "snack": "가볍게 먹는",
    "crisp": "바삭한",
    "chewy": "쫄깃한",
    "soft": "부드러운",
    "hot": "따뜻한",
    "cold": "시원한",
    "sweet": "달콤한",
    "salty": "짭짤한",
    "spicy": "매콤한",
    "sour": "새콤한",
    "mild": "순한",
    "drink": "마시는",
}
WORDS = {
    "snack": r"배(?:는|가|도)?\s*(?:별로\s*)?(?:안\s*고[프픈파]|불러|부른|부르)|고프지\s*(?:는|도)?\s*않|입이\s*심심|간식|군것질|주전부리|디저트|가볍게|가벼운",
    "meal": r"든든|배\s*(?:가|는)?\s*(?:많이\s*|너무\s*)?고[프픈파]|끼니|한\s*끼|식사|밥\s*(?:먹|종류)",
    "crisp": r"바삭|아삭",
    "soft": r"부드|녹는|촉촉|말랑|폭신",
    "chewy": r"쫄깃|쫀득|쫄깃|질겅",
    "cold": r"더워|더운|덥다|차가|차갑|시원|찬\s*(?:거|것|음식)",
    "hot": r"춥|추워|추운|따뜻|따끈|뜨끈|뜨거|뜨뜻|국물",
    "sweet": r"달콤|달달|달짝|(?<![가-힣])단\s*(?:거|것|걸|건|맛|쪽|음식)|달게|달(?=지)",
    "salty": r"짭짤|짭쪼|짭조|(?<![가-힣])짠\s*(?:거|것|걸|건|맛|쪽)|짜게|(?<![가-힣])짜(?=지)",
    "spicy": r"얼큰|매콤|매운|얼얼|화끈|맵게|맵(?=지)|칼칼|자극적(?!이지)",
    "sour": r"새콤|상큼|시큼",
    "drink": r"마시|마실|음료",
    "mild": r"담백|순한|순하|삼삼|자극적이지\s*않|자극\s*없",
}
_RX = {k: re.compile(v) for k, v in WORDS.items()}
_AFTER_NOT = re.compile(
    r"^[가-힣]{0,2}\s*(?:거|건|것|걸|맛|쪽|음식)?(?:은|는|이|가|도)?\s*(?:(?:자체(?:가|도|는)?|아예|정말|진짜)\s*)?(?:싫|말고|빼|아니|아닌|별로|못\s*먹|안\s*(?:좋|먹|당))|"
    r"^[가-힣]?지\s*(?:는|도|만)?\s*(?:않|말|안)"
)

_THAN = re.compile(
    r"^[가-힣]{0,2}\s*(?:거|건|것|걸|맛|쪽|음식)?\s*(?:보다|보단)"
)  # '바삭한 것보다' — 바삭한 쪽이 아니다
_CHEW = re.compile(r"씹는\s*(?:재미|맛|느낌)|씹히는|씹을\s*(?:거|것)")
_CLASH = {
    "sweet": ("달콤한 향은 좋지만 진한 단맛은 싫다", "너무 달지 않게", "단맛은 아예 빼 줘"),
    "spicy": ("매콤한 건 좋지만 많이 매운 건 싫다", "너무 맵지 않게", "매운맛은 아예 빼 줘"),
    "salty": ("짭짤한 건 좋지만 많이 짠 건 싫다", "너무 짜지 않게", "짠맛은 아예 빼 줘"),
}
_OBJ = re.compile(r"먹고|당기|땡기|마음|(?<![가-힣])맘|기분|생각|입맛|메뉴|음식|취향|내가|나를|뭔지|뭐게")
_VERB = re.compile(
    r"(?<!에)(?<!에 )(?:알아\s*)?(?:맞춰|맞혀|맞추어|맞히어)\s*(?:봐|볼래|보세요|보아|볼까|줘|줄래|주세요|봐줘|보시지)?(?:요)?|맞[추히](?:기|면)"
)
_START2 = re.compile(
    r"(?:내|오늘|나의)\s*(?:오늘\s*)?입맛\s*(?:좀\s*)?찾아|(?:내가|나)\s*(?:지금\s*)?(?:뭐|뭘|무엇을?)\s*(?:가\s*)?(?:먹고\s*싶게|먹고\s*싶은지|당기게)|음식\s*스무고개|"
    r"(?:뭐|뭘|무엇을?)\s*(?:가\s*|를\s*)?먹(?:고\s*싶은지|을지|어야\s*할지)\s*(?:도\s*|를\s*)?(?:나도\s*)?(?:잘\s*)?모르겠"
)
# '내가 무얼 먹고 싶을까?'·'나 뭐 먹고 싶어 하는 것 같아?'·'내 속마음 알아?' — '맞혀봐'라고 하지 않아도 같은 말 (사용자 화면)
_GUESS_ME = re.compile(
    r"(?:내가|나는|난|나)\s*(?:지금\s*|오늘\s*)?(?:뭐|뭘|무얼|무엇|무슨|뭔).{0,10}(?:먹고\s*싶|당기|당길|땡기|땡길|좋아하|생각).{0,12}"
    r"(?:까|같아|같니|같냐|알아|알겠|게)(?:요)?\s*[?!.~]*$|"
    r"(?:내|나의)\s*(?:속마음|마음|속|취향|입맛)\s*(?:을|이|은)?\s*(?:알아|알겠|읽어|뭘까|뭐게|어떤\s*것\s*같아)|독심술|"
    r"(?:내가|나)\s*먹고\s*싶은\s*(?:게|거|건|음식이?)\s*(?:뭘까|뭐게|뭐일까|뭐\s*같아)"
)
# '오늘 뭐 먹지?' — 무엇을 먹을지 못 정한 말
_WHAT_EAT = re.compile(
    r"^(?:나\s*|우리\s*)?(?:오늘|지금|이따|저녁에?|점심에?|아침에?)?\s*(?:은\s*)?(?:뭐|뭘|무얼)\s*먹(?:지|을까|으면\s*좋을까|어야\s*하나)(?:요)?\s*[?!.~]*$"
)
_YOU_TRY = re.compile(
    r"^(?:글쎄\s*)?(?:(?:네가|니가|너가|너는|넌)\s*(?:보기|생각하기)(?:엔|에는|에)?\s*)?(?:내가\s*)?(?:뭐|뭘|무얼|뭔).{0,4}(?:같아|같은데|까|게)(?:요)?\s*[?!.~]*$|"
    r"너부터|네가\s*(?:먼저|골라|정해|말해)|먼저\s*말해|한\s*번\s*(?:해|말해|골라)\s*봐|^(?:해|말해)\s*봐"
)
_HINT = re.compile(r"힌트\s*(?:를\s*)?(?:줄까|필요|원해|달라|더)")
_HOW = re.compile(r"어떻게\s*(?:맞|알|할)|진짜\s*(?:맞|알)|맞출\s*수\s*(?:있|없)|맞힐\s*수\s*(?:있|없)")
_LIST = re.compile(r"(?:뭐가|뭐|어떤\s*게|어떤\s*거)\s*(?:있는데|있어|있니|있나|있지)")
# 음식 이름이 있어도 그 음식을 고른 게 아니라 묻는 말
_ABOUT_FOOD = re.compile(
    r"보관|손질|유행|칼로리|열량|효능|가격|시세|얼마|차이|언제|제철|어떻게|뭐야|무엇|왜\s|조건|배송"
)
_BORED = re.compile(
    r"^(?:아\s*|나\s*)?(?:너무\s*)?(?:심심(?:해|하다|한데)(?:\s*놀아\s*줘)?|놀아\s*줘|(?:나랑\s*)?놀자)[요~!.\s]*$"
)
_NO_ASK = re.compile(r"(?:질문|묻지|물어보지|물어)\s*(?:은|는|도)?\s*(?:하지\s*)?(?:말|마|없이|금지)")
_STOP = re.compile(
    r"그만|^(?!.*(?:말|답|대답)\s*(?:은\s*)?안).*안\s*(?:할래|해)(?:요)?\s*$|다른\s*(?:이야기|얘기|말)|재미\s*없|됐어|관두|관둘|끝낼|^\s*끝\s*[.!]*$"
)
_HEAVY = re.compile(r"우울|외로|외롭|눈물|울고\s*싶|살기\s*싫|너무\s*힘들|힘들어\s*죽|사라지고\s*싶|무기력")
_TIRED = re.compile(r"지쳤|지친|피곤|귀찮|힘들|고단")
_WHY = re.compile(r"왜\s|왜\?|^왜|어떻게\s*(?:알|맞)|근거")
_DISH = re.compile(
    r"^[가-힣]{1,8}(?:탕|찌개|국수|라면|쫄면|냉면|볶음밥|덮밥|국밥|찜|볶음|구이|전골|조림|튀김|빵|과자|떡|죽|케이크|버거|주스|라떼|빙수|파이|만두|회|수프|스프|차|에이드)$"
)
_KINDS = ("과자", "과일", "고기", "튀김", "채소", "견과", "해산물", "면", "빵", "떡", "밥")
_DUNNO = re.compile(r"^음+[\s.~]*$|둘\s*다|모르겠|몰라|글쎄|잘\s*모|아무거나|상관\s*없|다\s*좋")
_LEAVE = re.compile(r"^.*?(?:그만(?:하고|두고)|(?:됐고|됐으니까?|말고)\s*,?)\s*")
_RECAP = re.compile(r"조건.{0,12}(?:말해|알려|정리|뭐|뭔|불러)|(?:내가|나)\s*뭐(?:라고|랬)")
_EFFECT = re.compile(r"(?:기분|건강|피로|몸).{0,8}(?:좋아질|좋아지|나아|풀릴|풀려|낫)")
_NTH = re.compile(r"(?:([첫두세])\s*번째|([1-3])\s*번)")
_TASTE_WORD = re.compile(
    r"(?:바삭|아삭|달콤|달달|짭짤|매콤|얼큰|칼칼|새콤|상큼|촉촉|쫀득|말랑|담백|시원|따뜻|뜨끈|순)(?:하고|한)(?:게|걸|거|것|걸로)?|"
    r"(?:부드럽|차갑|맵|달)고|(?:부드러운|차가운|매운|단|짠|단짠)(?:게|걸|거|것)?|맛(?:이|으로)?|쪽(?:으로)?"
)
_OPPO = re.compile(r"(?:완전|정)?\s*반대")
_CLOSE = re.compile(r"가까워|가깝|비슷|거의|아깝|근접")
_MISS = re.compile(r"아니|아냐|틀렸|땡|안\s*맞|맞지\s*않|다른\s*거|다른\s*것|별로|노노|^ㄴㄴ|싫어")
_YES = re.compile(
    r"^(?:오+|와+|우와|헐|어)?[,!.\s]*(?:정답|맞아|맞았|맞췄|맞혔|딩동댕|그거야|그거네|바로\s*그거|빙고|좋아|좋네|응|네(?![가-힣])|ㅇㅇ|그래|대박|어떻게\s*알았)"
)
_FIND = re.compile(r"찾아|추천|골라\s*(?:줘|주)|살\s*(?:거|것|래|수)|사고\s*싶|사\s*줘|파는|상품|구매|주문")
_COOK = re.compile(r"(?:만드는|끓이는|굽는|볶는)\s*(?:법|방법)|레시피|만들(?:어|래|고\s*싶|까|자)|해\s*먹")
_WON = re.compile(
    r"(?:\d[\d,]*\s*(?:만|천)?\s*(?:\d\s*천\s*)?원|\d+\s*만)\s*(?:이하|미만|안쪽|안으로|안에서|이내|정도|대)?"
)
_FILLER = re.compile(  # 낱말째 맞을 때만 뺀다 — '만두'의 '만', '수박'의 '수'를 지우지 않게
    r"(?:(?:그냥|이제|그러면|그럼|그걸로|걸로|그거|그것|이거|이것|저거|아무거나|아무|하나|상품|조건|됐고|됐어|먹을|먹고|마실|마시고|사고|살|살래|사줘|"
    r"싶은|싶어|싶네|있는|수|좀|제발|내가|나|나는|찾아|찾아봐|추천|골라|보여|해|줘|주세요|줄래|파는|구매|주문|얼마|얼마야|거|것|걸|게|음식|간식|집에서|직접|"
    r"맞아|응|네|좋아|일단|아니|다|당겨|땡겨|먹자|제일|가장|(?:두|세|네|\d)개|종류)(?:을|를|은|는|이|가|로|도|만|요)?|"
    r"추천해(?:줘|주세요)?|찾아(?:줘|주세요)|골라(?:줘|주세요)|보여(?:줘|주세요))"
)
_ATE = re.compile(
    r"\s*(?:이|가|을|를)?\s*(?:먹고\s*싶(?:어|었어|다|네)|어때|괜찮네|괜찮다|좋다|좋네|좋아|끌려|당겨|땡겨|당기네|이야|야|이요|요|이네|네)?[요\s!?.~]*$"
)
_AVOID = re.compile(
    r"(?<![가-힣])(?P<w>[가-힣]{2,8}?|[면밥떡빵국콩])(?:은|는|이|가|도|을|를)?\s*(?:(?:너무|오늘은?|지금은?)\s*)?(?:싫|말고|빼|아닌|아니|못\s*먹|안\s*(?:먹|당|땡|끌)|별로|질렸|제외)"
)
_NOT_AVOID = {
    "그거",
    "그건",
    "이거",
    "이건",
    "저거",
    "그것",
    "이것",
    "그쪽",
    "그게",
    "질문",
    "그런",
    "진짜",
    "정말",
    "지금",
    "오늘",
    "완전",
    "전혀",
    "먹기",
    "고르기",
    "하기",
    "말하기",
    "둘다",
    "자체",
    "조건",
}


@lru_cache(maxsize=1)
def foods() -> tuple[dict, ...]:
    with PATH.open(encoding="utf-8", newline="") as fh:
        return tuple(
            {
                "name": r["name"],
                "query": r["query"],
                "tags": tuple(r["tags"].split()),
                "contains": tuple(x for x in r["contains"].split("|") if x),
                "cook": r["cook"] == "1",
                "must": r["must"] or re.escape(r["name"]),  # 상품명에 있어야 하는 말
            }
            for r in csv.DictReader(fh)
        )


def _food(name: str | None) -> dict | None:
    return next((f for f in foods() if f["name"] == name), None)


def _ye(word: str) -> str:
    """'쿠키예요'·'자몽이에요'"""
    c = word[-1]
    return word + ("이에요" if "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 else "예요")


def starts(text: str) -> bool:
    t = (text or "").strip()
    if not t or len(t) > 45 or re.search(r"추천|레시피|만드는|\d\s*원", t):
        return False
    return bool(
        _START2.search(t)
        or _BORED.match(t)
        or _GUESS_ME.search(t)
        or _WHAT_EAT.match(t)
        or (_OBJ.search(t) and _VERB.search(t))
    )


# 2026-12-22 측정: 놀이가 대화를 붙잡았다 — '요즘 뜨는 식품 뭐 있어?'·'밀키트로 한 끼 해결하고 싶어'·'배송비 포함 1만 5천 이하'를
#   힌트로 읽었다. 맛·식감 힌트가 아니라 **다른 일을 부탁한 말**이면 놀이를 조용히 닫고 그 부탁을 받는다.
_OTHER_TASK = re.compile(
    r"(?:밀키트|간편식|즉석식품|냉동식품|도시락)\S{0,3}\s*.{0,12}(?:해결|때우|때울|먹고\s*싶|찾|볼래|보여|살|주문)|배송비|"
    r"없으면\s*.{0,16}없다고|(?:식단|장보기|장\s*볼)|메인\S{0,3}\s*.{0,10}(?:곁들|반찬|사이드)"
)


def away(text: str) -> bool:
    """놀이 중에 나온 새 부탁인가 — 뜨는 식품 · 끼니 짜기 · 밀키트 · 구매 조건."""
    from app.services.chat import hot, meal_talk, trend_snack

    t = " ".join((text or "").split())
    if not t or starts(t) or _LEAVE.match(t) and _FIND.search(t) or _STOP.search(t):
        return False
    from app.services.chat import broad_ask

    return bool(
        _OTHER_TASK.search(t)
        or hot.is_hot_request(t)
        or trend_snack.asked(t)
        or meal_talk.start(t)
        or broad_ask.read(t)
    )


def active(state: dict) -> dict | None:
    g = state.get("guess")
    return (
        {**_state(""), **g} if isinstance(g, dict) and g.get("step") else None
    )  # 예전 모양으로 저장된 대화도 이어진다


def read(text: str) -> dict:
    """말에서 읽은 맛·식감·온도. want 원하는 것 / nots 싫은 것 / less '너무 달지 않게' / avoid 빼 달라고 직접 말한 재료·음식."""
    t = text or ""
    want: dict[str, list[str]] = {}
    nots: list[str] = []
    less: list[str] = []
    less_than: list[str] = []
    for val, rx in _RX.items():
        for m in rx.finditer(t):
            before, after = t[max(0, m.start() - 5) : m.start()], t[m.end() :]
            if val == "hot" and m.group() == "국물" and "시원" in before:
                want.pop("temp", None)  # '시원한 국물' 은 차가운 음식이 아니다
            if val == "meal" and _RX["snack"].search(t):
                continue
            if _THAN.search(after):
                less_than.append(val)
            elif re.search(r"덜\s*$", before) or re.search(r"너무\s*$", before) and _AFTER_NOT.search(after):
                less.append(val)
            elif re.search(r"안\s*$", before) or _AFTER_NOT.search(after):
                nots.append(val)
            elif val not in want.get(DIM_OF[val], []):
                want.setdefault(DIM_OF[val], []).append(val)
    avoid = [
        m["w"]
        for m in _AVOID.finditer(t)
        if m["w"] not in _NOT_AVOID
        and not m["w"].endswith(("지", "데", "하기", "가기", "먹기", "자기"))
        and (_food(m["w"]) or not re.search(r"(?:아닌|아니)$", m.group()))  # '이번에도 아니야' 는 재료 이름이 아니다
        and not any(rx.search(m["w"] + " ") for rx in _RX.values())
        and not m["w"].endswith("건")
    ]
    like = [
        k
        for k in _KINDS
        if re.search(rf"(?<![가-힣]){k}(?:이|가|은|는|도|을|를|류|로)?(?=[\s!?.,~]|$)", t)
        and not {k, k + "류"} & set(avoid)
    ]
    won = m.group().strip() if (m := _WON.search(t)) else None
    return {"want": want, "nots": nots, "less": less, "avoid": avoid, "like": like, "won": won, "than": less_than}


def _merge(g: dict, got: dict) -> dict:
    """새로 말한 것이 앞에서 말한 것보다 먼저다."""
    want = {d: left for d, vs in g["want"].items() if (left := [v for v in vs if v not in got.get("than", [])])}
    want = {**want, **got["want"]}
    said = {v for vs in got["want"].values() for v in vs}
    nots = list(dict.fromkeys([*(x for x in g["nots"] if x not in said), *got["nots"]]))
    want = {d: left for d, vs in want.items() if (left := [v for v in vs if v not in nots])}
    names = {f["name"] for f in foods()}
    return dict(
        g,
        want=want,
        lean={d: vs for d, vs in g["lean"].items() if d not in want},
        fresh=list(got["want"]) or g["fresh"],
        nots=nots,
        like=got["like"] or [k for k in g["like"] if k not in got["avoid"]],
        won=got["won"] or g["won"],
        less=list(dict.fromkeys([*g["less"], *got["less"]])),
        out=list(dict.fromkeys([*g["out"], *(w for w in got["avoid"] if w in names)])),
        avoid=list(dict.fromkeys([*g["avoid"], *(w for w in got["avoid"] if w not in names or w == "초콜릿")])),
    )


def _blocked(f: dict, g: dict) -> bool:
    return (
        f["name"] in g["out"]
        or (g["cook"] and not f["cook"])
        or f["name"] in g["shown"]
        or any(v in f["tags"] for v in g["nots"])
        or any(
            w in f["name"] or any(w in c or c in w for c in f["contains"] if len(c) > 1 or c == w) for w in g["avoid"]
        )
    )


def _score(f: dict, g: dict) -> int:
    n = 0
    for dim, vals in g["want"].items():
        hit = sum(v in f["tags"] for v in vals)
        by = 2 if dim in g["fresh"] else 1  # 방금 말한 힌트가 앞의 것보다 무겁다
        n += by * (2 * hit if hit else (-3 if dim == "form" or any(v in f["tags"] for v in DIMS[dim]) else -1))
    for dim, vals in g["lean"].items():
        # '완전 반대'에서 온도는 가장 먼저 느껴지는 차이 — 같은 온도로 다시 가지 않는다.
        # '가까워'에서는 온도를 묶지 않는다: 새 힌트(새콤한 거)가 이겨야 한다 (2026-12-18)
        miss = -10 if dim == "temp" and g.get("flip") else -3
        n += 2 if any(v in f["tags"] for v in vals) else (miss if any(v in f["tags"] for v in DIMS[dim]) else -1)
    if g["like"]:
        n += 5 if any(k in f["contains"] for k in g["like"]) else -5
    if "drink" in f["tags"] and "form" not in g["want"]:
        n -= 4  # 먹고 싶은 것을 묻는 중이면 마실 것은 뒤로
    return n + (1 if "sweet" in g["less"] and "mild" in f["tags"] else 0)


def ranked(g: dict) -> list[dict]:
    """말한 조건에 맞는 순서. 같은 점수면 대화마다 다르게 섞는다."""
    return sorted(
        (f for f in foods() if not _blocked(f, g)),
        key=lambda f: (-_score(f, g), zlib.crc32(f"{g['seed']}{f['name']}".encode())),
    )


def _three(g: dict) -> list[str]:
    """서로 다른 후보 셋."""
    left, out = ranked(g), []
    while left and len(out) < 3:
        used = {t for f in out for t in f["tags"]}
        best = min(left[:12], key=lambda f: (len(used & set(f["tags"])), left.index(f)))
        out.append(best)
        left.remove(best)
    return [f["name"] for f in out]


def _named(t: str, g: dict) -> dict | None:
    """손님이 스스로 말한 음식 이름. '우동은 아닌데'·'감자칩보다'는 아니다."""
    flat = re.sub(r"\s+", "", t)
    for f in sorted(foods(), key=lambda f: -len(f["name"])):
        name = re.sub(r"\s+", "", f["name"])
        at = flat.find(name)
        if at < 0 or (len(name) == 1 and not re.match(rf"^{name}(?:이|요|!|\?|\.|$)", flat)):
            continue
        if not re.match(r"(?:은|는|이|가|도)?(?:말고|빼|싫|아닌|아니|별로|보다|질렸)", flat[at + len(name) :]):
            return f
    if re.match(r"^(?:맞아|응|네)?[,.!\s]*죽(?:이|\s|!|\?|$)", t):
        return _food("채소죽")
    return None


def _state(seed: str) -> dict:
    return {
        "step": "ask",
        "asked": 0,
        "tries": 0,
        "unk": 0,
        "noask": False,
        "last": None,
        "want": {},  # 손님이 말한 것
        "lean": {},  # '가까워'·'완전 반대'에서 짐작한 쪽 — 말한 조건으로 부르지 않는다
        "fresh": [],
        "shown": [],
        "nots": [],
        "less": [],
        "like": [],
        "won": None,
        "off": 0,  # 놀이와 상관없는 말이 이어진 수
        "cook": False,
        "avoid": [],
        "out": [],
        "seed": zlib.crc32(seed.encode()) % 100_000,
    }


def _say(g: dict, md: str, chips: list[str]) -> dict:
    return {"kind": "say", "md": md, "chips": chips, "guess": g}


def _ask_or_guess(g: dict, lead: str = "") -> dict:
    want = g["want"]
    if not g["noask"] and g["asked"] < MAX_ASK and g["tries"] == 0:
        if "hunger" not in want and len(want) < 2 and not g["asked"]:  # 같은 질문을 되풀이하지 않는다
            g = dict(g, asked=g["asked"] + 1)
            return _say(
                g,
                f"{lead}지금 **배를 든든히 채우고 싶은 쪽**인가요, **배는 안 고픈데 맛있는 게 당기는 쪽**인가요?",
                ["배를 든든히 채우고 싶어", "배는 안 고픈데 뭔가 당겨", "질문하지 말고 맞혀봐"],
            )
        if want.get("hunger") == ["meal"] and not {"temp", "taste", "texture"} & set(want):
            g = dict(g, asked=g["asked"] + 1)
            return _say(
                g,
                f"{lead or '든든한 한 끼군요. '}**따뜻하고 순한 맛**, **얼큰하고 매콤한 맛**, **바삭하게 씹는 맛** 중에는 어느 쪽이 당기세요?",
                ["따뜻하고 순한 거", "얼큰하고 매콤한 거", "바삭한 거"],
            )
        if want.get("hunger") == ["snack"] and "texture" not in want and len(want) < 2:
            g = dict(g, asked=g["asked"] + 1)
            return _say(
                g,
                f"{lead or '그럼 한 끼보다는 입이 즐거운 쪽이겠네요. '}**바삭하게 씹는 맛**과 **부드럽게 녹는 맛** 중에는 어느 쪽이 더 당기세요?",
                ["바삭한 거", "부드러운 거", "시원한 거"],
            )
    return _guess(g, lead)


def _guess(g: dict, lead: str = "") -> dict:
    left = ranked(g)
    if g["tries"] >= MAX_TRY or not left:
        return _choices(g, "제가 졌어요. ")
    f, first = left[0], g["tries"] == 0
    g = dict(g, step="guess", last=f["name"], tries=g["tries"] + 1, unk=0)
    order = sorted(g["want"], key=lambda d: (d not in g["fresh"], d == "hunger"))
    fits = [SAY[v] for d in order for v in g["want"][d] if v in f["tags"]]
    why = f"{'·'.join(fits[:2])} 쪽이라면 " if fits and "쪽" not in lead else ""
    head = "제 첫 추측은 " if first else "이번에는 "
    ask = "맞혔나요? 아니면 '더 달게', '따뜻한 거'처럼 힌트를 하나만 주세요." if first else "이번엔 어때요?"
    return _say(
        g,
        f"{lead}{why}{head}**{_ye(f['name'])[: len(f['name'])]}**{_ye(f['name'])[len(f['name']) :]}. {ask}",
        ["정답!", "비슷한데 아니야", "완전 반대", "잘 모르겠어"],
    )


def _choices(g: dict, lead: str) -> dict:
    names = _three(g)
    if not names:
        return {
            "kind": "end",
            "md": "빼 달라고 하신 것을 모두 지켰더니 떠오르는 음식이 없어요. 드시고 싶은 음식 이름을 알려 주시면 바로 찾아볼게요.",
        }
    g = dict(g, step="guess", last=None, unk=0, shown=[*g["shown"], *names][-12:])
    return _say(
        g, f"{lead}서로 다른 후보를 놓아 볼게요. 이 중에 끌리는 게 있나요? 다른 음식 이름을 말씀하셔도 돼요.", names
    )


def _hit(g: dict, name: str, guessed: bool, cook: bool) -> dict:
    g = dict(g, step="hit", last=name, unk=0)
    md = f"{'맞혔네요!' if guessed else '찾았네요!'} 오늘은 **{name}** 쪽이군요."
    if g["less"]:
        md += f" 너무 {SAY[g['less'][0]]} 것은 피하고 싶다는 말씀도 들었어요. 다만 맛의 세기는 상품명만으로 확인하기 어려워요."
    if g["won"]:
        md += f" 예산({g['won']})도 기억해 둘게요."
    md += " 살 수 있는 상품을 찾아볼까요" + (", 아니면 만드는 법을 볼까요?" if cook else "?")
    return _say(g, md, [f"{name} 찾아줘", *([f"{name} 만드는 법"] if cook else []), "다시 맞혀봐"])


def _pass(g: dict, text: str, name: str, cook: bool) -> dict:
    f = _food(name)
    q = f["query"] if f else name
    if cook and f and not f["cook"]:
        return _say(
            dict(g, step="hit", last=name),
            f"**{name}**{_un(name)} 집에서 만드는 법을 안내하기 어려워요. 상품으로 찾아볼까요, 아니면 만들 수 있는 다른 음식을 맞혀 볼까요?",
            [f"{name} 찾아줘", "집에서 만들 수 있는 다른 거"],
        )
    if cook:
        return {"kind": "pass", "text": f"{name} 만드는 법", "avoid": [], "note": None}
    won = m.group().strip() if (m := _WON.search(text)) else g["won"]
    won = f"{won} " if won else ""
    note = None
    if g["step"] != "hit" and name not in re.sub(r"\s+", "", text):
        note = f"제 추측인 **{name}** 쪽으로 찾았어요."
    if g["less"]:
        more = f"'너무 {SAY[g['less'][0]]} 것은 싫다'는 조건은 상품명만으로 확인하지 못해요. 판매처 설명에서 봐 주세요."
        note = f"{note} {more}" if note else more
    avoid = [w for w in g["avoid"] if w not in name]
    return {"kind": "pass", "text": f"{q} {won}추천해 줘", "avoid": avoid, "note": note}


def step(text: str, state: dict, seed: str = "", known=None, reader=None) -> dict | None:
    """None = 놀이와 상관없는 말. {"kind": "say"|"end"|"pass"|"close"} — close 는 놀이를 닫고 같은 말을 평소 길로 보낸다."""
    t = (text or "").strip()
    g = active(state)
    if not t:
        return None
    again = g is not None and re.search(r"다시\s*(?:한\s*번\s*)?맞", t)
    if g is not None and not again and (_GUESS_ME.search(t) or _YOU_TRY.search(t)):
        # 놀이 중에 '내가 무얼 먹고 싶을까?' — 처음부터 다시 묻지 않고 바로 추측한다
        out = [*g["out"], g["last"]] if g["last"] else g["out"]
        return _guess(dict(_merge(g, read(t)), noask=True, out=out, step="ask"), "음, 제 생각에는요. ")
    if again or starts(t):
        tired = "오늘은 고르는 일도 귀찮으실 수 있겠네요. " if _TIRED.search(t) else ""
        g = _merge(dict(_state(f"{seed}{len(state.get('turns') or [])}"), noask=bool(_NO_ASK.search(t))), read(t))
        if g["noask"]:
            return _guess(g, "질문 없이 바로 갈게요. ")
        lead = (
            "좋아요, 다시 해 볼게요. "
            if again
            else (
                "그럼 음식 맞히기 한 판 할까요? "
                if _BORED.match(t)
                else "같이 정해 볼까요? "
                if _WHAT_EAT.match(t)
                else "마음을 정확히 읽을 수는 없지만, 드시고 싶은 음식이라면 같이 찾아볼 수 있어요. "
                if re.search(r"마음|맘|기분|생각", t)
                else "좋아요, 한번 맞혀 볼게요. "
            )
        )
        return _ask_or_guess(g, tired or lead)
    if g is None:
        return None
    if _HEAVY.search(t):
        return {
            "kind": "end",
            "md": "많이 힘드셨군요. 맞히기는 여기서 멈출게요. 지금은 쉬셔도 괜찮아요. "
            "혼자 견디기 어려우면 가까운 사람이나 상담 전문가에게 이야기해 주세요. 드실 것이 필요하면 편하게 말씀해 주세요.",
        }
    if not re.search(r"[가-힣A-Za-z0-9]", t):  # 'ㅋㅋㅋ'·'ㅠㅠ'
        return _say(
            g,
            "웃으셨다면 절반은 성공이네요. 힌트를 하나만 더 주세요."
            if "ㅋ" in t or "ㅎ" in t
            else "힌트를 하나만 더 주세요.",
            ["달콤한 거", "따뜻한 거", "그만할래"],
        )
    if (m := _LEAVE.match(t)) and _FIND.search(t[m.end() :]) and len(_rest(t[m.end() :])) >= 2:
        return {"kind": "close", "text": t[m.end() :].strip()}  # '그만하고 사과 찾아줘'
    if t in guess_talk.DROP:
        return _guess(dict(g, lean=guess_talk.DROP[t], noask=True), "좋아요, 그건 빼고 남은 쪽에서 골라 볼게요. ")
    if (
        (k := guess_talk.kind(t, strong=True))
        and not (k == "impossible" and _FIND.search(t))
        and (ans := guess_talk.react(k, g, t))
    ):
        return ans
    if _STOP.search(t):
        return {"kind": "end", "md": "네, 여기까지 할게요. 다른 이야기도 편하게 해 주세요."}
    if _RECAP.search(t):
        return _say(g, recap(g), [f"{g['last']} 찾아줘", "다른 거"] if g["last"] else ["일단 맞혀봐", "그만할래"])
    if _EFFECT.search(t):
        return _say(
            g,
            "먹으면 기분이나 몸이 나아진다고 말씀드릴 근거는 없어요. 말씀하신 입맛에 가까운 음식을 찾는 중이에요."
            + (f" **{g['last']}** 쪽은 어떠세요?" if g["last"] else ""),
            ["좋아", "다른 거", "그만할래"] if g["last"] else ["일단 맞혀봐", "그만할래"],
        )
    if _HINT.search(t):
        return _say(
            g, "네, 하나만 주세요! 맛, 식감, 온도 중에 아무거나 좋아요.", ["달콤한 거", "바삭한 거", "따뜻한 거"]
        )
    if _HOW.search(t) and not _YES.search(t):
        return _say(
            g,
            "마음을 읽는 건 아니고, 말씀해 주신 힌트에 가까운 음식을 떠올려 볼게요. 빗나가면 힌트를 받아 방향을 바꾸고요.",
            ["일단 맞혀봐", "달콤한 거", "따뜻한 거"],
        )
    if _LIST.search(t):
        return _choices(g, "이런 쪽은 어떠세요? ")
    named = _named(t, g)
    if (
        named is None
        and guess_talk.facts(t)
        and not re.search(r"찾아|추천|골라|보여", t)
        and (re.search(r"^(?:이|그|저)\s*(?:거|건|음식)|^(?:이거|그거)", t) or len(_rest(t)) <= 8)
    ):
        return guess_talk.about_facts(g)
    if _ABOUT_FOOD.search(t) and not _FIND.search(t) and not _COOK.search(t) and len(t) > 4:
        if named is None and len(_rest(t)) >= 4:  # '지구는 왜 둥글어' — 식품 질문인지 AI 가 가른다
            k, tags = guess_talk.read(reader, t, g["last"])
            if k not in (None, "new_request", "unclear", "hint") and (ans := guess_talk.react(k, g, t, tags)):
                return ans
        if named or len(_rest(t)) >= 4:
            return {"kind": "close"}  # '사과는 어떻게 보관해?'·'두바이 초콜릿 아직 유행이야?'
    if named is None and g["last"] is None and g["shown"] and (m := _NTH.search(t)):
        n = "첫두세".find(m[1]) if m[1] else int(m[2]) - 1
        named = _food(g["shown"][-3:][n]) if n < len(g["shown"][-3:]) else None
    got = read(t)
    heard = bool(got["want"] or got["nots"] or got["avoid"] or got["like"])
    fine = (
        bool(got["less"] or got["won"]) and not heard
    )  # '너무 달지 않은 걸로 5천 원 이하' — 방향은 그대로, 조건만 더한다
    heard = heard or bool(got["less"])
    if clash := next((v for vs in got["want"].values() for v in vs if v in got["nots"] and v in _CLASH), None):
        mean, mild, none = _CLASH[clash]  # '달콤하지만 단 건 싫어' — 잘못 들은 것으로 치지 않고 뜻을 묻는다
        return _say(dict(_merge(g, dict(got, nots=[])), unk=0), f"**{mean}**는 뜻일까요?", [mild, none])
    if _CHEW.search(t) and not got["want"].get("texture") and not got["nots"] and not named:
        return _say(
            dict(_merge(g, got), unk=0),
            "씹는 재미가 중요하군요. **쫄깃한 쪽**과 **바삭한 쪽** 중에는 어디에 가까우세요?",
            ["쫄깃한 거", "바삭한 거"],
        )
    if not (named or heard or got["won"] or _FIND.search(t) or _COOK.search(t) or _VERB.search(t)):
        if t in ("포근한 집밥", "강렬한 야식") and (ans := guess_talk.react("home" if "집밥" in t else "strong", g, t)):
            return ans
        if (k := guess_talk.kind(t)) and (ans := guess_talk.react(k, g, t)):
            return ans
    if _VERB.search(t) and not got["avoid"]:  # '모르겠어. 네가 맞혀봐'·'일단 맞혀봐'
        return _guess(dict(_merge(g, got), noask=True), "그럼 제가 먼저 맞혀 볼게요. ")
    if _COOK.search(t) and "다른" in t:
        out = [*g["out"], g["last"]] if g["last"] else g["out"]
        return _guess(dict(_merge(g, got), cook=True, out=out, step="ask"), "집에서 만들 수 있는 걸로 바꿔 볼게요. ")

    if _COOK.search(t) and (named or g["last"]) and (named or len(_rest(t, _COOK)) < 2):
        name = named["name"] if named else g["last"]
        return _pass(g, t, name, True)
    if _COOK.search(t) and len(_rest(t, _COOK)) < 2:
        return _ask_or_guess(dict(_merge(g, got), cook=True), "좋아요, 집에서 만들 수 있는 쪽으로 볼게요. ")
    if _FIND.search(t):
        if named:
            return _pass(_merge(g, got), t, named["name"], False)
        if g["step"] == "hit" and g["last"] and len(_rest(t)) < 2:
            return _pass(_merge(g, got), t, g["last"], False)
        if not heard and len(_rest(t)) >= 2:
            return {"kind": "close"}  # '사과 추천해 줘' 같은 새 부탁
        g = _merge(g, got)
        if re.search(r"(?:두|세|네|[2-5])\s*(?:개|가지|종류)|몇\s*(?:개|가지)", t) and not heard:
            lead = (
                "지금까지 들은 것으로 골라 본 추측이에요. "
                if g["want"]
                else "아직 힌트가 없어서 제가 찍어 본 추측이에요. "
            )
            return _choices(g, lead)
        left = ranked(g)
        last = None if heard else g["last"] or (g["shown"][-3:] or [None])[0]
        last = last or (left[0]["name"] if left else None)
        return _pass(g, t, last, False) if last else {"kind": "close"}
    if fine and g["last"] and not named:
        g = _merge(g, got)
        more = f"너무 {SAY[g['less'][0]]} 것은 피하는 쪽으로" if got["less"] else ""
        more += (", " if more and got["won"] else "") + (f"예산 {g['won']}로" if got["won"] else "")
        limit = " 다만 맛의 세기는 상품명만으로 확인하기 어려워요." if got["less"] else ""
        return _say(
            g,
            f"{more} 기억해 둘게요.{limit} **{g['last']}** 쪽으로 찾아볼까요?",
            [f"{g['last']} 찾아줘", "다른 거", "내 조건 정리해 줘"],
        )
    if g["step"] == "hit":
        if named:
            return _hit(_merge(g, got), named["name"], False, named["cook"])
        if heard and not got["avoid"]:
            f = _food(g["last"])
            return _hit(_merge(g, got), g["last"], False, bool(f and f["cook"]))
        if heard:
            return _guess(_merge(dict(g, out=[*g["out"], g["last"]], tries=1), got), "알겠어요. ")
        return {"kind": "close"}
    if named and not _OPPO.search(t):
        return _hit(_merge(g, got), named["name"], named["name"] == g["last"], named["cook"])
    if _NO_ASK.search(t):
        return _guess(dict(_merge(g, got), noask=True), "질문은 그만하고 바로 맞혀 볼게요. ")

    last = _food(g["last"])
    if last:
        if _WHY.search(t) and not _YES.search(t):
            said = "·".join(SAY[v] for vs in g["want"].values() for v in vs)
            return _say(
                g,
                (
                    f"말씀해 주신 '{said}' 쪽에서 골라 본 추측이에요."
                    if said
                    else "아직 힌트가 없어서 그냥 찍어 본 추측이에요."
                )
                + f" **{last['name']}**, 맞혔나요?",
                ["정답!", "비슷한데 아니야", "완전 반대"],
            )
        if _YES.search(t) and not _MISS.search(t) and not heard:
            return _hit(g, last["name"], True, last["cook"])
        out = [*g["out"], last["name"]]
        if _OPPO.search(t):
            lean: dict[str, list[str]] = {}  # 손님이 직접 말한 것은 그대로 두고, 말하지 않은 쪽만 뒤집는다
            for v in last["tags"]:
                if v in OPPOSITE:
                    lean.setdefault(DIM_OF[v], [OPPOSITE[v]])
            return _guess(
                _merge(dict(g, out=out, lean=lean, flip=True), got),
                f"{last['name']}의 반대쪽으로 가 볼게요. ",
            )
        if _CLOSE.search(t):
            lean = {}
            for v in last["tags"]:
                lean.setdefault(DIM_OF[v], [v])
            return _guess(_merge(dict(g, out=out, lean=lean, flip=False), got), "거의 다 왔네요. ")
        if heard:
            return _guess(_merge(dict(g, out=out), got), _echo(got))
        if _DUNNO.search(t):
            return _choices(g, "그럴 때 있죠. ")
        if _MISS.search(t):
            return _guess(
                dict(g, out=out), f"{last['name']}{'은' if _ye(last['name']).endswith('이에요') else '는'} 아니었네요. "
            )
    else:
        if heard:
            tired = "오늘은 고르는 일도 귀찮으실 수 있겠네요. " if _TIRED.search(t) else ""
            lead = tired or (_echo(got) if g["tries"] or got["nots"] or got["avoid"] else "")
            return _ask_or_guess(_merge(g, got), lead)
        if _YES.search(t):
            return _guess(g)
        if got["won"]:
            return _guess(_merge(g, got), "예산은 기억해 둘게요. ")
        if _DUNNO.search(t) or _MISS.search(t):
            return _choices(g, "괜찮아요. ") if _DUNNO.search(t) else _guess(g, "그럼 제가 찍어 볼게요. ")
    if _TIRED.search(t):
        lead = "오늘은 고르는 일도 귀찮으실 수 있겠네요. "
        return _ask_or_guess(dict(g, out=[*g["out"], last["name"]]) if last else g, lead)
    if re.search(r"익숙|늘\s*먹던|평소|특별|색다|새로운", t):
        return _ask_or_guess(dict(g, out=[*g["out"], last["name"]]) if last else g, "알겠어요. ")
    name = _ATE.sub("", t).strip(" !?.~,")
    flat = name.replace(" ", "")
    if 2 <= len(flat) <= 10 and len(name.split()) <= 2 and (_DISH.match(flat) or known is not None and known(flat)):
        return _hit(g, name, False, False)
    if _ABOUT_FOOD.search(t):
        return {"kind": "close"}
    k, tags = guess_talk.read(reader, t, g["last"])  # 규칙이 모르는 말만 — 종류를 고를 뿐 답은 정해 둔 문장이다
    if k == "new_request":
        return {"kind": "close"}
    if k and (ans := guess_talk.react(k, g, t, tags)):
        return ans
    if len(t) > 40:
        return {"kind": "close"}
    if g["unk"] == 1:
        return guess_talk.recover(dict(g, unk=0)) if not g["shown"] else _choices(g, "이번 힌트는 어려웠어요. ")
    if g["unk"]:  # 두 번 못 알아들으면 검색으로 넘기지 않고 제가 먼저 추측한다
        return _guess(
            dict(g, out=[*g["out"], last["name"]] if last else g["out"]),
            "이번 힌트는 어려웠어요. 그래도 한번 찍어 볼게요. ",
        )
    return _say(
        dict(g, unk=1),
        "제가 잘 알아듣지 못했어요. '달콤한 거', '따뜻한 거'처럼 힌트를 하나만 주시거나 음식 이름을 말씀해 주세요.",
        ["달콤한 거", "따뜻한 거", "일단 맞혀봐"],
    )


def _rest(t: str, also: re.Pattern | None = None) -> str:
    t = _WON.sub(" ", t)
    t = also.sub(" ", t) if also else t
    t = re.sub(r"([두세네])\s+개", r"\1개", t)
    return "".join(w for w in re.split(r"[\s!?.~,]+", t) if w and not _FILLER.fullmatch(w))


def recap(g: dict) -> str:
    """손님이 말한 것과 AI 추측을 나눠서 말한다."""
    said = [SAY[v] for d in DIMS for v in g["want"].get(d, [])] + g["like"]
    said += [f"{SAY[v]} 것 빼고" for v in g["nots"]] + [f"{w} 빼고" for w in g["avoid"]]
    said += [f"너무 {SAY[v]} 것은 말고" for v in g["less"]] + ([g["won"]] if g["won"] else [])
    md = f"지금까지 말씀하신 조건은 **{' · '.join(said)}**예요." if said else "아직 말씀하신 조건은 없어요."
    if g["last"]:
        what = "고르신 음식이에요" if g["step"] == "hit" else "제가 추측한 음식이고, 아직 정해진 건 아니에요"
        md += f" **{g['last']}**{_un(g['last'])} {what}."
    return md


def taste_only(text: str) -> bool:
    """음식 이름 없이 맛·식감만 말했나 — '바삭한 거 추천해 줘', '차갑고 새콤한 간식이 먹고 싶어'. 상품으로 찾을 이름이 없다."""
    t = (text or "").strip()
    got = read(t)
    if not t or len(t) > 45 or not set(got["want"]) & {"texture", "temp", "taste"}:
        return False
    if got["like"] or got["won"] or got["avoid"] or (_FIND.search(t) and re.search(r"간식|음식", t)):
        return False  # '달콤한 간식 추천해 줘' 는 찾아 달라는 말이다
    left = [w for w in re.split(r"[\s!?.~,]+", t) if w and not _FILLER.fullmatch(w)]
    return all(_TASTE_WORD.fullmatch(w) for w in left)


def for_brief(text: str, meal: bool) -> tuple[list[str], list[str]]:
    """맛·식감을 말한 '간식'·'한 끼' 부탁에 맞는 음식 이름들과 손님이 말한 맛·식감 (요청서 brief 가 쓴다)."""
    got = read(text)
    g = _merge(_state(text), dict(got, want={**got["want"], "hunger": ["meal" if meal else "snack"]}))
    said = [v for d in ("texture", "taste", "temp") for v in got["want"].get(d, [])]
    good = [
        f for f in ranked(g) if all(any(v in f["tags"] for v in got["want"][d]) for d in got["want"] if d != "hunger")
    ]
    return [f["name"] for f in good if "drink" not in f["tags"] or "form" in got["want"]], [SAY[v] for v in said]


def only_taste_and_conds(text: str) -> bool:
    """맛·식감과 조건(예산·빼기·혼자)만 있고 음식 이름이 없는 부탁인지 — '달콤한 고구마 간식'은 아니다."""
    t = _WON.sub(" ", text or "")
    t = re.sub(r"[가-힣]{2,10}?(?:은|는|이|가|도|을|를)?\s*(?:빼고|빼\s*줘|제외(?:하고|해서|로)?|말고|없이)", " ", t)
    t = re.sub(
        r"혼자(?:서)?|먹을\s*(?:만한|거|것)?|한\s*끼|끼니|식사|주전부리|군것질|든든(?:한|하게)|가볍게|가벼운|너무|좀|이하로?|맛(?:으로|이)?",
        " ",
        t,
    )
    left = [w for w in re.split(r"[\s!?.~,]+", t) if w and not _FILLER.fullmatch(w)]
    return all(_TASTE_WORD.fullmatch(w) or len(w) == 1 for w in left)


def open_for(text: str, state: dict, seed: str = "") -> dict:
    """'존맛탱 추천해 줘'·'바삭한 거 추천해 줘' — 상품 이름이 없는 부탁에서 입맛 찾기를 시작한다."""
    got = read(text)
    g = _merge(_state(f"{seed}{len(state.get('turns') or [])}"), got)
    if g["want"]:
        return _ask_or_guess(g, _echo(got))
    return _say(
        dict(g, asked=1),
        "맛있는 거 찾으시는군요! 같이 좁혀 볼게요. 지금은 **배를 든든히 채우고 싶은가요**, 아니면 **배는 괜찮은데 입이 심심한가요**? "
        "드시고 싶은 음식 이름을 말씀하시면 바로 찾아볼게요.",
        ["든든한 한 끼", "입이 심심해", "일단 맞혀봐"],
    )


def _echo(got: dict) -> str:
    want = [SAY[v] for vs in got["want"].values() for v in vs]
    no = [SAY[v] + " 것" for v in got["nots"]] + got["avoid"]
    if want and no:
        return f"{'·'.join(want[:2])} 쪽으로, {no[0]}{_un(no[0])} 뺄게요. "
    if want:
        return f"{'·'.join(want[:2])} 쪽이군요. "
    if got["like"] and not no:
        return f"{got['like'][0]} 쪽이군요. "
    return f"{no[0]}{_un(no[0])} 뺄게요. " if no else "알겠어요. "


def _un(w: str) -> str:
    return "은" if _ye(w).endswith("이에요") else "는"
