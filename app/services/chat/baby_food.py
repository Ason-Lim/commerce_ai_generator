"""아기에게 먹여도 되는지 묻는 말 — 분명한 것은 분명하게 답한다 (2026-12-30 대화 점검).

'8개월 아기한테 꿀 줘도 돼?'에 '검사나 치료를 앞두고 드실 것은 병원에서 받은 안내가 먼저'라고만 답했다.
기관 안내가 뚜렷한 것(돌 전 꿀 등)은 규칙이 바로 말하고, 나머지는 단정하지 않는다. AI 호출과 상품 검색은 없다.

근거 (2026-12-30 확인)
- 꿀: 식품안전나라(식약처) — 돌 전에는 그대로도, 음식에 넣어서도 먹이지 않는다. 포자는 열에 강해 조리해도 남는다. 돌이 지나면 제한하지 않는다.
- 꿀·생우유·주스(돌 전), 넣은 당·카페인(두 돌 전): CDC 'Foods and Drinks to Avoid or Limit'
- 목 막힘(견과·통포도·팝콘·단단한 사탕 …, 네 살 전): 미국소아과학회 healthychildren.org 'Choking Prevention', CDC 'Choking Hazards'
- 이미 먹었을 때 볼 증상: CDC 'Symptoms of Botulism'
아이 나이는 이 대화의 답에만 쓴다.
상태: state['baby_food'] = {"item": …, "months": 숫자 또는 None}
"""

from __future__ import annotations

import re

STAGE = "baby_food"

_KO = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
_BABY = re.compile(
    r"아기|아가(?!미|씨|리)|애기|신생아|갓난|영아|유아(?!인)|이유식|돌쟁이|(?<![가-힣])(?:애|아이|딸|아들|조카|손주|손녀|손자)(?=\s|한테|에게|가|는|도|를|들|이|랑|인데|$)"
)
_MONTHS = re.compile(rf"(?P<n>\d{{1,2}}|{'|'.join(_KO)})\s*개월")
_YEARS = re.compile(rf"(?<!\d)(?P<n>\d{{1,2}}|{'|'.join(_KO)})\s*(?:살|세)(?![가-힣]*\s*(?:트|대))")
_BEFORE_ONE = re.compile(
    r"돌\s*(?:도\s*)?(?:전|안\s*(?:된|됐|지난|지났)|이전|되기\s*전|지나기\s*전)|돌이\s*안|신생아|갓난|백일|이유식|영아"
)
_AFTER_ONE = re.compile(r"(?<![가-힣두])(?:첫\s*)?돌(?:은|이)?\s*(?:지난|지났|지나|넘은|넘었|된|됐)|돌쟁이")
_AFTER_TWO = re.compile(r"두\s*돌\s*(?:은|이)?\s*(?:지난|지났|지나|넘|된|됐)")
_MAY = re.compile(
    r"도\s*(?:돼|되|될|괜찮|괜춘|ㄱㅊ|안전|문제)|(?:먹|마시|주|먹이|타|넣)(?:으)?면\s*(?:안\s*)?(?:돼|되|될|괜찮|위험)|"
    r"(?:먹여|먹일|줘|줄|먹을|마실)\s*수\s*있|언제\s*(?:부터|쯤)|몇\s*개월|괜찮(?:을까|나|아|은가|죠|지)\S*\s*[?？]?$|"
    r"(?:먹여|먹일|줄)\s*(?:까|래)\S*\s*[?？]?$|(?:돼|되나|되나요|될까\S*|되지)\s*[?？]?$"
)
_LOOK = re.compile(r"추천|찾아|보여|골라|사\s*줄|살\s*만한")

