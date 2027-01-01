"""문의·도매 말을 쇼핑과 나눈다 (2026-12-29 사용자 결정 '문의 나누기부터').

* 상담원·고객센터·'문의하고 싶어요'  → 문의하기 화면(/#/help)으로 잇는다.
* 환불·교환·취소·'배송이 안 와요'      → 어디에서 샀는지 한 번 묻고, 산 곳에서 하는 방법을 알려 준다.
* 식당·가게의 대량 구매·납품          → 도매는 아직 준비 중이라고 말한다 (없는 기능을 있는 것처럼 말하지 않음).

원칙
* 쇼핑 질문을 빼앗는 것이 더 나쁘다 — 애매하면 쇼핑에 둔다 ('업소용 만두 추천해줘'·'사과 가격 문의드려요'는 쇼핑).
* 여기서는 접수하지 않는다. 손님이 문의하기 화면에서 단추를 눌러야 접수된다 (위급·식품 안전 등 기존 자동 접수는 그대로).
* 환불·보상을 약속하지 않는다. 제휴 상품·제휴 링크를 넣지 않는다. AI 를 부르지 않는다.
"""

from __future__ import annotations

import re

HELP_URL = "/#/help"
COUPANG_URL = "https://www.coupang.com"

_FIND = re.compile(r"추천|골라|찾아|보여|얼마|최저가|비교|레시피|만드는\s*법|요리")

# ── 문의하고 싶다 ──
_AGENT = re.compile(r"상담\s*(?:원(?!\s*(?:인건비|\d))|사(?![가-힣])|직원)|고객\s*(?:센터|상담|지원)|콜\s*센터")
_HUMAN = re.compile(
    r"(?:^|(?:진짜|실제|직접|그냥|말고|아닌)\s*)사람\s*(?:이랑|하고|과|한테|에게|으로|을|좀)?\s*(?:직접\s*)?"
    r"(?:(?:얘기|이야기|대화|통화|상담|말)\S{0,2}\s*(?:싶|할래|할게|할\s*수|가능|되나|돼)|연결|바꿔|불러)"
)
_INQUIRE = re.compile(
    r"(?:1\s*:\s*1\s*|일대일\s*)?문의(?![가-힣]*(?:했|하래|하라|받))\S{0,5}(?:\s*(?:싶\S*|할게\S*|게(?![가-힣])|것|거|있\S*|남기\S*|남길\S*|어디\S*|어떻게\S*|해요|하나요|돼요|되나요|방법\S*|좀))*"
)
_SERVICE = re.compile(
    r"사이트|홈페이지|앱|서비스|운영\s*(?:팀|자|진)|관리자|담당자|여기|이용|화면|오류|버그|고장|불편\S*|보관함|추천\s*(?:결과|이\s*이상\S*)"
)
_FILL = re.compile(
    r"[\s.,!?~ㅠㅜㅎㅋ]|에게|한테|에서|으로|에|을|를|이|가|은|는|도|좀|뭐|하나|요|저기|안녕하세요|사항|내용|관련|대해|직접|혹시|저|제가"
)
_NOT_US = re.compile(r"입점|셀러|판매자\s*(?:등록|가입|신청|로)|쿠팡|네이버|컬리|판매처|업체|도매|납품|견적")

# ── 산 상품의 환불·교환·취소·배송 ──
_REFUND = re.compile(r"환불|반품|교환|(?:주문|결제)\S{0,2}\s*취소")
_REFUND_NOT_NOW = re.compile(
    r"선물\s*교환|교환\s*(?:학생|일기)|(?:환불|반품|교환)\s*(?:이\s*)?(?:안\s*되는|없는)\s*(?:거|상품|제품)"
)
_DELIVERY = re.compile(
    r"배송\S{0,2}\s*(?:조회|왜|언제|어디|아직|안\s*[와왔오]|안와|늦|지연)|(?:택배|상품|물건|주문|시킨|산)[^.?!]{0,12}\s*(?:안\s*[와왔오]|안와|언제\s*[와오]|어디쯤)|송장|등기\s*번호"
)

