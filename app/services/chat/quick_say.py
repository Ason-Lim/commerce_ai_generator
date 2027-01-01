"""짧게 이어 한 말과, 상품을 찾지 않고 바로 답할 말 (2026-12-30 세 번째 대화 점검에서 틀린 문장).

두 가지 일만 한다. AI 호출은 없다.
1. mend — 오타를 고치고, 앞 이야기를 가리킨 짧은 말을 온전한 문장으로 바꾼다 ('그걸로 하나 추천' → '국간장 추천해줘').
2. read — 답이 정해진 말. {"md", "stage", "chips"} 로 바로 답하거나, {"talk", "topic"} 로 식품 이야기 답(food_talk)에 넘긴다.

근거 (2026-12-30 확인)
- 담임교사 선물: 경기도교육청 청탁금지법 안내(2024-05) — 학생을 평가·지도하는 담임·교과 교사에게는 금액과 관계없이 어렵다.
- 임신부와 참치: 식약처 2017-06-22 안내 — 참치 통조림과 일반 어류는 일주일 400g 이하, 다랑어·새치·상어는 100g 이하.
- 사양벌꿀: 식약처 — 꿀벌에게 설탕을 먹여 만든 꿀이고 벌꿀과 나누어 표시한다.
"""

from __future__ import annotations

import re

STAGE = "quick_"
TEACHER = "quick_teacher"
TUNA = "quick_tuna"

_TYPO = (
    (re.compile(r"떡뽁이|떡뽂이|떡복이|떡볶기|떡뽁기"), "떡볶이"),
    (re.compile(r"밀키드|밀킷트|밀키투"), "밀키트"),
    (re.compile(r"추쳔|추텬|츄천|추처(?=\s|$)"), "추천"),
    (re.compile(r"(?<=\d)\s*인붕(?![가-힣])"), "인분"),
    (re.compile(r"(?<![가-힣])읎(?=나|어|는|냐)"), "없"),
)
_BUY = r"(?:추천|골라|찾아|보여|알아봐)\S*(?:\s*(?:줘|주세요|줄래\S*|봐))?"
_THAT = re.compile(
    rf"^(?:그럼\s*|그러면\s*)?(?:그걸로|그거로|그거|그것|그걸)\s*(?:로\s*)?(?:(?:하나|한\s*개)만?\s*|좀\s*)*(?:{_BUY}|살래\S*)\s*[.!?~]*$"
)
_AMOUNT = re.compile(
    r"^(?:그럼\s*|그러면\s*)?(?:그걸로|그거로|그거)?\s*(?P<n>\d+(?:\.\d+)?)\s*(?P<u>kg|키로|킬로|g|그램|그람)(?:그램|그람)?\s*"
    r"(?:(?:정도|짜리)(?:면|로)?|면|로)?\s*(?:돼|되|충분|좋|주세요|줘|부탁|할게|할래)?\S{0,3}\s*[.!~]*$",
    re.I,
)
_EARLIER = re.compile(
    r"^(?P<f>[가-힣]{1,8})\s*(?:은|는)?\s*(?:아까|방금|앞에서)\s*(?:본|봤던|보던|나온)\s*(?:것|거)\s*중(?:에서|에)?\s+(?P<rest>.+)$"
)
_LOOSE = re.compile(r"낱개(?:로|론|로는|로도)?\s*(?:는|도)?\s*(?:안\s*(?:팔|파)|(?:팔|파)|없|있)")
_CHEAPEST = re.compile(
    r"^(?:그럼\s*|그중에?\s*|여기서\s*)?(?:젤|제일|가장)\s*(?:싼|저렴한)\s*(?:거|것|걸|순)?(?:로|으로|만|는|은)?\s*(?:보여\S*|찾아\S*|추천\S*|줘|주세요|\s)*[.!?~]*$"
)
_NTH = re.compile(
    r"^(?:그럼\s*)?(?P<n>첫|두|세|네)\s*번째\s*(?:거|것|걸|메뉴|요리)?(?:로|를|은|는|만)?\s*(?:좀\s*)?(?:더\s*)?(?:자세히|자세하게)\S*(?:\s*(?:알려|설명)\S*(?:\s*(?:줘|주세요))?)?\s*[.!?~]*$"
)
_OTHER = re.compile(r"(?:말고|빼고)\s*(?:다른|딴)\s*(?:거|것|걸|메뉴|요리)")
_SHOPPING = re.compile(r"상품|찾아|사고|살래|추천|주문|배송|가격|\d\s*원|밀키트")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _last(state: dict | None) -> str:
    turns = (state or {}).get("turns") or []
    return str((turns[-1] or {}).get("stage") or "") if turns else ""


