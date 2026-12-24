"""상품을 찾는 말이 아닌 이어지는 말 — 설명·확인·기다림 (2026-12-17 사용자 시험 PDF 1~18 · claude/dialog_pdf18_2026-12-17.md).

운영에서 '같은 방법을 또 하라는 건 아니지?'는 '방법'을, '이걸 먹으면 스트레스가 풀린다는 거야?'는 '스트레스'를 상품으로 검색했다.
- detect: 물은 것에 새 검색 없이 답한다 → {'kind': 'say', 'op', 'md', 'chips'}. 모르는 말투는 follow_ai 가 같은 op 로 보낸다.
- target_ok: 이야기 중에 새로 검색해도 되는 말인지 — 찾을 식품이 보이거나 찾아 달라는 말일 때만. 아니면 되묻는다.
  낱말을 막는 표가 아니라 '무엇을 찾는지 있는가'로 본다 ('리뷰'·'방법'을 금지어로 두지 않는다).
"""

from __future__ import annotations

import re

CERT = re.compile(r"유기농|무농약|무항생제|친환경|HACCP|해썹|GAP", re.I)
_CERT_ASK = re.compile(
    r"인증\S*\s*(?:받은\s*)?(?:거|것|게|상품|제품)?\s*(?:아냐|아니야|아닌가|맞|이야|인가|인지|된\s*(?:거|것)|확실|진짜)|(?:믿어도|진짜|확실)\S*\s*(?:돼|되|야|해|한)"
)
_SPLIT = re.compile(
    r"(?:확인|인증)\s*(?:이\s*)?(?:안|못)\s*(?:된|한)\s*(?:것|거|상품|제품|건)\S*\s*.{0,8}(?:따로|나눠|구분|빼)"
)
_EFFECT = re.compile(
    r"(?:먹|마시|드시)\S*\s*.{0,10}(?:스트레스|기분|우울|피로|잠|면역|살|혈당|건강|몸)\S*\s*.{0,8}(?:풀|좋아|나아|낫|사라|올라|빠|내려|되는|된다)"
)
_NO_REPEAT = re.compile(
    r"(?:같은|그|아까)\s*(?:방법|걸|거|것)\S*\s*.{0,6}(?:또|다시|반복).{0,10}(?:아니|거지|말라|건가|거야)"
)
_LIMIT = re.compile(
    r"(?:살리|되살|복구|되돌리|고치)\S*\s*.{0,8}(?:어렵|못|안\s*되|불가|힘들)|(?:어렵|안\s*된|못\s*한)다고\s*(?:솔직히\s*)?(?:말|얘기|해)"
)
_WAIT = re.compile(
    r"(?:사진|링크|캡처|이름|주소)\S*\s*.{0,14}(?:보여\s*줄게|보여\s*드릴게|보낼게|보내\s*줄게|올릴게|찾아\s*볼게|알아\s*볼게|알려\s*줄게|가져올게)"
)
_NEW_ONE = re.compile(
    r"^(?:이|그|요|저)\s*(?:신제품|신상품?|제품|상품)\s*.{0,10}(?:있는지|나왔는지|파는지|나온\s*(?:건지|거)|확인)"
)
_OTHER = re.compile(
    r"(?:친구|동료|지인|부모님|선생님|동생|언니|오빠|누나|형)\S*\s*.{0,10}(?:선물|줄\s*(?:거|것)|드릴\s*(?:거|것))"
)
_WHY_NONE = re.compile(r"(?:왜|무엇\s*때문|뭐\s*때문|이유)\S*\s*.{0,14}(?:없|못\s*찾|안\s*나)(?!.{0,20}(?:추천|보여\s*(?:줬|준)))")
_END = re.compile(r"(?:\?|[가-힣]\s?(?:지|야|아|어|까|니|나|요|게|래|네|다|데|줘|마|돼|해|자|걸|냐|라))[\s.!?~]*$")
_WANT = re.compile(
    r"추천|찾아\s*(?:줘|주|봐|줄래|달)|골라|보여\s*(?:줘|주)|사고\s*싶|먹고\s*싶|살래|사려|살까|주문|검색|구매|최저가|레시피|만드는\s*법|끓이는\s*법|얼마|파는|팔아|파니|파나|어때|궁금|"
    r"사야|필요|당기|당겨|땡기|땡겨|담을|담아|먹을\s*(?:건데|거야|거)|뭐\s*먹|뭐가\s*좋|떨어졌|(?:있어|있나|있니|없어|없나|있을까)[\s.!~]*\?"
)
# 이것만 남으면 찾을 이름이 없는 말
_EMPTY = re.compile(
    r"(?:이|그|저|같은|다른|조건|제품|상품|후보|가격|리뷰|후기|방법|이유|이름|사진|순서|기준|정렬|목록|변경|설명|확인|모두|전부|그냥|그러면|그럼|없더라도|무엇|왜|지금|방금|"
    r"아까|앞|처음|다시|또|더|좀|만|것|거|걸|게|건|따|지키|맞|있|없|안|못|된|한)(?:는|은|던|을)?"
)

