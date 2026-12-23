"""조건을 한 문장으로 · 뺀 조건이 그대로인지 확인 (2026-12-19 시험 PDF 8 '예산 변경 및 취소').

시험: '최종 조건을 한 문장으로 정리해 줘'에 조건 목록을 따로따로(예산 1만 원과 2만 원이 함께) 보였고,
'초콜릿 제외한 건 그대로야'에는 초콜릿 후보 안에서 초콜릿을 빼 0개를 보였다.
조건은 cond_state.view(state) 한 곳에서 읽는다 — 화면의 '지금 조건'과 같은 것. AI 호출 없음.
"""

from __future__ import annotations

import re

# 2026-12-19 시험 PDF 11: '지금 정한 것부터 정리해 줘'를 '정한'으로 찾았다
_STATUS = re.compile(
    r"(?:지금|여태|지금까지|아까)?\s*(?:정한|말한|얘기한|정해진|고른)\s*(?:것|거|조건|내용)\S*\s*(?:만|부터)?\s*.{0,4}(?:정리|요약|알려|말해)"
)
_ONE = re.compile(
    r"조건\S*\s*.{0,10}(?:한\s*문장|한\s*줄|짧게|간단히|한마디)|(?:한\s*문장|한\s*줄)\S*\s*(?:으로|로)?\s*.{0,6}조건"
)
_KEEP = re.compile(
    r"^(?:그리고\s*)?(?P<w>[가-힣A-Za-z]{1,10}?)(?:을|를|은|는)?\s*(?:제외한|뺀|빼기로\s*한|빼는)\s*(?:건|거|것|조건)\S*\s*(?:은|는)?\s*"
    r"(?:그대로|유지)(?:야|예요|이야|지|죠|해|해\s*줘|하고)?\s*[.!?]?$"
)


def read(text: str) -> dict | None:
    t = " ".join((text or "").split())
    # 2026-12-22: '… 취소, 그냥 3만 원 이하로 유지하고 최종 조건 한 문장으로 정리해 줘' — 앞말이 길어도 부탁은 정리다
    if 50 < len(t) <= 120 and _ONE.search(t) and not re.search(r"찾아|추천|골라|보여", t):
        return {"kind": "one_line"}
    if not t or len(t) > 50:
        return None
    if _ONE.search(t) or _STATUS.search(t):
        return {"kind": "one_line"}
    if m := _KEEP.search(t):
        return {"kind": "keep", "word": m.group("w")}
    return None


def _bat(w: str) -> bool:
    c = w[-1:] if w else ""
    return bool(c and "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28)


def one_line(state: dict) -> str:
    from app.services.chat import cond_state

    v = cond_state.view(state)
    lines = [x["text"] for x in v["must"] + v["prefer"] + v["context"]]
    food = v["food"]
    rest: list[str] = []
    excl, budget = [], None
    alone = roomy = small = hype = False
    group, ship_note = None, False
    for x in lines:
        if m := re.match(r"^(\d+)명(?:\s*·\s*1인당\s*(\d+)개\s*→\s*총\s*\**(\d+)개\**)?$", x):
            n, per, tot = m.groups()
            group = f"{n}명에게 {'하나씩' if per == '1' else f'{per}개씩'}, 총 {tot}개" if per else f"{n}명이 드실"
            continue
        if x.startswith("전체 예산 "):
            ship_note = "확인 필요" in x
            x = re.sub(r"\s*\(.*\)$|\s*·\s*배송비 포함 총액$", "", x).replace("전체 예산 ", "전체 ")
        if m := re.match(r"^'(.+?)'\s*빼기$|^(.+?)\s*빼고$", x):
            excl.append(m.group(1) or m.group(2))
        elif re.search(r"\d+(?:\.\d+)?만원|\d[\d,]*원", x) and not budget and re.search(r"이하|이상|대|~|정도", x):
            budget = x
        elif re.search(r"혼자", x):
            alone = True
        elif re.search(r"넉넉|많아도", x):
            roomy = True
        elif re.search(r"작은\s*구성|큰\s*묶음|맛보기", x):
            small = True
        elif re.search(r"유행만으로", x):
            hype = True
        else:
            rest.append(x)
    if roomy:  # 양을 넉넉하게 해도 된다고 했으면 '작은 구성·맛보기'는 말하지 않는다
        small = False
    ship = next((x for x in rest if x.startswith("배송지")), None)
    rest = [x for x in rest if x != ship and not x.startswith("회사·모임에서 나눠")]
    if group:  # 단체 준비: '30명에게 하나씩, 총 30개를 준비하고 한 곳으로 받으며 전체 예산은 4만 원'
        parts = [f"**{group}**를 준비하"]
        if ship:
            parts.append("한 곳으로 받으" if ship.endswith("1곳") else f"{ship.replace('배송지 ', '')}으로 받으")
        if budget:
            parts.append(f"예산은 **{budget}**")
        sent = (
            "지금까지는 "
            + ("고 ".join(parts[:1]) + ("고 " + "며 ".join(parts[1:]) if len(parts) > 1 else ""))
            + "예요."
        )
        sent += f" 어떤 식품으로 할지는 {'**' + food + '**로 정했어요' if food else '아직 정하지 않았어요'}."
        if ship_note:
            sent += " 배송비를 예산에 넣을지는 아직 정하지 않았어요."
        if rest:
            sent += " 그 밖에 " + " · ".join(rest) + " 조건도 지켜요."
        return sent
    if food:
        head = (f"{'·'.join(excl)}{'을' if _bat(excl[-1]) else '를'} 뺀 " if excl else "") + food
        main = f"{head}{'을' if _bat(food) else '를'}" + (f" **{budget}**로" if budget else "") + " 찾고 있"
    else:
        # 2026-12-20 시험: '예산은 예산 1만원 이하 · 배송비 포함 총액이어요' — 앞의 '예산'을 떼고 받침에 맞춰 잇는다
        b = re.sub(r"^예산\s*", "", budget) if budget else None
        main = "아직 식품은 정하지 않았" + (f"고, 예산은 **{b}**{'이' if _bat(b) else ''}" if b else "")
    tails = []
    if alone and roomy:
        tails.append("혼자 드실 용도이고 양은 조금 넉넉해도 괜찮아요")
    elif alone or small:
        tails.append(("혼자 드실 용도라 " if alone else "처음 맛보기라 ") + "작은 구성을 먼저 봐요")
    elif roomy:
        tails.append("양은 조금 넉넉해도 괜찮아요")
    if hype:
        tails.append("유행만으로는 권하지 않아요")
    if not food and excl:
        tails.append("·".join(excl) + ("은" if _bat(excl[-1]) else "는") + " 빼요")
    if not food and budget:
        out = main + ("고, " + ", ".join(tails) + "." if tails else ("에요." if main.endswith("이") else "예요."))
    else:
        out = main + ("고, " + ", ".join(tails) + "." if tails else "어요.")
    if rest:
        out += " 그 밖에 " + " · ".join(rest) + " 조건도 지켜요."
    return out


def keep(state: dict, word: str) -> str:
    from app.services.chat import cond_state

    ex = cond_state.excludes(state)
    hit = [w for w in ex if word in w or w in word]
    if hit:
        return f"네, **{hit[0]}** 빼기는 그대로예요. 예산이나 양을 바꿔도 이 조건은 유지할게요."
    return f"지금 조건에는 **{word}** 빼기가 없어요. 빼 드릴까요? '{word} 빼 줘'라고 말씀해 주세요."
