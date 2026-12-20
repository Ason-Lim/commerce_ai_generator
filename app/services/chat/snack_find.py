"""새 대화에서 맛·식감만으로 간식 찾기 — '달달하고 쫀득한 간식 찾아줘. 너무 느끼한 건 싫어.' (2026-12-20 사용자 시험 1-1).

무엇이 잘못됐나: '달달하고 쫀득한 간식 찾아줘'까지는 요청서(brief)가 받았다. 그런데 '너무 느끼한 건 싫어'가 붙으면
guess.only_taste_and_conds 의 허용 낱말 목록에 '느끼한'·'싫어'가 없어 요청서가 문장 전체를 포기했고, 예전 검색 길이
'간식'을 일반어로 버린 뒤 남은 '느끼한'을 식품 이름으로 되물었다. 취향을 읽는 규칙(taste_pref)과 AI 해석(meaning)은
트렌드 간식 목록을 본 뒤에만 켜져서 아예 불리지 않았다 — AI 를 켜도 결과가 같았다.

그래서
- 대상(간식)·좋아하는 맛·피하고 싶은 맛·예산을 **모두 읽은 뒤** 할 일을 정한다. 읽은 것은 트렌드 간식과 같은 곳(tsnack.conds)에
  두어 예산 추가·조건 정리·'그 조건으로 찾아줘'가 같은 처리기로 이어진다 (conds['open'] = 맛으로 찾는 중).
- 예산을 모르면 그것 하나만 묻는다. 상품명·가격·중량을 가져오라고 하지 않는다.
- 식품 이름이 있는 말('달콤한 고구마 간식')과 다른 목적(선물·아이·레시피 …)은 받지 않는다. 요청서가 읽는 말도 그대로 요청서가 받는다.
- 후보 종류는 맛·식감 표(data/guess_foods.csv)와 트렌드 자료에서 — 종류의 일반적인 특성일 뿐, 상품의 맛은 상품명 표기로만 확인한다.
- '너무 느끼한 건 싫어'는 크림·버터·유제품 전체 제외가 아니다 — 그 표기가 있는 상품은 빼지 않고 뒤에 두고 알린다.
"""

from __future__ import annotations

import re

from app.services.chat import taste_pref

_SNACK = re.compile(r"간식|디저트|후식|군것질|주전부리")
_OTHER_AIM = re.compile(
    r"레시피|만드는|만들|어디서|매장|가게|후기|지났|선물|집들이|가져갈|손님|알레르기|당뇨|저당|당\s*적|다이어트"
    r"|에어프라이어|전자레인지|편의점|카페|빵집|애들|아이(?!스)|아기|학생|비건|무설탕|단백질|칼로리|강아지|고양이|반려|보관"
)
_TASTE = re.compile(
    r"(?:달달|달콤|쫀득|쫄깃|찰진|말랑|바삭|파삭|아삭|고소|매콤|매운|얼큰|칼칼|느끼|짭짤|담백|촉촉|부드러|새콤|상큼|폭신)"
    r"(?:하|한|해|운|쫀득)?[가-힣]{0,3}|단(?:맛|거|것|건|걸)?[은는이가을를도]?|달지|식감\S?|맛\S{0,2}"
)
_PLACE = {"회사", "사무실", "학교", "집", "기분", "스타일", "종류", "취향", "느낌", "입맛", "쪽", "편", "커피"}
# 말끝으로 볼 꼴 — '오란다'·'망고'·'쫄면'·'누룽지'처럼 식품 이름일 수 있는 한 글자 끝은 넣지 않는다
_TALK_END = re.compile(
    r"(?:는데|은데|한데|인데|요|까|네|줘|줄래|워|겨|려|야|해|돼|노노|는|은|던|진|워서|해서|라서|아서|어서|여서"
    r"|(?:싶|싫|좋|하|한|된|없|있|는|별로)(?:다|고|지|나|니|면|게|어|아|음|던|을|는|은)\S?)$"
)
_NO_CAP = re.compile(
    r"(?:예산|가격|금액|돈)\S{0,3}\s*(?:은|는|이|도)?\s*(?:딱히\s*|아직\s*)?(?:없|상관|안\s*정|괜찮|무관|자유|몰라|모르)"
    r"|^(?:아니\S{0,2}|없어\S?|없음|딱히\S*|상관\s*없\S*|아직\S*|몰라\S?|모르겠\S*)[\s.!~]*$"
)
_GO = re.compile(
    r"(?:그|이|내|지금|말한|위)\s*조건\S{0,3}\s*.{0,8}(?:찾|보여|골라|추천|검색)|조건(?:대로|에\s*맞)\S*\s*.{0,8}(?:찾|보여|골라|추천)"
    r"|^(?:응|네|그래|좋아|그럼|이제|그냥|일단|바로|그대로|그렇게|그걸로)?[\s,.]*(?:상품\s*)?(?:찾아|검색해|추천해|보여)\s*(?:줘|주세요|봐|줄래)\S?[\s.!~]*$"
)