# (이름, 말, 몇 개월 전까지)
_ITEMS = [
    (
        "꿀",
        re.compile(
            r"벌꿀|꿀\s*(?:물|차|청|간식|음료|요거트|요구르트|우유|빵|과자)|허니|아카시아\s*꿀|밤꿀|(?<![가-힣])꿀(?=\s|[을이은도만로,.?!]|넣|든|들|발|묻|타|좀|$)"
        ),
        12,
    ),
    (
        "주스",
        re.compile(r"(?:주스|쥬스)"),
        12,
    ),
    (
        "생우유",
        re.compile(r"(?<![가-힣])(?:생|흰|일반|멸균|저지방)?\s*우유(?!\s*(?:식빵|빵|푸딩|아이스|맛|거품|알레르기))"),
        12,
    ),
    (
        "카페인이 든 음료",
        re.compile(r"커피|카페라떼|콜라|에너지\s*(?:음료|드링크)|(?<![가-힣])(?:녹차|홍차|믹스커피)"),
        24,
    ),
    (
        "목에 걸리기 쉬운 음식",
        re.compile(
            r"견과|땅콩(?!\s*(?:버터|잼))|아몬드|호두|잣|캐슈|피스타치오|팝콘|사탕|젤리|(?<![가-힣])껌|마시멜로|포도(?!씨)|방울\s*토마토|체리|소시지|비엔나"
        ),
        48,
    ),
]
_EATEN = re.compile(
    r"(?:먹었|먹였|먹여\s*버|줬|줘\s*버|마셨|핥았|삼켰|먹은\s*것|먹고\s*(?:말|나|난))\S*(?!\s*(?:는데)?\s*(?:맛있|잘))"
)
_COOKED = re.compile(r"익히|익혀|끓이|끓여|구우|구워|구운|가열|데우|데워|조리|빵|쿠키")
_LITTLE = re.compile(r"조금|살짝|한\s*(?:방울|입|숟|스푼|꼬집)|소량|찍어|묻혀")
_INSTEAD = re.compile(
    r"대신|달게|단맛|달달|뭐\s*(?:로|를|줘|주|먹)|뭘\s*(?:로|줘|주|먹|넣)|뭐가\s*(?:좋|괜찮)|다른\s*(?:거|것|걸)|그럼\s*(?:뭐|뭘)"
)
_PICK = re.compile(
    r"(?:살|고를|사는|고르는)\s*(?:때|거|것)\S{0,2}.{0,10}(?:뭐|뭘|무엇|어떤|봐야|확인)|(?:뭐|뭘|무엇|어떤\s*걸)\S{0,2}\s*(?:보고|봐야|확인)"
)
_WHEN = re.compile(r"언제|몇\s*(?:개월|살)|돌\s*(?:지나|이후|넘)|크면")
_GROUND = re.compile(r"갈아|가루|빻|다져|다진|잘게|으깨|으깬|버터|잘라")
_SALT = re.compile(r"짠|짜(?:지|면|도|서|네|요)|소금|나트륨|간(?:을|이|은)?\s*(?:해|하|세|센|된)")
_WHY = re.compile(r"왜|이유|까닭|진짜|정말|확실")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def months_of(text: str | None) -> int | None:
    """문장에 적힌 아이 나이(개월). 모르면 None. '돌 전'은 11."""
    t = _t(text)
    if m := _MONTHS.search(t):
        return _KO.get(m["n"]) or int(m["n"])
    if _AFTER_TWO.search(t):
        return 24
    if _BEFORE_ONE.search(t):
        return 11
    if _AFTER_ONE.search(t):
        return 12
    if m := _YEARS.search(t):
        return 12 * (_KO.get(m["n"]) or int(m["n"]))
    return None


def _age(text: str) -> tuple[bool, int | None]:
    """(어린아이 이야기인가, 몇 개월). '8개월 된 만두'는 아이 이야기가 아니다."""
    n = months_of(text)
    who = bool(_BABY.search(text)) or bool(_BEFORE_ONE.search(text)) and "이유식" not in text or _AFTER_ONE.search(text)
    return bool(who) and (n is None or n < 84), n


def item_of(text: str, months: int | None) -> str | None:
    """이 나이에 조심하라는 안내가 있는 것. 꿀이 언제나 먼저다."""
    hit = [(name, until) for name, rx, until in _ITEMS if rx.search(text)]
    for name, until in hit:
        if months is None or months < until:
            return name
    return "꿀" if hit and hit[0][0] == "꿀" else None


