"""간식 찾기 흐름에서 조건 일부만 바꾸기·되묻기 — 2026-12-21 사용자 시험 ①~⑥ · 기본 연속 대화 36차례.

trend_snack(조건 저장·검색)과 snack_find(새 대화에서 맛으로 찾기)가 읽던 말 위에 더한다.
조건은 계속 한 곳(state['tsnack']['conds'])에만 두고, 여기서는 '무엇이 바뀌었나'와 '검색 없이 답할 말'만 정한다.

읽는 것 (follow — 조건을 바꾸는 말)
- 종류 빼기·되살리기: '떡은 빼 줘' · '떡도 조금은 괜찮아' → conds['no'] (필수로 고르지는 않는다)
- 식감 풀기: '쫀득함은 꼭 아니어도 돼. 바삭한 것도 괜찮아' → want 에서 빼고 conds['loose'] (둘 중 아무거나)
- 표기 하나 허용: '크림은 조금 들어가도 괜찮아. 너무 느끼하지만 않으면 돼' → conds['allow'] — 느끼함 기피는 그대로
- 만들기 재료 빼기: '스프레드나 만들기 재료는 빼 줘' → ready (완제품만)
- 트렌드 풀기: '요즘 뜨는 게 아니어도 괜찮아' → conds['trend_off']

검색 없이 답하는 말 (talk)
- keep: '단맛이랑 예산은 그대로야' · changed: '지금 뭐가 바뀌었어?' / '방금 바뀐 조건만'
- evidence: '쫀득하다는 건 어디서 확인했어?' · form: '완제품인 근거' · sort: '가격 낮은 순으로'
- back: '아까 목록으로 돌아가 줘' · hold: '오늘은 안 살게' · stop: '지금은 추가로 찾지 마'
- recheck: '지금 조건으로도 맞는지 다시 점검해 줘' · over: '예산을 넘는 건 빼고 나머지만' · end: '없으면 여기까지'
- pick_n: '두 개만 골라줘'

판정은 늘 상품명·판매처 표시로만 — 맛을 이름으로 짐작하지 않는다. 표기가 없으면 '확인 못 함'이지 '없음'이 아니다.
"""

from __future__ import annotations

import re

# 상품명에 '과자'가 없어도 과자인 이름 — '해태 홈런볼 초코'를 과자로 못 알아봤다 (2026-12-24 실제 상품)
SNACK_NAMES = (
    "고래밥", "초코송이", "초코파이", "오예스", "몽쉘", "칸쵸", "빼빼로", "오레오", "홈런볼", "맛동산", "새우깡", "포카칩", "꼬깔콘", "꼬북칩",
    "크래커", "비스킷", "웨하스", "쿠키",
)  # fmt: skip

# ── 종류 빼기 ──────────────────────────────────────────────────────────────────────────────────────────────────────
# 손님이 말한 종류 → 식품 이름·상품명에서 그 종류로 볼 표기 (이름에 적힌 것만 본다)
KINDS: dict[str, str] = {
    "떡": r"떡(?!볶이)|인절미|모찌|경단|송편|절편|백설기|증편|가래떡",
    "젤리": r"젤리|구미|곤약젤리",
    "초콜릿": r"초콜릿|초코",
    "쿠키": r"쿠키",
    "과자": r"과자|스낵|칩|" + "|".join(SNACK_NAMES),
    "사탕": r"사탕|캔디",
    "마카롱": r"마카롱",
    "약과": r"약과",
    "양갱": r"양갱",
    "케이크": r"케이크|케익",
    "빵": r"빵|브레드",
    "견과": r"견과|아몬드|호두|땅콩|캐슈",
    "강정": r"강정",
    "말랭이": r"말랭이",
    "푸딩": r"푸딩",
}
_ALIAS = {"초코": "초콜릿", "캔디": "사탕", "케익": "케이크", "견과류": "견과", "스낵": "과자"}
_KIND_WORD = "|".join(sorted({*KINDS, *_ALIAS}, key=len, reverse=True))
_NO = re.compile(rf"({_KIND_WORD})\S{{0,2}}\s*(?:(?:종류|계열|쪽|맛|들어간\s*(?:거|것|건))\S{{0,2}}\s*)?(?:은|는|도|류)?\s*(?:빼|제외|별로|말고|싫|안\s*먹|극혐|질색)")
NO_PHRASE = re.compile(_NO.pattern + r"\S{0,3}")
_NO_OFF = re.compile(
    rf"({_KIND_WORD})\S{{0,2}}\s*(?:도|은|는)\s*(?:조금은?|좀|약간)?\s*(?:괜찮|상관\s*없|돼|좋아|먹어도|다시\s*넣)"
)