def named(text: str) -> bool:
    """맛·간식·대화 말을 빼고 식품 이름일 수 있는 말이 남는가 ('달콤한 고구마 간식' → True)."""
    from app.services.chat import search_gate, snack_open

    from app.services.chat.budget import strip_budget

    for w in re.findall(r"[가-힣A-Za-z]+", strip_budget(text) or text or ""):
        base = search_gate._JOSA.sub("", w) or w
        if w in search_gate._known_words():
            return True  # '약과' — 끝의 '과'는 조사가 아니다
        if len(base) < 2 or base in _PLACE or _SNACK.match(w) or _TASTE.fullmatch(w):
            continue
        if base in search_gate._known_words():
            return True
        if w in snack_open._GENERIC or base in snack_open._GENERIC or search_gate._meta_word(w):
            continue
        if not _TALK_END.search(w):
            return True
    return False


def target(text: str, any_thing: bool = False) -> bool:
    """간식을 찾는(또는 좋아한다고 말하는) 문장이고 식품 이름·다른 목적이 없는가 — 맛은 아직 보지 않는다."""
    t = " ".join((text or "").split())
    about = _SNACK.search(t) or (any_thing and re.search(r"(?:한|는)\s*(?:거|것|걸)(?![가-힣])", t))
    return bool(5 <= len(t) <= 80 and about and not _OTHER_AIM.search(t) and not named(t))


def plain(text: str) -> bool:
    """'간식 추천해 줘'처럼 맛 이야기가 아예 없는 말 — AI 에게 물을 것도 없다."""
    from app.services.chat import search_gate

    words = re.findall(r"[가-힣A-Za-z]+", text or "")
    return all(_SNACK.match(w) or search_gate._meta_word(w) for w in words)


def read(text: str) -> dict | None:
    """맛·예산을 읽은 요청 (trend_snack.follow 와 같은 꼴). 맛을 못 읽으면 None."""
    from app.services.chat import trend_snack

    if not target(text, any_thing=True):
        return None
    got = trend_snack.follow(text) or {}
    tp = got.get("taste") or {}
    if not _SNACK.search(text) and not ("sweet" in (tp.get("want") or []) and tp.get("avoid")):
        return None  # '달달하고 쫀득한 거. 느끼한 건 싫어' — 간식이라는 말이 없으면 단맛과 피할 것을 함께 말했을 때만
    return got if tp.get("want") or tp.get("avoid") else None


def go(text: str, conds: dict) -> bool:
    """'그 조건으로 찾아줘' · 예산을 물은 뒤의 '예산은 상관없어'."""
    t = " ".join((text or "").split())
    return bool(t and len(t) <= 40 and (_GO.search(t) or (not conds.get("cap") and _NO_CAP.search(t))))


# ---- 후보 종류 ----------------------------------------------------------------------------------------------------

_TAGS = {"sweet": "sweet", "chewy": "chewy", "crispy": "crisp", "spicy": "spicy"}  # taste_pref → guess_foods.csv
TRIES = 5  # 종류별 상품 검색은 이만큼까지