def read(text: str | None) -> dict | None:
    """아이에게 먹여도 되느냐는 말이면 {"item", "months"}. 상품을 찾는 말은 돌 전 아기와 꿀이 함께 나왔을 때만 받는다."""
    t = _t(text)
    if not 4 <= len(t) <= 160:
        return None
    baby, months = _age(t)
    if not baby:
        return None
    item = item_of(t, months)
    if item == "꿀" and re.search(r"꿀\S*\s*(?:은|는|도|이|가)?\s*(?:빼|없|안\s*(?:든|들)|말고|제외)|무\s*꿀", t):
        return None  # '돌 전이라 꿀 안 든 과자 찾아줘'는 이미 아는 말이다
    if _EATEN.search(t) and item == "꿀" and (months is None or months < 12):
        return {"item": item, "months": months, "eaten": True}
    if _LOOK.search(t):
        return {"item": item, "months": months} if item == "꿀" and months is not None and months < 12 else None
    if not _MAY.search(t):
        return None
    if item is None and "치즈" in t and not re.search(r"치즈\s*(?:케이크|과자|볼|스틱|떡|라면)", t):
        return {"item": "치즈", "months": months}
    if item is None and (months is None or months >= 36):
        return None
    return {"item": item, "months": months}


def follow(text: str | None, before: dict | None) -> str | None:
    """바로 앞에서 답한 아기 이야기에 이어진 말 — eaten·cooked·little·when·instead·why."""
    t = _t(text)
    if not before or not 2 <= len(t) <= 60 or _LOOK.search(t):
        return None
    for kind, rx in (("eaten", _EATEN), ("pick", _PICK), ("salt", _SALT), ("ground", _GROUND), ("when", _WHEN), ("instead", _INSTEAD), ("cooked", _COOKED), ("little", _LITTLE), ("why", _WHY)):  # fmt: skip
        if rx.search(t):
            return kind
    return None


_ASK = "아기의 성장이나 알레르기까지는 제가 알 수 없으니, 걱정되시면 소아과에 물어봐 주세요."
SOURCE = "식품안전나라(식약처), 미국 CDC·소아과학회, 영국 NHS의 안내를 바탕으로 정리했어요. 진료를 대신하지 않아요."
_SWEET = (
    "- **잘 익은 바나나나 배, 사과**를 곱게 으깨거나 익혀서 섞어 주세요.\n"
    "- **찐 고구마나 단호박**을 으깨 넣어도 자연스럽게 달아요.\n"
    "- 설탕, 시럽, 조청을 따로 넣는 것은 두 돌 전에는 피하라고 안내돼요.\n"
    "- 처음 먹는 재료는 한 가지씩 조금만 주고 살펴봐 주세요."
)
EATEN = (
    "**이미 먹었다면 양과 상관없이 소아과에 전화해 알리고, 아기를 잘 살펴봐 주세요.** 꼭 탈이 난다는 뜻은 아니에요.\n\n"
    "아래 모습이 보이면 기다리지 말고 **바로 병원이나 응급실**로 가 주세요.\n"
    "- 변을 잘 못 봐요\n- 젖이나 분유를 잘 못 먹어요\n- 눈꺼풀이 처지고 표정이 줄어요\n- 울음소리가 약하거나 평소와 달라요\n\n"
    "남은 것은 더 먹이지 마세요."
)