# 2026-12-21 사용자 PDF '간식': '떡 전부 싫다는 건 아니고' — 앞에서 한 제외를 푸는 정정이다 (새 제외로 읽지 않는다)
_NO_FIX = re.compile(
    rf"({_KIND_WORD})\S{{0,2}}\s*(?:전부|전체|모두|다|아예|무조건)?\S{{0,2}}\s*(?:싫|빼|제외|안\s*먹|못\s*먹)\S{{0,4}}\s*"
    r"(?:(?:건|것|게|거|뜻|말|얘기)\S{0,2}\s*)?아니"
)
_LIMIT = re.compile(r"(한|하나|두|둘|세|셋|[1-5])\s*(?:개|가지)?\s*(?:까지만|까지|이내|이하|넘지)(?!\s*(?:원|만))")
_LIMIT_N = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3}


def kind_of(word: str) -> str:
    return _ALIAS.get(word, word)


def kind_hit(name: str, kinds: list[str] | None) -> str | None:
    """이름에 뺀 종류의 표기가 있으면 그 종류."""
    for k in kinds or []:
        if re.search(KINDS.get(k, re.escape(k)), name or ""):
            return k
    return None


# ── 식감 풀기 · 표기 허용 ─────────────────────────────────────────────────────────────────────────────────────────
def _loose(t: str) -> tuple[list[str], list[str]]:
    """('꼭 아니어도 되는 맛·식감', '…도 괜찮다고 한 맛·식감')."""
    from app.services.chat import taste_pref

    off, also = [], []
    for k, a in taste_pref.ATTRS.items():
        if re.search(
            rf"(?:{a['say']})\S{{0,4}}\s*(?:은|는)?\s*(?:꼭|굳이|딱히|반드시)?\s*(?:아니어도|아니라도|안\s*그래도|없어도|아니면\s*어때)",
            t,
        ):
            off.append(k)
        elif re.search(rf"(?:{a['say']})\S{{0,4}}\s*(?:거|것|건|쪽)?\S{{0,1}}\s*도\s*(?:괜찮|좋|돼|상관\s*없)", t):
            also.append(k)
    return off, also


_ALLOW = re.compile(
    r"(크림|버터|치즈|초코|초콜릿)\S{0,2}\s*(?:은|는|이|가)?\s*(?:조금|약간|좀)?\s*(?:들어가도|들어\s*있어도|있어도|괜찮|상관\s*없)"
)
_READY_MORE = re.compile(
    r"만들기\s*재료|제조\s*재료|베이킹\s*재료|재료(?:는|면|라면)?\s*(?:빼|제외)|스프레드\S{0,2}.{0,12}(?:빼|제외)|완제품(?:만|으로)"
)
_TREND_OFF = re.compile(
    r"(?:요즘\s*)?(?:뜨는|유행하는|인기\s*있는|트렌드)\s*(?:게|거|것)?\s*(?:아니어도|아니라도|안\s*떠도)\s*(?:괜찮|돼|상관)"
)