def foods(conds: dict, trend: list[dict]) -> list[dict]:
    """원하는 맛에 맞는 간식 종류 — 맛·식감 표에서 모두 맞는 것과 이름에 그 맛이 닿는 트렌드 식품 (겹치면 트렌드 근거를 쓴다)."""
    from app.services.chat import guess

    want = conds.get("want") or []
    by_name = {f["name"]: f for f in trend}
    if not want:
        return list(trend)
    hot = [f for f in trend if taste_pref.verdict(f["name"], {"want": want})[0] == "ok"]
    table = []
    for f in guess.foods():
        if "snack" not in f["tags"] or "drink" in f["tags"]:
            continue
        ok = all(
            (_TAGS[k] in f["tags"]) if k in _TAGS else bool(re.search(taste_pref.ATTRS[k]["mark"], f["name"]))
            for k in want
        )
        if ok and f["name"] not in by_name:
            table.append(
                {
                    "name": f["name"],
                    "search": f["query"],
                    "reason": f"{taste_pref.label({'want': want})} 쪽으로 떠올린 종류예요 (종류의 일반적인 특성)",
                    "kind": "taste",
                    "what": None,
                }
            )
    out: list[dict] = []
    for i in range(max(len(hot), len(table))):
        out += [x[i] for x in (hot, table) if i < len(x)]
    return out


# ---- 답 -----------------------------------------------------------------------------------------------------------

_AVOID = {"greasy": "너무 느끼한 쪽", "too_sweet": "너무 단 쪽", "spicy": "매운 쪽"}
SOFT = {"greasy", "too_sweet"}  # 정도를 말한 기피 — 표기가 있어도 빼지 않고 뒤에 둔다


def what(conds: dict) -> str:
    from app.services.chat import trend_snack

    want = [trend_snack._ADJ[k] for k in conds.get("want") or [] if k in trend_snack._ADJ]
    return "하고 ".join(want) + "한 간식" if want else "간식"


def avoid_say(conds: dict) -> str:
    return "·".join(_AVOID[k] for k in conds.get("avoid") or [] if k in _AVOID)


def open_md(conds: dict) -> tuple[str, list[str]]:
    """읽은 조건을 되말하고 모르는 것 하나만 묻는다 (맛을 모르면 맛, 알면 예산)."""
    md = f"**{what(conds)}**으로 찾아볼게요."
    if av := avoid_say(conds):
        md += f" {av}은 피해서 볼게요."
    if not conds.get("want"):
        return md + " 어떤 맛이나 식감이 좋으세요?", list(taste_pref.TASTE_CHIPS)
    return md + " 예산도 정해 두셨나요?", ["배송비까지 1만 원 안으로", "예산은 상관없어"]


def lead_md(conds: dict, ask: dict) -> str:
    from app.services.chat import trend_snack

    av = avoid_say(conds)
    if ask.get("cap") and not ask.get("new"):
        md = f"**배송비까지 {trend_snack.cap_label(conds['cap'])} 이하**로 볼게요."
        if conds.get("want") or av:
            md += f" {what(conds)}이라는 조건은 그대로 유지할게요." if conds.get("want") else ""
            md += f" {av}을 피하는 것도 그대로예요." if av else ""
        return md
    cap = f" 배송비까지 {trend_snack.cap_label(conds['cap'])} 이하로" if conds.get("cap") else ""
    return f"**{what(conds)}**을{cap} 찾아봤어요." + (f" {av}은 피해서 봤어요." if av else "")


def none_md(conds: dict, kinds: int) -> tuple[str, list[str]]:
    """맞는 상품이 없을 때 — 없다고 말하고, 풀 수 있는 조건 하나만 묻는다."""
    if conds.get("cap") and kinds:
        ask, chips = "예산을 조금 올려 볼까요?", [f"{conds['cap'] * 3 // 2:,}원까지 괜찮아"]
    else:
        ask, chips = "맛이나 식감을 하나만 남겨서 다시 볼까요?", list(taste_pref.TASTE_CHIPS)
    return (
        f"**{what(conds)}** 조건에 맞는 상품을 이번에는 찾지 못했어요. 다른 상품으로 대신 채우지 않았어요. {ask}",
        chips,
    )


def avoid_note(shown: list[dict]) -> str | None:
    """피하고 싶은 쪽의 표기(크림·버터 …)가 있어 뒤에 둔 후보 — 맛을 단정하지 않는다."""
    from app.services.chat import ref_intent

    bad = [c for c in shown if (c.get("taste") or ("",))[0] == "avoid"]
    if not bad:
        return None
    marks = "·".join(dict.fromkeys(b for c in bad for b in c["taste"][2]))
    nums = " ".join(ref_intent.circled(int(c["rank"])) for c in bad)
    return f"{nums} — 상품명에 {marks} 표기가 있어 뒤에 뒀어요. 실제로 어느 정도인지는 이름만으로 알 수 없어요."