def _food(state: dict) -> str | None:
    """바로 앞에서 말하던 식품 — 식품 이야기의 첫 이름, 아니면 찾던 식품."""
    from app.services.chat import cond_change, food_talk

    if food_talk.live_topic(state):
        return next(iter(food_talk.live(state).get("foods") or []), None)
    return (
        cond_change.food_of(state) if state.get("mode") == "shopping" or _last(state).startswith("shopping") else None
    )


def mend(text: str | None, state: dict | None) -> str:
    """고쳐 읽은 말. 고칠 것이 없으면 받은 그대로."""
    from app.services.chat import first_read, followup, food_talk, use_talk

    s, t = state or {}, _t(text)
    for rx, word in _TYPO:
        t = rx.sub(word, t)
    fixed = t if t != _t(text) else (text or "")
    if len(t) > 60:
        return fixed
    last = _last(s)
    if last == "fr_cook":
        if m := _NTH.match(t):
            return f"{m['n']}번째 거 레시피"
        have = first_read.memo(s).get("have") or []
        if have and _OTHER.search(t) and not _SHOPPING.search(t):
            return f"새로 사지 않고 {have[0]}{_ro(have[0])} 만들 요리, {t}"
        return fixed
    if last == TEACHER and re.search(r"학원|과외|학습지|학년\S*\s*(?:끝|지)|졸업", t):
        who = "학원 선생님" if "학원" in t else "선생님"
        return f"{who}께 드릴 선물 추천해줘"
    if last == STAGE + "honey" and (
        m := re.match(r"^(?:그럼\s*)?(아카시아|야생화|밤|잡화|때죽|헛개)(?:꿀)?(?:로|으로|를|을)?\s", t)
    ):
        return f"{m[1]}꿀 추천해줘"
    if first_read.busy(s) or last.startswith("fr_calc"):
        return fixed
    if m := _EARLIER.match(t):
        rest = re.sub(r"^양(?:이|은)?\s*많은", "양이 제일 많은", m["rest"])
        return f"아까 {m['f']} 중에 {rest}"
    talk = bool(food_talk.live_topic(s))
    if talk and _THAT.match(t) and not use_talk.owns(t, s) and (food := _food(s)):
        return f"{food} 추천해줘"
    if (m := _AMOUNT.match(t)) and (talk or last.startswith("shopping")) and (food := _food(s)):
        unit = "kg" if m["u"].lower() in ("kg", "키로", "킬로") else "g"
        # 상품을 보던 중이면 크기만 바꾸는 말로 — 앞의 예산·뺄 것과 다시 찾는 한도를 그대로 지킨다
        return f"{food} {m['n']}{unit} 찾아줘" if talk else f"{m['n']}{unit}으로"
    if last.startswith("shopping") and _CHEAPEST.match(t):
        return "가격 낮은 순으로"
    if _LOOSE.search(t) and last.startswith("shopping") and (food := _food(s)) and food not in t:
        return "1개로" if followup.parse("1개로") and _kept(s) else f"{food} 낱개로 찾아줘"
    return fixed


def _kept(state: dict) -> bool:
    """보던 목록에 걸어 둔 조건이 있나 — 있으면 식품 이름으로 새로 찾지 않고 조건을 지킨다."""
    return bool(((state.get("followup") or {}).get("conds")) or (state.get("buy_conds") or {}).get("budget"))


def _ro(word: str) -> str:
    code = (ord(word[-1]) - 0xAC00) % 28 if "가" <= word[-1] <= "힣" else 0
    return "로" if code in (0, 8) else "으로"