def follow(text: str) -> dict:
    """조건을 바꾸는 말 — 못 읽으면 빈 dict (trend_snack.follow 결과에 더한다)."""
    t = " ".join((text or "").split())
    out: dict = {}
    if m := _NO_FIX.search(t):
        out["no_off"] = [kind_of(m[1])]
        t = " ".join(_NO_FIX.sub(" ", t).split())
    if m := _NO.search(t):
        out["no"] = [kind_of(m[1])]
        if out["no"] == ["과자"] and "약과" not in t:  # 2026-12-25: '과자는 빼줘'는 약과도 뺀다. '약과는 괜찮아'로 다시 넣을 수 있다
            out["no"].append("약과")
    if m := _NO_OFF.search(t):
        out["no_off"] = [*(out.get("no_off") or []), kind_of(m[1])]
    if "과자" in (out.get("no_off") or []) and "약과" not in t:
        out["no_off"].append("약과")
    if (m := _LIMIT.search(t)) and re.search(r"완제품|상품|후보|제품|추천|보여|골라", t):
        out["limit"] = int(_LIMIT_N.get(m[1]) or m[1])
    off, also = _loose(t)
    if off:
        out["loose"] = list(dict.fromkeys(off + also))
    if m := _ALLOW.search(t):
        out["allow"] = [m[1]]
    if _READY_MORE.search(t):
        out["ready"] = True
    if _TREND_OFF.search(t):
        out["trend_off"] = True
    return out


def apply(conds: dict, got: dict) -> dict:
    """follow 결과를 조건에 더한다 (taste_pref.merge 다음에)."""
    c = dict(conds)
    if got.get("no"):
        c["no"] = list(dict.fromkeys([*(c.get("no") or []), *got["no"]]))
    if got.get("no_off"):
        c["no"] = [k for k in c.get("no") or [] if k not in got["no_off"]]
        if not c["no"]:
            c.pop("no")
    if got.get("loose"):
        c["want"] = [w for w in c.get("want") or [] if w not in got["loose"]]
        c["loose"] = list(dict.fromkeys([*(c.get("loose") or []), *got["loose"]]))
        if not c["want"]:
            c.pop("want")
    if got.get("allow"):
        c["allow"] = list(dict.fromkeys([*(c.get("allow") or []), *got["allow"]]))
    for k in ("trend_off", "limit"):
        if got.get(k):
            c[k] = got[k]
    return c


# ── 바뀐 것 ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _won(cap: int) -> str:
    from app.services.chat import trend_snack

    return trend_snack.cap_label(cap)


def _labels(keys) -> str:
    from app.services.chat import taste_pref

    return "·".join(taste_pref.ATTRS[k]["label"] for k in keys or [] if k in taste_pref.ATTRS)


def _avoids(keys) -> str:
    from app.services.chat import taste_pref

    return "·".join(taste_pref.AVOIDS[k]["label"] for k in keys or [] if k in taste_pref.AVOIDS)


def changes(old: dict, new: dict) -> list[str]:
    """두 조건 사이에 바뀐 것 — 사람이 읽는 짧은 줄."""
    o, n = old or {}, new or {}
    out = []
    if o.get("cap") != n.get("cap") and n.get("cap"):
        out.append(
            f"예산: 배송비 포함 {_won(o['cap'])} 이하 → **{_won(n['cap'])} 이하**"
            if o.get("cap")
            else f"예산: 배송비 포함 **{_won(n['cap'])} 이하** 추가"
        )
    for k in [x for x in n.get("no") or [] if x not in (o.get("no") or [])]:
        out.append(f"**{k}** 제외")
    for k in [x for x in o.get("no") or [] if x not in (n.get("no") or [])]:
        out.append(f"**{k}** 제외 해제 ({k}도 괜찮음 — 꼭 고르지는 않음)")
    if add := [k for k in n.get("loose") or [] if k not in (o.get("loose") or [])]:
        out.append(f"식감 범위 넓힘: **{_labels(n['loose']).replace('·', ' 또는 ')}** 모두 괜찮음")
    if add := [k for k in n.get("want") or [] if k not in (o.get("want") or [])]:
        out.append(f"좋아하는 맛·식감에 **{_labels(add)}** 추가")
    if gone := [k for k in o.get("want") or [] if k not in (n.get("want") or []) and k not in (n.get("loose") or [])]:
        out.append(f"**{_labels(gone)}** 선호 뺌")
    if add := [k for k in n.get("avoid") or [] if k not in (o.get("avoid") or [])]:
        out.append(f"**{_avoids(add)}** 피하기 추가")
    if gone := [k for k in o.get("avoid") or [] if k not in (n.get("avoid") or [])]:
        out.append(f"**{_avoids(gone)}** 피하기 해제")
    if add := [k for k in n.get("allow") or [] if k not in (o.get("allow") or [])]:
        keep = " (너무 느끼한 것은 계속 피함)" if "greasy" in (n.get("avoid") or []) else ""
        out.append(f"**{'·'.join(add)}**은 조금 들어가도 괜찮음{keep}")
    if n.get("ready") and not o.get("ready"):
        out.append("**바로 먹는 완제품**만 (만들기 재료·스프레드 제외)")
    if n.get("limit") and n.get("limit") != o.get("limit"):
        out.append(f"후보는 **{n['limit']}개까지만**")
    if n.get("strict") and not o.get("strict"):
        out.append("조건이 다 확인되지 않으면 **억지로 채우지 않기**")
    if n.get("trend_off") and not o.get("trend_off"):
        out.append("**요즘 뜨는 것**이 아니어도 괜찮음")
    if n.get("taste_first") and not o.get("taste_first"):
        out.append("인기보다 **입맛 우선**")
    return out