def md(got: dict) -> str:
    item, n = got.get("item"), got.get("months")
    if got.get("eaten"):
        return EATEN
    if item == "꿀":
        if n is not None and n >= 12:
            out = "**돌이 지났다면 꿀을 꼭 피해야 하는 때는 지났어요.** 돌 전에는 조금도 먹이면 안 되는 식품이에요."
            return out + (" 다만 단맛을 더한 음식은 두 돌 전에는 피하라고 안내돼요." if n < 24 else "")
        head = (
            "**아니요, 돌(12개월) 전 아기에게는 꿀을 주시면 안 돼요.**"
            if n is not None
            else "**돌(12개월) 전이라면 꿀을 주시면 안 돼요.** 돌이 지났다면 꼭 피해야 하는 때는 지났어요."
        )
        return (
            f"{head}\n\n"
            "- **까닭**: 꿀에 있을 수 있는 균의 포자가 아기 장에서 자라 독소를 만들 수 있어요(영아 보툴리누스증). 심하면 위험한 병이에요.\n"
            "- **조금이나 익힌 것도 안 돼요**: 이 포자는 열에 강해서 끓이거나 구워도 남을 수 있어요.\n"
            "- **꿀이 든 식품도 같아요**: 요거트, 과자, 빵, 차는 원재료명에 꿀(벌꿀, 허니)이 있는지 봐 주세요.\n\n"
            "이미 먹였다면 말씀해 주세요. 무엇을 살펴야 하는지 알려 드릴게요."
        )
    if item == "생우유" and (n is None or n < 12):
        return (
            "**돌(12개월) 전에는 우유를 음료로 주지 않는 것이 좋아요.** 아기 장에 출혈이 생길 수 있고, 단백질과 무기질이 많아 콩팥에 부담이 돼요.\n\n"
            f"돌 전에는 모유나 분유를 그대로 이어 주세요. {_ASK}"
        )
    if item == "주스" and (n is None or n < 12):
        return (
            "**돌(12개월) 전에는 주스를 주지 않는 것이 좋아요.** 과일로 짠 100% 주스도 마찬가지예요.\n\n"
            f"과일은 곱게 으깨거나 익혀서 주시고, 마실 것은 모유나 분유로 이어 주세요. {_ASK}"
        )
    if item == "카페인이 든 음료" and (n is None or n < 24):
        return (
            "**주지 않는 것이 좋아요.** 두 돌 전에는 커피, 차, 콜라처럼 카페인이 든 음료를 피하라고 안내돼요. "
            f"어린아이에게 안전하다고 정해진 카페인 양도 없어요.\n\n{_ASK}"
        )
    if item == "목에 걸리기 쉬운 음식" and (n is None or n < 48):
        return (
            "**통째로는 주지 마세요. 목에 걸릴 수 있어요.** 네 살 전에는 견과, 팝콘, 단단하거나 끈적한 사탕과 젤리를 주지 말라고 안내돼요.\n\n"
            "- 포도, 방울토마토, 소시지처럼 둥근 것은 아주 잘게 잘라 주세요.\n"
            "- 먹는 동안에는 앉혀 두고 곁에서 봐 주세요.\n\n"
            f"{_ASK}"
        )
    if item == "치즈":
        young = n is not None and n < 6
        return (
            ("**아직은 이르다고 안내돼요.** 영국 NHS는 6개월 무렵부터라고 해요.\n\n" if young else
             "**살균한 우유로 만든 치즈는 6개월 무렵부터 먹여도 된다고 안내돼요.** 우유 알레르기가 있거나 의심되면 먼저 소아과에 물어봐 주세요.\n\n")
            + "- **살균 우유**로 만든 것인지 포장에서 확인해 주세요. 단단한 치즈, 코티지치즈, 크림치즈가 여기에 들어요.\n"
            "- **브리, 카망베르, 블루치즈**처럼 곰팡이로 익힌 무른 치즈와 살균하지 않은 치즈는 피해요. 리스테리아균 때문이에요.\n"
            "- 짠 치즈가 많으니 **나트륨이 적은 것**으로 조금만 주세요.\n\n"
            f"{_ASK}"
        )  # fmt: skip
    lines = (
        "- **꿀**(꿀이 든 과자와 요거트도), **음료로 주는 우유**, **주스**는 돌 전에는 피해요.\n"
        if n is None or n < 12
        else ""
    )
    return (
        "**이 음식을 먹여도 되는지는 제가 확실히 말씀드릴 수 없어요.** 개월 수가 같아도 아기마다 달라요. "
        "먹여 보기 전에 소아과에 물어봐 주세요.\n\n분명히 안내된 것은 이래요.\n"
        f"{lines}- 견과, 통포도, 팝콘, 사탕처럼 **단단하거나 둥근 것**은 네 살 전에는 목에 걸릴 수 있어요.\n"
        "- **설탕을 넣은 음식**과 **카페인**은 두 돌 전에는 피해요."
    )  # fmt: skip