CERT_SOURCE = {
    "query": "찾기쉬운 생활법령 — 유기가공식품 인증제도",
    "url": "https://www.easylaw.go.kr/CSA/template/hwp/csm/1007/3-2-1-18/parsed/content.view.html",
    "check": "인증받은 제품만 유기농 이름·표시 사용, 인증정보는 친환경인증관리 정보시스템에서 조회",
}
CERT_MD = (
    "**상품명만으로는 인증됐다고 확인할 수 없어요.**",
    "- **원칙** — 가공식품은 인증받은 제품만 '유기농' 이름과 인증 표시를 쓸 수 있어요.\n"
    "- **그래도 모르는 것** — 제가 받는 것은 판매자가 적은 상품명뿐이에요. 인증번호나 인증서를 본 것이 아니에요.",
    "**확인하는 방법** — 상품 상세나 포장에서 **인증마크와 인증번호**를 찾아, 국립농산물품질관리원의 '친환경 인증관리 정보시스템'에서 번호로 조회해 보세요.",
)
CERT_LEAD = (
    "**인증 여부는 확인하지 못했어요.** 아래는 상품명에 '{w}' 표기가 있는지만 본 결과예요. "
    "인증된 것만 원하시면 상세 화면에서 인증마크와 인증번호를 확인해 주세요."
)


def _t(text: str) -> str:
    return " ".join((text or "").split())


def _last(state: dict) -> str:
    return ((state.get("turns") or [{}])[-1] or {}).get("stage") or ""


def cooking(state: dict) -> dict | None:
    """바로 앞까지 조리 문제를 상담하고 있었으면 그 요리와 해 본 조치."""
    if not _last(state).startswith("cooking"):
        return None
    from app.services.kitchen import advice

    note, tip = state.get("cook_note") or {}, state.get("cook_tip") or {}
    tried = [advice.ACTION.get(x.get("action")) for x in (note.get("tried_results") or [])]
    return {"dish": note.get("dish") or tip.get("dish") or "", "tried": list(dict.fromkeys(x for x in tried if x))}


def cert_md(word: str) -> list[str]:
    if re.search(r"후기|리뷰|평점|별점", word or ""):
        return [
            "**후기와 평점은 확인하지 못했어요.** 제가 받는 상품 정보에는 상품명·값·배송 표시만 있어요. 후기 수와 내용은 판매처 상품 페이지에서 봐 주세요."
        ]
    if re.search(r"유기농|무농약|친환경|무항생제", word or ""):
        return list(CERT_MD)
    return [
        CERT_MD[0],
        "제가 받는 것은 판매자가 적은 상품명뿐이에요. 인증서나 인증번호를 본 것이 아니라서, 상품 상세나 포장에서 **인증 표시와 번호**를 직접 확인해 주세요.",
    ]


_BRIX = re.compile(r"(\d{1,2}(?:\.\d)?)\s*(?:brix|브릭스|bx)(?![a-z])", re.I)


def brix_md(text: str, cards: list[dict]) -> str | None:
    """'16brix 사과' — 찾은 상품 중 상품명에 그 당도가 적힌 것이 있는지 (2026-12-17 사용자 PDF: 조건이 말없이 빠졌다)."""
    m = _BRIX.search(text or "")
    if not m or not cards:
        return None
    want = float(m[1])
    hit = [c for c in cards if any(float(x) >= want for x in _BRIX.findall(c.get("title") or ""))]
    tail = "당도 숫자는 판매자가 적은 값이라 실제 맛을 보장하지는 않아요."
    if not hit:
        return (
            f"**{want:g}brix 이상인지는 확인하지 못했어요.** 찾은 {len(cards)}개의 상품명에 {want:g}brix 이상이라고 적힌 것이 없어요. "
            f"아래는 당도 조건 없이 고른 후보예요. '고당도' 표기만으로는 몇 brix인지 알 수 없어요. 상세 화면의 당도 표시를 확인해 주세요."
        )
    names = " · ".join(f"'{(c.get('title') or '')[:28]}'" for c in hit[:3])
    return f"상품명에 **{want:g}brix 이상**이라고 적힌 것은 {len(hit)}개예요: {names}. 나머지는 당도를 확인하지 못했어요. {tail}"