# ── 바로 답할 말 ─────────────────────────────────────────────────────────────────────────────
_CART = re.compile(
    r"^(?:그럼\s*|이거\s*|그거\s*|이걸\s*|그걸\s*)?(?:(?:쿠팡\s*)?장바구니|카트)(?:에|에다)?\s*(?:좀\s*)?(?:넣|담)\S*(?:\s*(?:줘|주세요|줄래\S*))?\s*[.!?~]*$"
)
_ORDER = re.compile(
    r"^(?:그럼\s*|이거\s*|그거\s*|이걸로\s*|그걸로\s*)?(?:주문|결제|구매)\S{0,2}\s*(?:좀\s*)?(?:(?:대신\s*)?(?:해|넣어)\s*(?:줘|주세요|줄래\S*))\s*[.!?~]*$"
)
_ARRIVE = re.compile(
    r"^(?:(?:오늘|내일|모레)\s*(?:아침|점심|저녁|새벽|밤|오전|오후)?\S{0,2}\s*)(?:까지\s*)?(?:오는|도착하는|받을\s*수\s*있는|배송되는)\s*(?:거|것|상품|걸)\S{0,2}\s*(?:좀\s*)?(?:보여|찾아|추천|골라|있)\S*(?:\s*(?:줘|주세요))?\s*[.!?~]*$"
)
_ROCKET = re.compile(
    r"^(?:그럼\s*|그러면\s*)?로켓(?:배송|프레시)?\s*(?:되는\s*)?(?:거|것|상품)?\s*만\S{0,2}\s*(?:보여\S*|줘|\s)*[.!?~]*$"
)
_PHONE = re.compile(
    r"^(?:그럼\s*|혹시\s*)?(?:(?:고객\s*센터|상담|문의|여기)\s*)?(?:전화\s*번호|연락처)\S{0,3}\s*(?:뭐\S*|몇\s*번\S*|알려\S*|있\S*|어디\S*)?(?:\s*(?:줘|주세요))?\s*[.!?~]*$"
)
_TEACHER = re.compile(r"(?:담임|교과|학교)\s*(?:선생님|쌤|샘|교사)")
_GIVE = re.compile(r"선물|드리|드릴|보내|감사|챙겨")
_HONEY = re.compile(
    r"(?:진짜|가짜|천연|순수|사양)\s*(?:벌\s*)?꿀\S{0,4}\s*(?:.{0,12}(?:어떻게|알아|구별|구분|확인|맞|아닌지)|(?:이|은|는)?\s*(?:뭐|무슨|차이))|꿀.{0,8}(?:진짜|가짜).{0,10}(?:알|구별|구분|확인)"
)
_PREGNANT = re.compile(r"임신|임산부|임부")
_TUNA = re.compile(r"참치|다랑어")
_MAY = re.compile(r"먹어도|먹으면|괜찮|돼|되나|될까")
_COOKED = re.compile(r"익힌|익혀|구운|구우|통조림|캔|참치\s*캔")
_DRUNK = re.compile(r"과음|숙취|(?:술|소주|맥주)\S{0,2}\s*(?:.{0,8})(?:많이|너무|달렸|퍼)\S*\s*(?:마셨|마셔|먹었)|해장")
_BAD = re.compile(r"속(?:이|도)?\s*(?:.{0,6})(?:뒤집|안\s*좋|쓰리|쓰려|울렁|더부룩|불편|메슥)|죽겠|힘들")
_TROUBLE = re.compile(
    r"(?:굽|구우|구워|구웠|볶|끓이|끓여|튀기|튀겼|부치|부쳤|삶|찌|쪘|데치)\S*\s*(?:\S+\s+){0,2}(?:자꾸|계속|맨날|매번|왜\s*이렇게|다)\s*(?:부서|부스러|눌어|들러|달라\s*붙|타(?=[요네서버]|$|\s)|퍼지|퍼져|질겨|질기|터지|터져|뭉치|뭉쳐|물러|흐물)"
)
_BETTER = re.compile(
    r"^(?:그럼\s*|그러면\s*|차라리\s*)?(?P<f>[가-힣]{1,8}?)(?:이|가)\s*(?:더\s*)?(?:낫나|나을까|나아|낫겠|나으려나|낫지|좋을까|좋겠)\S{0,3}\s*[.!?~]*$"
)
_WITH = re.compile(
    r"^(?P<f>[가-힣]{2,8}?)(?:이랑|랑|하고|과|와)\s*(?:같이|함께)(?:\s*(?:둬|넣어|보관해)\S*\s*(?:돼\S*|되\S*|괜찮\S*)|는)?\s*[.!?~]*$"
)