def same(old: dict, new: dict) -> list[str]:
    """바뀌지 않은 것 — '단맛·예산은 그대로' 확인용."""
    o, n = old or {}, new or {}
    out = []
    if keep := [k for k in n.get("want") or [] if k in (o.get("want") or [])]:
        out.append(f"{_labels(keep)} 선호")
    if keep := [k for k in n.get("avoid") or [] if k in (o.get("avoid") or [])]:
        out.append(f"{_avoids(keep)} 피하기")
    if n.get("cap") and n.get("cap") == o.get("cap"):
        out.append(f"배송비 포함 {_won(n['cap'])} 이하")
    if n.get("ready") and o.get("ready"):
        out.append("바로 먹는 완제품")
    return out


# ── 검색 없이 답하는 말 ────────────────────────────────────────────────────────────────────────────────────────────
_LIST_WORD = re.compile(r"추천|목록|후보|상품")
_CHANGED = re.compile(
    r"(?:조건|뭐가|무엇이|뭐|어떤\s*게)\S{0,3}\s*(?:바뀌|변했|달라졌|바꼈)|바뀐\s*(?:조건|거|것|부분|점|내용)|달라진\s*(?:조건|점|부분)|변경된"
)
_KEEP = re.compile(
    r"^(?:(?:단맛|맛|식감|예산|가격|금액|조건|나머지|배송비|취향)\S{0,3}\s*(?:이랑|하고|랑|과|와|,|·)?\s*){1,4}"
    r"(?:은|는|도)?\s*(?:다\s*)?(?:그대로|유지)(?:야|예요|에요|이야|요|해|해\s*줘|할게|둬|둘게)?[\s.!~]*$"
)
_EVIDENCE = re.compile(
    r"(?:어디서|어디에서|어떻게|뭘\s*보고|무엇을\s*보고|무엇으로|뭐로)\s*(?:확인|알았|알아|판단|본)|근거(?:가|는|를)?\s*(?:뭐|있|알려|보여)"
)
_FORM = re.compile(r"완제품|재료가\s*아닌|만들기\s*재료가\s*아니")
_SORT = re.compile(
    r"(?:가격|값|금액)\S{0,3}\s*(?:이\s*)?(?:낮은|싼|저렴한)\s*(?:순|순서)|싼\s*순|저렴한\s*순|가격\s*순"
)
_BACK = re.compile(
    r"(?:아까|이전|전|처음)\s*(?:의\s*)?(?:목록|후보|거|것|추천|골랐던\s*후보)\S{0,3}\s*(?:으로|로|부터)?\s*(?:다시\s*)?(?:돌아|보여|복원)"
    r"|고르던\s*(?:데|곳)\S{0,2}\s*(?:로|으로)?\s*돌아|아까\s*골랐던\s*후보"
)
_HOLD = re.compile(r"(?:오늘은|지금은|당장은)\s*(?:쇼핑(?:은|을)?\s*)?안\s*(?:살|사|할래|할게)|구매\s*(?:는\s*)?보류|나중에\s*(?:살|사)")
_STOP = re.compile(r"(?:추가로|더\s*이상|더는|새로)\s*(?:찾지|검색하지)\s*(?:마|말아|않아도)")
_RECHECK = re.compile(r"(?:지금|바뀐)\s*조건\S{0,3}\s*(?:으로도|에도|에)?\s*(?:맞는지|맞나)\s*.{0,8}(?:점검|확인|봐)")
_OVER = re.compile(r"(?:예산|금액|가격)\S{0,2}\s*(?:을|를)?\s*넘는\s*(?:건|거|것|상품)\S{0,2}\s*(?:빼|제외)")
_END = re.compile(r"(?:여기까지|그만\s*할게|이만\s*할게|오늘은\s*끝)")
_PICK_N = re.compile(r"(두|세|2|3)\s*(?:개|가지)\s*(?:만)?\s*(?:골라|추천|뽑아|정해)")
_WHY = re.compile(
    r"왜\s*(?:이|그|저|이런)?\s*(?:후보|상품|것|거)\S{0,2}\s*(?:을|를)?\s*(?:골랐|추천)|왜\s*(?:추천했|골랐)"
)
# 2026-12-21 기본 연속 대화 13·14: '이건 좀 센데?' — 가격인지 맛인지 모르면 짧게 묻고, '가격 말한 거야'면 맛 조건은 그대로
_STRONG = re.compile(
    r"^(?:이건|이거|그건|그거|좀|너무|꽤|\s)*(?:(?:세|쎄)(?:네|다|요|지)|(?:센|쎈)(?:데|걸|편))\S{0,2}[?？.!~\s]*$"
)
_PRICE_MEANT = re.compile(r"(?:가격|값|돈|금액)\S{0,2}\s*(?:말한|얘기한|이야기한|얘기|말이)")
_SAME_PACK = re.compile(r"(?:포장|개수|갯수|수량|용량|구성)\S{0,2}\s*만\s*(?:다른|바꾸|바뀐|달라)")
_FRESH = re.compile(
    r"(?:가격|배송비)\S{0,4}\s*(?:다시|새로|최신)\s*(?:확인|찾아|봐)|(?:다시|새로)\s*(?:확인|검색)해\s*(?:줘|봐)"
)
# 2026-12-21 사용자 PDF '간식': '총액'·'지금까지'를 식품 이름으로 되물었다
_SPLIT = re.compile(
    r"(?:내|제)\s*(?:가\s*)?(?:말|얘기|이야기|조건)\S{0,3}\s*.{0,12}(?:추정|짐작|추측|해석|넘겨짚).{0,10}(?:나눠|나누|구분|따로|갈라)"
)
_TOTAL = re.compile(
    r"(?:총액|결제\s*(?:할\s*)?(?:총액|금액)|최종\s*(?:금액|가격)|배송비\s*(?:까지\s*)?(?:포함|더)\S{0,2}\s*(?:금액|총액|가격))\S{0,2}\s*"
    r"(?:기준|으로\s*(?:봐|비교|견|계산|따져)|로\s*(?:봐|비교|견|계산|따져))"
)