def about(text: str, card: dict, cards: list[dict], state: dict) -> dict | None:
    """카드의 [이 상품 질문]을 누르고 보낸 말 — 그 상품으로 답한다. 새로 찾는 말이면 None (2026-12-17)."""
    from app.services.chat import ask_judge, next_say, price_why, ref_intent

    t = _t(text)
    title = card.get("title") or ""
    if (q := ref_intent.card_question(t)) and q["kind"] == "why" and q["n"] in (None, card.get("rank")):
        return {"kind": "say", "op": "about", "md": price_why.why_picked(card), "chips": []}
    # 2026-12-24 사용자 PDF: '왜 이리 비싸요?'에 확인하지 못한다고만 했다 — 카드에 있는 값·양으로 나눠 보고 견준다
    why = price_why.read(re.sub(re.escape(title), " ", t))
    if why == "tell":  # '설명만 해달랬지 다른 거 찾으란 건 아니야'
        return {"kind": "say", "op": "about", "md": price_why.answer(why, card, cards), "chips": []}
    if re.search(r"추천|찾아\s*(?:줘|주)|검색|최저가|(?:낮은|싼|높은|적은|많은)\s*순|레시피|만드는\s*법|비슷한|대안|다른\s*(?:거|것|상품|제품)", t):
        return None
    if ask_judge.BUY.search(t) and not ask_judge._NO_BUY.search(t):
        return {"kind": "say", "op": "about", "md": ask_judge.nth_md(0, card, cards), "chips": []}
    if (got := detect(t, state)) is not None:
        return got
    attrs = [k for k, rx in next_say.ATTRS.items() if rx.search(t)]
    if why and not _food(price_why.new_words(t, title)):
        return {"kind": "say", "op": "about", "md": price_why.answer(why, card, cards), "chips": list(price_why.CHIPS)}
    if attrs:
        md = next_say.nth_md({"n": card.get("rank") or 1, "attrs": attrs}, card, len(cards))
        md[0] = f"**{title}**"
        return {"kind": "say", "op": "about", "md": md, "chips": []}
    if _food(re.sub(re.escape(title), " ", t)) or not _END.search(t):
        return None
    price = f"{card['price']:,}원" if card.get("price") else "값은 확인하지 못했어요"
    return {
        "kind": "say",
        "op": "about",
        "md": [
            f"**{title}** 말씀이시죠. 제가 아는 것은 상품명과 {price}, 배송 표시까지예요. 물으신 내용은 이 정보로는 **확인하지 못해요.**",
            "판매처 상세 화면을 확인해 주세요. 값이 비싼 편인지, 양이 얼마나 되는지, 함께 보여 드린 상품과 무엇이 다른지는 여기서 셈해 드릴 수 있어요.",
        ],
        "chips": [],
    }


def certified(text: str) -> str | None:
    """'유기농 인증이 확인된 과자만' → '유기농' — 인증을 조건으로 건 쇼핑 말."""
    m = CERT.search(text or "")
    return m.group(0) if m and "인증" in text else None


def detect(text: str, state: dict) -> dict | None:
    from app.services.chat import brief, shop_faq, shown_ask

    t = _t(text)
    if not t or len(t) > 90:
        return None
    shown, b, cook = shown_ask.base(state), brief.active(state), cooking(state)
    if cook:
        if _NO_REPEAT.search(t):
            return say("no_repeat", state)
        if _LIMIT.search(t) and not _WANT.search(t):
            return say("admit_limit", state)
    if CERT.search(t) and _CERT_ASK.search(t) and not re.search(r"추천|찾아|골라|보여", t):
        return say("ask_cert", state, t)
    if shown and _SPLIT.search(t):
        return say("split_unknown", state)
    if (shown or b) and _EFFECT.search(t) and not re.search(r"추천|찾아\s*줘|골라", t):
        return say("ask_effect", state)
    if _WAIT.search(t):
        return say("wait", state)
    if not shown and not (state.get("talk") or {}) and _NEW_ONE.search(t):
        return say("which_new", state)
    if state.get("check_label") and _OTHER.search(t) and not _WANT.search(t):
        return say("other_person", state)
    if (
        (shown or b)
        and _WHY_NONE.search(t)
        and not shop_faq.WHY_EMPTY.search(t)
        and re.search(r"후보|상품|제품|결과|나오|없", t)
        and not _food(t)
    ):
        return say("why_none", state)
    return None