def read(text: str | None, state: dict | None) -> dict | None:
    from app.services.chat import cond_change, cond_state, first_read, food_talk, fruit_keep

    t, s = _t(text), state or {}
    if not 3 <= len(t) <= 70:
        return None
    last = _last(s)
    if _CART.match(t) or _ORDER.match(t):
        return {
            "stage": STAGE + "cart",
            "md": "저는 **장바구니에 담거나 주문해 드릴 수 없어요.** 마음에 드는 상품을 누르시면 판매처가 열려요. 거기에서 담고 주문해 주세요.\n\n"
            "주문하기 전에 배송비와 도착일, 원재료 표시를 확인해 주세요.",
        }
    if _PHONE.match(t):
        return {
            "stage": STAGE + "phone",
            "help": True,
            "md": "저희는 **전화 상담을 하지 않아요.** 궁금한 것은 문의하기에 남겨 주시면 사람이 읽고 답해요.\n\n"
            "산 상품의 환불이나 배송은 **사신 곳의 고객센터**에서 처리해요. 번호는 그 판매처 앱의 고객센터에서 확인해 주세요.",
        }
    if _ROCKET.match(t) and last == STAGE + "arrive":
        return {
            "stage": STAGE + "arrive",
            "md": "네, **로켓배송 표시가 있는 것만** 골라 드릴게요. 어떤 식품을 찾으세요?",
            "chips": ["국 로켓배송으로 찾아줘", "빵 로켓배송으로 찾아줘", "과일 로켓배송으로 찾아줘"],
        }
    if _ARRIVE.match(t) and not cond_change.food_of(s):
        return {
            "stage": STAGE + "arrive",
            "md": "상품마다 **언제 도착하는지는 제가 볼 수 없어요.** 로켓배송 표시가 있는 상품은 골라 드릴 수 있고, 도착일은 판매처에서 주소를 넣으면 나와요.\n\n어떤 식품을 찾으세요?",
            "chips": ["국 로켓배송으로 찾아줘", "빵 로켓배송으로 찾아줘", "과일 로켓배송으로 찾아줘"],
        }
    if _TEACHER.search(t) and _GIVE.search(t) and not re.search(r"학원|졸업|작년|전\s*담임", t):
        return {
            "stage": TEACHER,
            "md": "**지금 아이를 맡은 담임선생님께는 작은 선물도 드리기 어려워요.** 청탁금지법 때문에 5만원 이하도 안 된다고 교육청이 안내해요.\n\n"
            "- 아이가 직접 쓴 **손편지나 카드**는 괜찮아요.\n"
            "- 졸업처럼 학사 일정이 끝난 뒤에는 드릴 수 있는 때도 있어요. 학교에 먼저 물어봐 주세요.\n\n"
            "학원 선생님이나 다른 분께 드릴 거라면 말씀해 주세요. 거기에 맞춰 골라 드릴게요.",
            "source": "경기도교육청의 청탁금지법 안내(2024년)를 바탕으로 정리했어요.",
            "chips": ["학원 선생님이에요", "감사 카드 문구 써 줘"],
        }
    if _HONEY.search(t):
        return {
            "stage": STAGE + "honey",
            "md": "**포장의 식품유형을 먼저 봐 주세요.** 색이나 향, 굳는 모습만으로는 가리기 어려워요.\n\n"
            "- **벌꿀**: 꿀벌이 꽃에서 모은 꿀이에요. 아카시아꿀, 야생화꿀, 밤꿀이 여기에 들어요.\n"
            "- **사양벌꿀**: 꿀벌에게 설탕을 먹여 만든 꿀이에요. 값이 싼 편이고, 벌꿀과 나누어 표시하게 되어 있어요.\n\n"
            "상품명에 '사양'이 없어도 상세 페이지의 식품유형까지 확인해 주세요.",
            "source": "식약처 안내를 바탕으로 정리했어요.",
            "chips": ["아카시아꿀 보여줘", "야생화꿀 보여줘"],
            "food": "꿀",
        }
    if (
        _TUNA.search(t)
        and _PREGNANT.search(t)
        and _MAY.search(t)
        or last == TUNA
        and (_COOKED.search(t) or _TUNA.search(t))
        and len(t) <= 30
    ):
        first = (
            "**익힌 참치도 종류에 따라 양을 지켜 주세요.**"
            if _COOKED.search(t)
            else "**참치는 임신 중에 양을 줄여 먹으라고 안내돼요.** 날것으로 드셔도 되는지는 제가 정해 드릴 수 없어요. 드시기 전에 담당 의사에게 물어봐 주세요."
        )
        return {
            "stage": TUNA,
            "md": f"{first}\n\n- **참치 통조림과 일반 생선**: 일주일에 모두 400g 이하\n- **횟감으로 쓰는 다랑어, 새치, 상어**: 일주일에 100g 이하\n\n"
            "수은 때문에 정한 양이라 익혀도 줄지 않아요. 드시는 약이나 병이 있으면 의사의 안내가 먼저예요.",
            "source": "식약처의 임신·수유 여성 생선 섭취 안내(2017년)를 바탕으로 정리했어요. 진료를 대신하지 않아요.",
        }
    if _DRUNK.search(t) and _BAD.search(t) and not re.search(r"추천|찾아|피를|토혈|쓰러|숨", t):
        return {
            "stage": STAGE + "drunk",
            "md": "많이 불편하시겠어요. 물부터 조금씩 드시고, 속이 받아 주면 **맵지 않은 맑은 국물**이 드시기 편해요. 어떤 쪽이 좋으세요?\n\n"
            "토가 멈추지 않거나 배가 심하게 아프면 병원에 가 주세요.",
            "chips": ["북엇국 찾아줘", "콩나물국 찾아줘", "누룽지 찾아줘"],
        }
    menu = s.get("listed") or {}
    if last == "fr_cook" == menu.get("stage") and (m := re.match(r"(첫|두|세|네)번째 거 레시피$", t)):
        names = menu.get("names") or []
        if 0 < len(names) <= "첫두세네".index(m[1]):  # 두 가지를 보여 줬는데 '세번째 걸로'
            return {
                "stage": last,
                "md": f"방금 보여 드린 메뉴는 {' 한두세네'[min(len(names), 4)]} 가지예요. **{'**, **'.join(names)}** 중에 어느 쪽을 자세히 볼까요?",
                "chips": [f"{n} 레시피 알려줘" for n in names[:3]],
            }
    if first_read.busy(s) and not food_talk.live_topic(s):
        return None
    if _TROUBLE.search(t) and not _SHOPPING.search(t):
        return {"talk": t, "topic": None}
    if (
        (m := _BETTER.match(t))
        and (last.startswith("shopping") or food_talk.live_topic(s))
        and first_read.search_known(m["f"])
    ):
        was, outs = cond_change.food_of(s), cond_state.excludes(s)
        if was and was != m["f"]:
            why = f"{', '.join(outs)}를 피해야 할 때 " if outs else ""
            return {
                "talk": f"{why}{was}보다 {m['f']} 쪽이 나은지 알려줘. 원재료에서 무엇을 봐야 하는지도",
                "topic": f"{was}, {m['f']}",
            }
    if (m := _WITH.match(t)) and last == fruit_keep.STAGE and (fruit := (s.get("fruit_keep") or {}).get("food")):
        return {
            "talk": f"{fruit}, {m['f']} 냉장고에 같이 보관해도 되는지와 보관하는 방법",
            "topic": f"{fruit}, {m['f']} 같이 보관",
        }
    return None