def talk(text: str) -> str | None:
    """간식 찾기 흐름에서 검색 없이 답할 말의 종류. 아니면 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 60:
        return None
    if _FRESH.search(t):
        return "fresh"  # '이제 가격이랑 배송비는 다시 확인해 줘' — 같은 조건으로 다시 찾는다 ('추가로 찾지 마'는 이번에 한해 푼다)
    if _SPLIT.search(t):
        return "split"
    if _TOTAL.search(t) and not re.search(r"\d|만\s*원|천\s*원", t):
        return "total"
    if _HOLD.search(t):
        return "hold"
    if _STOP.search(t):
        return "stop"
    if _OVER.search(t):
        return "over"
    if _RECHECK.search(t):
        return "recheck"
    if _SORT.search(t):
        return "sort"
    if _BACK.search(t):
        return "back"
    if _WHY.search(t) and not re.search(r"번\s*째|첫째|\d\s*번|[①-⑩]", t):
        return "why"  # '첫 번째 상품은 왜 골랐어?'는 카드 질문이 받는다
    if _PRICE_MEANT.search(t):
        return "price_meant"
    if _STRONG.search(t):
        return "strong"
    if _SAME_PACK.search(t) and not re.search(r"다른\s*(?:종류|거|것|걸)", t):
        return "same_pack"
    if _FORM.search(t) and re.search(r"근거|어떻게|확인|맞아|맞는지|왜", t):
        return "form"
    if _EVIDENCE.search(t):
        return "evidence"
    if _CHANGED.search(t) and not _LIST_WORD.search(t):
        return "changed_last" if re.search(r"방금|이번에|마지막", t) else "changed"
    if _KEEP.search(t):
        return "keep"
    if (m := _PICK_N.search(t)) and not re.search(r"다른|새로", t):
        return "pick2" if m[1] in ("두", "2") else "pick3"
    if _END.search(t) and len(t) <= 30:
        return "end"
    return None


# ── 답 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def changed_md(ts: dict, last_only: bool) -> str:
    conds = ts.get("conds") or {}
    if last_only:
        rows = ts.get("last_change") or []
        if not rows:
            return "방금 차례에는 바뀐 조건이 없어요."
        return "방금 바뀐 조건은 이거예요.\n" + "\n".join(f"- {r}" for r in rows)
    base = ts.get("base") or {}
    rows = changes(base, conds)
    if not rows:
        return "처음 말씀하신 뒤로 바뀐 조건은 없어요."
    keep = same(base, conds)
    return (
        "처음 조건에서 바뀐 것은 이거예요.\n"
        + "\n".join(f"- {r}" for r in rows)
        + (f"\n\n그대로인 것: {' · '.join(keep)}." if keep else "")
    )


def split_md(ts: dict) -> str:
    """'내 말이랑 네가 추정한 걸 나눠봐' — 말씀하신 조건과, 우리가 상품명으로 짐작하거나 AI 가 풀이한 것을 따로 적는다."""
    from app.services.chat import taste_pref, trend_snack

    conds = ts.get("conds") or {}
    guess = [k for k in ts.get("guess") or [] if k in [*(conds.get("want") or []), *(conds.get("avoid") or [])]]
    said = dict(conds, **{f: [k for k in conds.get(f) or [] if k not in guess] for f in ("want", "avoid")})
    rest = trend_snack.cond_line({k: v for k, v in said.items() if k not in ("want", "avoid", "loose")})
    mine = [f"- 좋아하는 쪽: {_labels(said['want'])}"] if said["want"] else []
    if conds.get("loose"):
        mine.append(f"- 식감: {_labels(conds['loose'])} 다 괜찮음")
    if said["avoid"]:
        mine.append(f"- 피하고 싶은 것: {_avoids(said['avoid'])}")
    mine += [f"- {x}" for x in rest.split(" · ") if x and x != "간식"]
    ours = ["- 맛·식감: 상품명에 적힌 말로만 봤어요. 실제 맛은 확인하지 못했어요."]
    for k in said["avoid"]:
        if k in taste_pref.AVOIDS:
            words = {"greasy": "버터·크림·치즈", "too_sweet": "꿀·시럽·연유", "powder": "콩고물·콩가루"}.get(k)
            if words:
                ours.append(f"- {taste_pref.AVOIDS[k]['label']}: 이름에 {words}가 있으면 그럴 수 있다고 짐작했어요.")
    for k in guess:
        lab = (taste_pref.AVOIDS.get(k) or taste_pref.ATTRS.get(k) or {}).get("label")
        if lab:
            ours.append(f"- **{lab}**: 하신 말씀을 이렇게 풀이했어요. 아니면 말씀해 주세요.")
    return "**직접 말씀하신 것**\n" + "\n".join(mine) + "\n\n**제가 짐작한 것**\n" + "\n".join(ours)


def total_md(shown: list[dict], conds: dict) -> str:
    """'상품가 말고 총액 기준이야' — 후보마다 배송비까지 더한 금액. 모르면 모른다고."""
    from app.services.chat import ref_intent, trend_snack

    head = "네, 상품가가 아니라 **배송비까지 더한 결제 금액**으로 볼게요."
    if conds.get("cap"):
        head += f" 기준은 {trend_snack.cap_label(conds['cap'])} 이하예요."
    if not shown:
        return head + " 지금 보여 드린 후보는 없어요."
    rows = []
    for i, c in enumerate(shown, 1):
        p = trend_snack.pay(c)
        money = (
            f"배송비 포함 **{trend_snack.won(p)}**"
            + ("" if c.get("shipping_status") == "confirmed" else " (판매처 표시 기준)")
            if p
            else f"상품가 {trend_snack.won(c.get('price') or 0)}, 배송비를 몰라 총액은 확인 못 했어요"
        )
        rows.append(f"- {ref_intent.circled(i)} {trend_snack._short(c.get('title') or '')}: {money}")
    return head + "\n" + "\n".join(rows)


def keep_md(text: str, conds: dict) -> str:
    from app.services.chat import trend_snack

    t = text or ""
    bits = []
    if re.search(r"단맛|맛|취향", t) and "sweet" in (conds.get("want") or []):
        bits.append("**달콤한 맛** 선호")
    if re.search(r"식감|취향", t) and (conds.get("want") or conds.get("loose")):
        tex = [k for k in conds.get("want") or [] if k != "sweet"]
        if tex:
            bits.append(f"**{_labels(tex)}** 식감")
        if conds.get("loose"):
            bits.append(f"식감은 **{_labels(conds['loose']).replace('·', ' 또는 ')}** 다 괜찮음")
    if re.search(r"예산|가격|금액|배송비", t) and conds.get("cap"):
        bits.append(f"**배송비 포함 {trend_snack.cap_label(conds['cap'])} 이하**")
    if not bits or re.search(r"조건|나머지", t):
        return "네, 다른 조건은 그대로예요. " + trend_snack.summary_md(conds)
    return f"네, {' · '.join(bits)} 모두 그대로예요. 상품은 새로 찾지 않았어요."


def evidence_md(text: str, ts: dict) -> str:
    """'쫀득하다는 건 어디서 확인했어?' — 화면 번호대로 상품명에서 그 맛의 표기를 찾아 보인다. 없으면 확인 못 했다고."""
    from app.services.chat import ref_intent, taste_pref

    conds = ts.get("conds") or {}
    shown = ts.get("shown") or []
    if not shown:
        return "지금 보여 드린 후보가 없어서 확인한 근거도 없어요."
    keys = [k for k, a in taste_pref.ATTRS.items() if re.search(a["say"], text or "")] or list(
        conds.get("want") or []
    ) + list(conds.get("loose") or [])
    if not keys:
        return "맛·식감은 상품명에 적힌 표기로만 봐요. 지금 조건에는 맛·식감이 없어서 따로 확인한 것은 없어요."
    lab = _labels(keys)
    rows = []
    for i, c in enumerate(shown, 1):
        title = c.get("title") or ""
        marks = [m[0] for k in keys if (m := re.search(taste_pref.ATTRS[k]["mark"], title))]
        if marks:
            rows.append(
                f"- {ref_intent.circled(i)} {title} — 상품명의 **'{'·'.join(dict.fromkeys(marks))}'** 표기로 봤어요"
            )
        else:
            rows.append(f"- {ref_intent.circled(i)} {title} — 상품명에 {lab} 표기가 없어 **확인하지 못했어요**")
    return (
        f"**{lab}**은 상품 상세나 후기가 아니라 **상품명 표기**로만 확인했어요.\n"
        + "\n".join(rows)
        + "\n\n'찹쌀'·'떡'처럼 그 식감과 흔히 이어지는 이름도 표기로 쳤어요. 실제 식감은 판매처 상세에서 확인해 주세요."
    )


def form_md(ts: dict) -> str:
    """'지금 후보가 완제품인 근거' — 상품명에 만들기 재료·스프레드 표기가 없는지로만 봤다고 말한다."""
    from app.services.chat import ref_intent, trend_snack

    shown = ts.get("shown") or []
    if not shown:
        return "지금 후보가 없어요. 조건에 맞는 완제품을 확인한 범위에서는 찾지 못했어요."
    rows = []
    for i, c in enumerate(shown, 1):
        title = c.get("title") or ""
        if trend_snack.ready_title(title, c.get("food") or ""):
            rows.append(
                f"- {ref_intent.circled(i)} {title} — 상품명에 만들기 재료·믹스·반죽·스프레드 표기가 없어 완제품으로 봤어요 (미확인: 판매처 상세)"
            )
        else:
            rows.append(f"- {ref_intent.circled(i)} {title} — 상품명에 재료 표기가 있어 완제품으로 확인되지 않아요")
    return (
        "완제품인지는 **상품명 표기**로 판정했어요.\n"
        + "\n".join(rows)
        + "\n\n구성·상태는 판매처 상세에서 최종 확인해 주세요."
    )


def hold_md(ts: dict) -> str:
    n = len(ts.get("shown") or [])
    prev = len(((ts.get("prev") or {}).get("shown")) or [])
    keep = f"지금 후보 {n}개" + (f"와 아까 후보 {prev}개" if prev else "") if n else "지금 조건"
    return (
        f"알겠어요. **오늘은 사지 않는 걸로** 둘게요. {keep}는 조건과 함께 이 대화에 그대로 남겨 둘게요. "
        "더 찾거나 권하지 않을게요. 다시 보실 때 '아까 후보 보여줘'라고 하시면 돼요."
    )


STRONG_MD = "**가격**이 부담된다는 말씀인가요, **맛**이 세다는 말씀인가요? 하나만 알려 주시면 그쪽만 바꿀게요."
SAME_PACK_MD = (
    "네, 같은 상품을 **포장 개수·용량만 바꾼 것**은 다른 대안으로 치지 않을게요. 종류마다 한 상품만 남겼어요."
)


def price_meant_md(conds: dict) -> str:
    from app.services.chat import trend_snack

    cap = f"지금 예산은 배송비 포함 **{trend_snack.cap_label(conds['cap'])} 이하**예요. " if conds.get("cap") else ""
    return (
        "**가격**이 부담된다는 뜻으로 볼게요. 맛·식감 조건은 바꾸지 않았어요. "
        + cap
        + "예산을 낮추시려면 금액을 말씀해 주세요."
    )


def why_md(ts: dict) -> str:
    """'왜 이 후보들을 골랐어?' — 화면 번호대로 고른 근거(트렌드·맛 표기)와 조건 판정."""
    from app.services.chat import ref_intent, taste_pref, trend_snack

    conds = ts.get("conds") or {}
    shown = ts.get("shown") or []
    if not shown:
        return "지금 확정해 보여 드린 후보가 없어요. 조건에 맞는 상품을 찾지 못했어요."
    rows = []
    for i, c in enumerate(shown, 1):
        bits = [c["reason"]] if c.get("reason") else []
        if conds.get("want") or conds.get("loose"):
            _v, hits, _b = taste_pref.verdict(c.get("title") or "", conds)
            bits.append(f"상품명에 {'·'.join(hits)} 표기" if hits else "맛·식감은 상품명으로 확인 못 함")
        if conds.get("cap"):
            bits.append(
                {
                    "ok": "총액 확인됨",
                    "label": "판매처 배송비 표시 기준으로 예산 안",
                    "ship": "배송비 미확인",
                    "over": "예산 넘음",
                }[trend_snack.judge(c, conds["cap"])]
            )
        rows.append(f"- {ref_intent.circled(i)} {c.get('title') or ''} — " + " · ".join(bits))
    return "지금 후보를 고른 근거예요 (상품명·판매처 표시와 트렌드 자료만 썼어요).\n" + "\n".join(rows)


STOP_MD = "네, **추가로 찾지 않을게요.** 조건과 지금까지 본 후보는 그대로 둘게요. 다시 찾을 때 말씀해 주세요."
END_MD = "네, 오늘은 여기까지 할게요. 조건과 후보는 이 대화에 남겨 둘게요. 더 권하지 않을게요."