def say(op: str, state: dict, text: str = "") -> dict | None:
    """op 의 답 — 지금 상태에서 답할 수 없으면 None."""
    from app.services.chat import brief, shown_ask

    shown, b, cook = shown_ask.base(state), brief.active(state), cooking(state)
    cards = [c for c in (shown or {}).get("cards") or [] if c.get("title")]
    conds = brief.conds(b) if b else []
    md: list[str] = []
    chips: list[str] = []
    if op == "ask_cert":
        md, chips = (
            cert_md(text if re.search(r"후기|리뷰|평점|별점", text) else f"{text} {(shown or {}).get('query') or ''}"),
            ["가격 낮은 순으로"] if cards else [],
        )
    elif op == "ask_effect" and not (shown or b):  # 건강 이야기 중 — 앞 답은 그대로다
        from app.services.chat import next_say

        md = next_say.press_md(True, [])
    elif op == "ask_effect":
        md = [
            "**아니요, 그런 효과가 있다는 뜻은 아니에요.** 상황에 맞춰 드시기 편한 것을 골랐을 뿐, 먹으면 몸이나 기분이 나아진다고 확인한 자료는 없어요.",
            "맛있는 한 끼가 잠깐 쉬어 가는 시간은 될 수 있어요. 힘든 날이 길어지면 가까운 분이나 전문가와 이야기해 보셔도 좋아요."
            if b and b.get("mood")
            else "건강 때문에 고르시는 거라면 의사나 약사와 먼저 상의해 주세요.",
        ]
        chips = ["가격 낮은 순으로"] if cards else []
    elif op == "split_unknown" and cards:
        md = [split_md(cards, (shown or {}).get("query") or "", conds)]
        chips = ["가격 낮은 순으로"]
    elif op == "wait":
        md = [
            "네, 천천히 찾아보세요. **채팅에서 사진은 볼 수 없어요.** 찾으시면 포장에 적힌 **제품 이름**을 적어 주세요.",
            "이름이 안 보이면 모양, 맛, 어디에 쓰실지만 알려 주셔도 함께 좁혀 볼게요.",
        ]
    elif op == "which_new":
        md = [
            "**어떤 제품인지 이름을 알려 주세요.** 보신 이름이나 판매처를 적어 주시면 찾은 기록이 있는지 확인해 볼게요."
        ]
    elif op == "other_person":
        md = [
            "네, 이번에는 **친구분이 드실 선물**로 볼게요. 손님이 드실 것을 고를 때는 앞서 말씀드린 성분 표시 안내를 그대로 붙일게요.",
            "어떤 종류를 생각하세요? 예산도 알려 주시면 맞춰 볼게요. 예: '2만원대 디저트 선물 추천해 줘'",
        ]
        chips = ["2만원대 디저트 선물 추천해 줘"]
    elif op == "no_repeat" and cook:
        did = " · ".join(cook["tried"])
        md = [
            f"네, 그 뜻이 아니에요. {f'**{did}**는 이미 해 보셨으니 다시 권하지 않을게요.' if did else '이미 해 보신 방법은 다시 권하지 않을게요.'}",
            "앞에서 말씀드린 것 가운데 아직 안 해 보신 방법만 해 보시면 돼요. 그것도 해 보셨다면 어떻게 됐는지 알려 주세요.",
        ]
    elif op == "admit_limit" and cook:
        dish = f"이 {cook['dish']}" if cook["dish"] else "이번 것"
        md = [
            f"**네, 솔직히 {dish}을(를) 처음 상태로 되돌리기는 어려워요.** 이미 일어난 변화라, 할 수 있는 것은 드시기 조금 나아지게 하는 정도예요.".replace(
                "을(를)", "을" if _bat(dish) else "를"
            ),
            "속이 덜 익은 것 같으면 그대로 드시지 말고 충분히 익혀 주세요. 다음에 덜 그렇게 되는 방법은 원하시면 따로 알려 드릴게요.",
        ]
        chips = ["다음에 잘 만들고 싶어"]
    elif op == "why_none":
        md = [why_md(cards, conds)]
        chips = ["가격 낮은 순으로"] if cards else []
    return {"kind": "say", "op": op, "md": md, "chips": chips} if md else None