# ── 터지거나 깨져서 온 상품 (2026-12-30) ── 상한 것·이물질·탈이 난 것은 식품 안전(domain)이 받는다
_DAMAGED = re.compile(
    r"터[져졌진]|깨[져졌진]|찌그러|뭉개|으깨|짓눌|부서[져졌진]|파손|찢어[져졌진]|(?:국물|물|즙)\S?\s*(?:다\s*)?(?:새|샜|흘)|덜\s*[왔온]|개수가?\s*(?:모자|부족|안\s*맞)|잘못\s*[왔온]|다른\s*(?:게|거|것|상품|제품)\S?\s*[왔온]"
)
_GOT = re.compile(
    r"(?<![가-힣])(?:산|샀|시킨|시켰|주문한|주문했|구매한|구매했|받은|받았|받아)|배송|택배|도착|[서로게이가]\s*왔|채로?\s*왔|왔(?:어|는|네|다|습)"
)
BROKEN = "속상하셨겠어요. **받은 상태 그대로 사진**부터 찍어 두세요. 상자와 송장도 버리지 말아 주세요. 터져서 새거나 상한 것은 드시지 마세요."


def broken(text: str | None) -> bool:
    """산 상품이 터지거나 깨지거나 잘못 왔다는 말인지. '덜 터지는 귤로 추천해 주세요'는 아니다."""
    t = _t(text)
    return bool(_DAMAGED.search(t) and _GOT.search(t)) and not _FIND.search(t)


# ── 어디에서 샀는지 (되물은 바로 다음 말, 또는 같은 문장) ──
_COUPANG = re.compile(r"쿠팡|로켓\s*(?:배송|프레시)|쿠\s*팡")
_OTHER = re.compile(
    r"다른\s*(?:데|곳|판매처|쇼핑몰|사이트)|네이버|스마트\s*스토어|컬리|이마트|홈플러스|롯데|쓱|SSG|11\s*번가|[지G]\s*마켓|옥션|홈\s*쇼핑|마트|시장|위메프|티몬|오아시스|배달\s*의?\s*민족|배민",
    re.IGNORECASE,
)
_UNSURE = re.compile(r"모르|몰라|기억\s*(?:이\s*)?안|글쎄|까먹|헷갈")
_BOUGHT = re.compile(r"(?:에서|에)\s*(?:산|샀|사서|사셨|시킨|시켰|주문|구매|구입|결제|받은)")