def follow_md(kind: str, before: dict) -> str:
    item, n = before.get("item"), before.get("months")
    honey = item == "꿀" and (n is None or n < 12)
    if kind == "eaten":
        return EATEN if honey else (
            "언제 무엇을 얼마나 먹었는지 적어 두고 소아과에 물어봐 주세요. 숨쉬기 힘들어하거나 축 처지면 바로 응급실로 가 주세요."
        )  # fmt: skip
    if kind == "salt":
        return (
            "**네, 어린 아기에게 짠 음식은 좋지 않아요.** 콩팥이 아직 소금을 잘 처리하지 못해요.\n\n"
            "- 음식에 소금이나 간장을 따로 넣지 마세요.\n- 햄, 소시지, 짠 과자, 국물 분말은 피해 주세요.\n"
            "- 같은 종류라면 영양성분표에서 **같은 양에 든 나트륨**을 견줘 적은 쪽을 고르세요."
        )
    if kind == "pick":
        first = (
            "- **살균** 표시: 원재료명에 살균 우유로 만들었다고 적힌 것을 고르세요.\n- **치즈의 종류**: 브리, 카망베르, 블루치즈는 피해 주세요.\n"
            if item == "치즈"
            else "- **원재료명**: 돌 전이면 꿀이 들었는지 꼭 봐 주세요.\n"
            if n is None or n < 12
            else ""
        )
        return (
            f"**포장 뒷면에서 이것을 봐 주세요.**\n\n{first}"
            "- **나트륨**: 영양성분표에서 같은 양에 든 나트륨을 견줘 적은 쪽을 고르세요.\n"
            "- **설탕과 시럽**: 원재료명에 있으면 두 돌 전에는 피하라고 안내돼요.\n"
            "- **알레르기 표시**: 아이가 먹고 탈이 난 재료가 있는지 확인해 주세요."
        )
    if kind == "ground" and item == "목에 걸리기 쉬운 음식":
        return (
            "**곱게 갈거나 빻아서 음식에 섞어 주는 것은 괜찮다고 안내돼요.** 영국 NHS는 이유식을 시작한 뒤(보통 6개월 무렵)부터라고 해요. 덩어리가 남지 않아야 해요.\n\n"
            "- 견과 버터는 숟가락째 주지 말고 빵 같은 음식에 **얇게 발라** 주세요.\n"
            "- 견과는 알레르기가 잦은 식품이에요. 처음에는 한 가지만 아주 조금 주고 살펴봐 주세요.\n"
            "- 가족에게 알레르기가 있거나 아이가 다른 음식에 탈이 난 적이 있으면 **먹이기 전에 소아과에 먼저** 물어봐 주세요.\n"
            "- 포도나 방울토마토는 갈지 않아도 길게 네 조각으로 잘라 주면 돼요. 사탕과 젤리, 팝콘은 잘라도 주지 마세요."
        )
    if kind == "when":
        if honey:
            return "**꿀은 돌(12개월)이 지난 뒤부터**예요. 그때도 단맛을 더한 음식은 두 돌 전에는 피하라고 안내돼요."
        if item in ("생우유", "주스"):
            return f"**{item}는 돌(12개월)이 지난 뒤부터**로 안내돼요. {_ASK}"
        if item == "카페인이 든 음료":
            return f"적어도 **두 돌 전에는 피하라고** 안내돼요. 그 뒤에도 어린아이에게 안전하다고 정해진 양은 없어요. {_ASK}"
        if item == "목에 걸리기 쉬운 음식":
            return f"**네 살이 지나고, 앉아서 잘 씹어 먹을 수 있을 때부터**로 안내돼요. {_ASK}"
        return f"아기마다 시작하는 때가 달라요. {_ASK}"
    if kind == "instead":
        if honey:
            return f"꿀 대신 **과일이나 채소의 단맛**을 써 보세요.\n\n{_SWEET}"
        if item == "목에 걸리기 쉬운 음식":
            return f"부드럽고 잘 부서지는 것으로 바꿔 주세요.\n\n{_SWEET}"
        return f"아기에게는 재료 맛만으로도 충분해요.\n\n{_SWEET}"
    if honey:
        if kind == "cooked":
            return "**익혀도 안 돼요.** 이 균의 포자는 열에 강해서 끓이거나 구워도 남을 수 있어요. 꿀을 넣어 구운 빵과 과자도 돌 전에는 주지 마세요."
        if kind == "little":
            return "**아주 조금도 안 돼요.** 얼마까지는 괜찮다고 정해진 양이 없어요. 돌이 지날 때까지는 찍어 먹이는 것도 하지 마세요."
        return "**네, 돌 전에는 정말 피하셔야 해요.** 꿀에 있을 수 있는 균의 포자가 아기 장에서 자라 독소를 만들 수 있어서, 식약처도 돌 전에는 먹이지 말라고 안내해요."
    return md(dict(before, eaten=False))


def chips(got: dict) -> list[str]:
    if got.get("item") == "꿀" and not got.get("eaten") and (got.get("months") or 0) < 12:
        return ["꿀 대신 뭘로 달게 해요?", "이미 조금 먹였어요"]
    return []