def _bat(w: str) -> bool:
    c = ord((w or " ")[-1]) - 0xAC00
    return 0 <= c < 11172 and c % 28 != 0


def split_md(cards: list[dict], query: str, conds: list[str]) -> str:
    """보여 준 상품을 근거로 나눈다 — 우리가 확인한 것은 상품명 표기뿐이다."""
    from app.services.chat.ref_intent import circled

    m = CERT.search(query) or CERT.search(" ".join(conds))
    if not m:
        what = f"(지금 조건: {' · '.join(conds)})" if conds else ""
        return (
            f"보여 드린 {len(cards)}개는 상품명·값·배송 표시까지만 확인했어요{what}. "
            "**맛, 후기 수, 원재료, 인증은 모두 확인하지 못한 것**이에요. 특히 확인하고 싶은 것을 알려 주시면 그 기준으로 나눠 볼게요."
        )
    w = m.group(0)
    no = lambda c: circled(int(c.get("rank") or 0)) if c.get("rank") else "·"  # noqa: E731
    has, not_ = [c for c in cards if w in (c.get("title") or "")], [c for c in cards if w not in (c.get("title") or "")]
    lines = ["**인증이 확인된 상품은 아직 없어요.** 상품명 표기로만 나누면 이래요.", ""]
    lines.append(
        f"- **'{w}' 표기 있음** {len(has)}개 — {' '.join(no(c) for c in has) or '없음'} (인증번호는 확인 못 함)"
    )
    lines.append(f"- **표기 없음** {len(not_)}개 — {' '.join(no(c) for c in not_) or '없음'}")
    return "\n".join(lines) + "\n\n상세 화면의 인증마크와 인증번호를 보시면 확인하실 수 있어요."


def why_md(cards: list[dict], conds: list[str]) -> str:
    head = f"지금 조건은 **{' · '.join(conds)}**이에요. " if conds else "지금 걸어 둔 조건은 없어요. "
    if cards:
        from app.services.chat.challenge import main_cards

        n = len(main_cards(cards) or cards)     # 접어 둔 대용량·냉동은 '보여 드린' 수에 넣지 않는다
        return (
            head
            + f"맞는 상품이 아예 없는 것은 아니고, 방금 {n}개를 보여 드렸어요. 어떤 점이 맞지 않는지 알려 주시면 그 조건으로 다시 볼게요."
        )
    return (
        head
        + "판매처 검색에서 받은 상품 가운데 이 조건에 모두 맞는다고 확인되는 것이 없었어요. 상품이 세상에 없다는 뜻은 아니에요. 조건을 바꾸지 않고 두었어요."
    )


# ── 이야기 중에 새로 검색해도 되는 말인가 ───────────────────────────────────────────────
def _food(t: str) -> bool:
    from app.services.chat import brief, query_norm, shop_ask, trend_judge

    if shop_ask._food(t) or trend_judge.food_in(t):
        return True
    flat = re.sub(r"\s+", "", t)
    return any(len(w) >= 2 and w in flat for w in {*(r["name"] for r in brief._rows()), *query_norm._food_words()})


def target_ok(text: str) -> bool:
    """찾을 것이 있는 말이면 True. 짧은 이름('설향 딸기')·식품 이름·'○○ 사고 싶어'는 그대로 검색한다."""
    t = _t(text)
    if _food(t) or not _END.search(t) or len(t.split()) <= 1:
        return True
    if re.search(
        r"뭐\s*먹|먹을\s*(?:건데|거)|(?:아침|점심|저녁|간식|반찬|국|안주)\s*거리", t
    ):  # '저녁 뭐 먹지' — 이름은 없지만 새로 고르려는 말
        return True
    if not _WANT.search(t):
        return False
    rest = _WANT.split(t)[0]
    words = [re.sub(r"(?:은|는|이|가|을|를|도|만|의|에|로)$", "", w) for w in re.split(r"[\s,.!?~]+", rest) if w]
    return any(w and not _EMPTY.fullmatch(w) for w in words)