# ── 식당·가게의 도매 ──
_SHOP = r"(?:식당|고깃?집|음식점|레스토랑|분식집|치킨집|횟집|국밥집|중국집|백반집|한식집|술집|호프집|이자카야|카페(?!인(?!데))|커피숍|빵집|베이커리|반찬\s*가게|도시락\s*가게|정육점|급식소?|구내\s*식당|어린이집|요양원|펜션|호텔|푸드\s*트럭|업장|매장|가게|업소)"
_OWNER = re.compile(
    _SHOP
    + r"\s*(?:인데|이에요|예요|이야|입니다|이라|이고|(?:을|를)?\s*(?:하는데|하고\s*있|하는\s*사람|운영|차렸|열었|준비\s*중)|에서\s*(?:쓸|쓰는|쓰려|사용|판매할|팔)|에\s*(?:쓸|들어갈|필요|납품)|(?<!업소)용(?:으로|도로)?)"
)
_AMOUNT = re.compile(
    r"(?<![\d.])(?:[1-9]\d+)(?:\.\d+)?\s*(?:kg|㎏|킬로|키로)|(?<![\d.])[1-9]\d+\s*(?:박스|상자|포대|판|마리|인분)|(?<![\d.])\d+\s*톤(?![가-힣])",
    re.IGNORECASE,
)
_REPEAT = re.compile(
    r"매주|매일|매달|매월|정기(?:적|\s*납품|\s*배송|\s*구매)|주\s*\d\s*회|대량|납품|거래처|공급|도매|견적"
)
_SUPPLY = re.compile(
    r"(?<!분할)납품\s*(?:을\s*)?(?:받|해\s*(?:줘|주|줄)|가능|되|돼|업체|문의|원해|부탁)|거래처\S{0,2}\s*(?:찾|구하|바꾸|필요)"
)
_TRADE = re.compile(
    r"도매\s*(?:로|가로|가격으로)\s*(?:[^.?!]{0,8}\s*)?(?:사고|살|구매|구입|주문|받|떼|들여)|도매\s*(?:주문|구매|거래|문의|견적|요청)|(?:대량\s*)(?:구매|주문)\s*(?:문의|견적|상담)"
)
_TRADE_NOT = re.compile(
    r"(?:도매|납품|업소용|식당용|대량)\S{0,3}\s*(?:말고|빼고|아니|아닌|제외|필요\s*없)|(?:도매|납품)\S{0,2}\s*(?:뭐|무슨|뜻)|도매\s*시장|납품받는|납품하는\s*(?:거|제품|상품)"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def is_wholesale(text: str | None) -> bool:
    """식당·가게에서 쓸 많은 양을 사거나 계속 받으려는 말인지."""
    t = _t(text)
    if not t or _TRADE_NOT.search(t) or re.search(r"입점|(?:제가|저희가|우리가)\s*납품|납품하고\s*싶", t):
        return False
    if _SUPPLY.search(t) or _TRADE.search(t):
        return True
    return bool(_OWNER.search(t) and (_AMOUNT.search(t) or _REPEAT.search(t)))


def is_inquiry(text: str | None) -> bool:
    """사람에게 묻고 싶다·문의를 남기고 싶다는 말인지. 다른 말이 섞이면(가격 문의 등) 쇼핑에 둔다."""
    t = _t(text)
    if not t or _NOT_US.search(t):
        return False
    if (_AGENT.search(t) or _HUMAN.search(t)) and not _FIND.search(t):
        return True
    if not (m := _INQUIRE.search(t)):
        return False
    rest = _SERVICE.sub("", t[: m.start()] + " " + t[m.end() :])
    return not _FILL.sub("", rest)


def order_topic(text: str | None) -> str | None:
    """산 상품 이야기면 'refund' 또는 'delivery'."""
    t = _t(text)
    if _REFUND.search(t) and not _REFUND_NOT_NOW.search(t):
        return "refund"
    return "delivery" if _DELIVERY.search(t) else None


def refund_ask(text: str | None) -> bool:
    """산 상품을 환불·교환할 수 있느냐는 짧은 물음."""
    t = _t(text)
    return (
        len(t) <= 40
        and order_topic(t) == "refund"
        and bool(
            re.search(
                r"(?<![가-힣])(?:산|샀|시킨|주문한|구매한|받은)|돼|되나|되죠|될까|가능|어떻게",
                t,
            )
        )
        and not re.search(
            r"보상|신고|소송|하고\s*싶|해\s*(?:줘|주세요)", t
        )  # 해 달라는 말은 원래 자리가, 다툼은 분쟁 안내가 받는다
        and not _FIND.search(t)
    )


def place(text: str | None, *, asked: bool) -> str | None:
    """산 곳 — 'coupang'·'other'·'unsure'. asked=False(되묻기 전)면 '쿠팡에서 산 거'처럼 산 곳을 분명히 말했을 때만."""
    t = _t(text)
    if not t or _FIND.search(t):
        return None
    if not asked and not _BOUGHT.search(t):
        return None
    if asked and len(t) > 25 and not _BOUGHT.search(t):
        return None
    if _COUPANG.search(t):
        return "coupang"
    if _OTHER.search(t):
        return "other"
    return "unsure" if asked and _UNSURE.search(t) else None


def mine(text: str | None, state: dict | None = None) -> bool:
    """이 갈래(문의·도매·환불·분쟁)가 받을 말인지 — 첫 문장을 읽는 AI(first_read)가 먼저 답하지 않게 한다.

    2026-12-29 실제 사이트: AI 읽기를 켠 운영에서 '상담원 연결해 주세요'와 식당 주문에 AI 가 먼저 답해 안내가 나오지 않았다."""
    from app.services.chat import domain

    got = domain.by_rules(_t(text))
    name = got.domain if got else None
    if name in ("inquiry", "wholesale", "dispute", "privacy"):
        return True
    if name == "affiliate" and order_topic(text):
        return True
    asked = bool(((state or {}).get("help") or {}).get("topic"))
    return asked and name in (None, "affiliate") and place(text, asked=True) is not None


# ── 답 ──
WHERE = [
    {"label": "쿠팡", "value": "쿠팡에서 샀어요"},
    {"label": "다른 판매처", "value": "다른 판매처에서 샀어요"},
    {"label": "잘 모르겠어요", "value": "산 곳을 잘 모르겠어요"},
]
_ASK = {
    "refund": "상품을 **산 곳**에 따라 환불하는 곳이 달라요. 저희는 상품을 직접 팔지 않아서 환불이나 교환을 해 드릴 수 없어요.",
    "delivery": "배송은 상품을 **산 곳**에서 확인할 수 있어요. 저희는 상품을 직접 팔지 않아서 배송 상태가 보이지 않아요.",
}
_GUIDE = {
    (
        "refund",
        "coupang",
    ): "쿠팡에서 사셨다면 **쿠팡 앱의 주문 목록**에서 취소·반품·교환을 신청해 주세요. 환불이 되는지는 쿠팡이 정하고, 주문 내역은 저희에게 보이지 않아요.",
    (
        "delivery",
        "coupang",
    ): "쿠팡에서 사셨다면 **쿠팡 앱의 주문 목록**에서 배송 상태를 확인해 주세요. 주문 내역은 저희에게 보이지 않아요.",
    (
        "refund",
        "other",
    ): "사신 곳의 **주문 내역이나 고객센터**에서 취소·반품·교환을 신청해 주세요. 환불이 되는지는 그 판매처가 정해요.",
    (
        "delivery",
        "other",
    ): "사신 곳의 **주문 내역**에서 배송 상태를 확인해 주세요. 오래 멈춰 있으면 그 판매처 고객센터에 물어보세요.",
    (
        "refund",
        "unsure",
    ): "**결제 문자나 카드·간편결제 내역**을 보면 산 곳의 이름이 나와요. 찾으시면 그곳의 주문 내역에서 신청해 주세요.",
    (
        "delivery",
        "unsure",
    ): "**결제 문자나 카드·간편결제 내역**을 보면 산 곳의 이름이 나와요. 찾으시면 그곳의 주문 내역에서 배송 상태를 확인해 주세요.",
}
INQUIRY = (
    "문의하기에 적어 주시면 **바로 답해 드려요**. 식품 안전 신고처럼 꼭 확인해야 하는 일은 사람이 보고 답해요. "
    "상담원 연결은 없어요. 산 상품의 환불이나 배송은 산 곳에서 처리해요."
)
WHOLESALE = (
    "식당이나 가게에서 쓰실 양을 견적받는 **도매 주문은 아직 준비하고 있어요**. 지금은 집에서 드실 상품만 찾아 드려요."
)


def _leave(kind: str) -> dict:
    return {"label": "문의 남기기", "href": f"{HELP_URL}/{kind}"}


def order_card(topic: str, where: str | None) -> tuple[str | None, dict]:
    """(윗글, 카드). 산 곳을 모르면 고르게 하고, 알면 방법과 단추."""
    if where is None:
        return _ASK[topic], {"ask": "어디에서 사셨어요?", "choices": [dict(w) for w in WHERE]}
    acts = [{"label": "쿠팡 열기", "href": COUPANG_URL, "primary": True}] if where == "coupang" else []
    return None, {"md": _GUIDE[(topic, where)], "actions": [*acts, _leave("order")]}


def privacy_card() -> dict:
    return {
        "actions": [
            {"label": "기록 지우러 가기", "href": "/#/me/erase", "primary": True},
            {"label": "그래도 안 지워져요", "href": f"{HELP_URL}/privacy"},
        ]
    }


def dispute_card() -> dict:
    return {"actions": [_leave("order")]}


def inquiry_card() -> dict:
    return {"actions": [{"label": "문의하기", "href": HELP_URL, "primary": True}]}


def food_in(text: str | None) -> str | None:
    """'식당인데 삼겹살 50kg 필요해요' → '삼겹살'. 양 바로 앞의 말만 본다 (없으면 None)."""
    m = re.search(
        r"([가-힣]{2,8}?)(?:을|를|이|가|은|는)?\s*(?:매주|매일|매달|한\s*달에|주\s*\d회)?\s*\d+(?:\.\d+)?\s*(?:kg|㎏|킬로|키로|박스|상자|포대|톤|마리|판)",
        _t(text),
        re.IGNORECASE,
    )
    word = m[1] if m else None
    if not word or re.search(_SHOP, word) or re.search(r"(?:인데|매주|매일|매달|한번에|정도|최소|하루)$", word):
        return None
    return word


__all__ = [
    "is_wholesale",
    "is_inquiry",
    "order_topic",
    "broken",
    "BROKEN",
    "place",
    "order_card",
    "mine", "inquiry_card", "privacy_card", "dispute_card",
    "food_in",
    "INQUIRY",
    "WHOLESALE",
    "HELP_URL",
]
