"""밀키트를 찾는 첫 말의 조건 — 인분 · 조리 시간 · 설거지/손질 (2026-12-22, '둘이 먹을 밀키트, 설거지는 적었으면').

전에는 첫 목록이 가격으로만 정해져 '2인분'·'10분 안'·'설거지 적게'가 사라졌다.
원칙: 상품명에 적힌 것만 근거로 쓴다. 적혀 있지 않으면 맞다고도 틀리다고도 하지 않고 '확인 필요'로 둔다.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from app.services.chat import kit_compare

KIT = re.compile(r"밀\s*키트|키트")
_COOK = re.compile(
    r"(?<!\d)(\d{1,3})\s*분\s*(?:이면|만에|안에|이내|완성|조리|컷|요리|뚝딱|레시피)|(?:초간단|전자\s*레인지|조리(?:\s*시간)?)\s*(\d{1,3})\s*분(?!\s*의)"
)
_WANT_MIN = re.compile(r"(?<!\d)(\d{1,3}|이십|삼십|십오|십)\s*분\s*(?:안|이내|이하|만에|정도|쯤|이면|컷|내로)")
_KO_MIN = {"십": 10, "십오": 15, "이십": 20, "삼십": 30}
_KO = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "하나": 1, "둘": 2, "셋": 3, "넷": 4}
_PEOPLE = re.compile(
    r"(?<!\d)(\d)\s*(?:인분|인용|명|식구|인\s*(?:가족|가구))|(한|두|세|네|다섯|여섯)\s*(?:명|사람|식구|분이)|(?<![가-힣])(둘|셋|넷|다섯|여섯)(?:이|이서|\s|$)(?!\s*(?:다|중|모두)(?![가-힣]))"
)
_NUM = r"(\d|하나|한|둘|두|셋|세|넷|네)"
_ADULT = re.compile(rf"(?:어른|성인)\s*{_NUM}")
_KID = re.compile(rf"(?:아이|애|어린이|아기)(?:들)?\s*{_NUM}")
_DISHES = re.compile(
    r"설거지\S{0,2}\s*(?:거리\S{0,2}\s*)?(?:좀\s*|별로\s*|거의\s*|많이\s*)?(?:적|없|덜|안|싫|귀찮|줄|최소|간단|하기\s*싫)"
)
_EASY = re.compile(
    r"(?:간단|간편|손쉬운|쉬운|편한)\S*|(?:손|손질)\S{0,2}\s*(?:덜|안|적|없)|귀찮|칼질\S{0,2}\s*(?:없|안)"
)
_FEW_DISHES = re.compile(
    r"원\s*팬|원\s*팟|(?:용기|냄비|그릇|팬)\s*(?:째|포함)|일회용\s*(?:용기|냄비)|알루미늄\s*(?:용기|냄비)|전자\s*레인지"
)

# 2026-12-26 '온 가족이 먹을': 몇 명인지는 말하지 않았다 — 4명이라고 정하지 않고, 둘보다 많다고만 읽는다
_FAMILY = re.compile(
    r"(?:온|우리)\s*(?:가족|식구)|대가족|(?:가족|식구)(?:들)?(?:이|끼리|과|와|이랑|하고)?\s*(?:(?:다|모두|다\s*같이|함께|같이|둘러앉아)\s*)*(?:먹|드실|드시|나눠|즐길|식사|저녁|한\s*끼)|여럿이|여러\s*(?:명|사람)"
)
FAMILY_MIN = 3

LABEL = {"dishes": "설거지 적게", "easy": "손 덜 가게"}


def _n(w: str) -> int:
    return int(w) if w.isdigit() else _KO[w]


def read(text: str | None, query: str | None) -> dict:
    """{'people','minutes','dishes','easy'} 가운데 말한 것만. 밀키트를 찾는 말이 아니면 빈 dict."""
    t = " ".join((text or "").split())
    return _read(t) if _is_kit(t, query) else {}


def read_people(text: str | None, picked: dict | None) -> dict:
    """밀키트가 아닌 식품 — 인분이 적힌 상품이 둘 이상일 때만 인원('people'·'family')을 읽는다."""
    cards = [*picked["picks"], *picked["others"]] if picked else []
    if sum(bool(kit_compare.serving_range(c.get("title") or "")) for c in cards) < 2:
        return {}
    return {k: v for k, v in _read(" ".join((text or "").split())).items() if k in ("people", "family")}


def few_labels(text: str | None, picked: dict | None) -> str | None:
    """인원을 말했는데 인분이 적힌 상품이 하나뿐일 때 — 순서는 그대로 두고, 확인된 것과 못 한 것만 알린다."""
    from app.services.chat import list_talk

    need = _read(" ".join((text or "").split())).get("people")
    cards = [*picked["picks"], *picked["others"]] if picked else []
    known = [(i, c) for i, c in enumerate(cards) if kit_compare.serving_range(c.get("title") or "")]
    if not need or need < 2 or len(known) != 1 or len(cards) < 2 or not (cost := kit_compare.packs_cost(known[0][1], need)):
        return None
    i, c = known[0]
    return (f"상품명에 인분이 적힌 것은 {list_talk.mark(i)} 하나예요 ({kit_compare.serving_text(c['title'])} 표기, {need}명이면 {cost}). "
            f"다른 상품은 {need}명이 드시기에 충분한지 확인하지 못했으니 판매처에서 양을 확인해 주세요.")  # fmt: skip


def _is_kit(t: str, query: str | None) -> bool:
    return bool(KIT.search(f"{query or ''} {t}") and not re.search(r"\d?\s*(?:한|두|\d)\s*팩.{0,16}팩", t))


def _read(t: str) -> dict:
    out: dict = {}
    adult, kid = _ADULT.search(t), _KID.search(t)
    if adult:
        out["people"] = _n(adult[1]) + (_n(kid[1]) if kid else 0)
    elif not kid and (m := _PEOPLE.search(t)):  # '아이 둘'만 말하면 모두 몇 명인지 모른다
        out["people"] = _n(next(g for g in m.groups() if g))
    elif re.search(r"(?<![가-힣])혼자|1인\s*가구|혼밥", t):
        out["people"] = 1
    elif not kid and _FAMILY.search(t):
        out["family"] = True
    if m := _WANT_MIN.search(t):
        out["minutes"] = _KO_MIN.get(m[1]) or int(m[1])
    if _DISHES.search(t):
        out["dishes"] = True
    if _EASY.search(re.sub(r"설거지\S*\s*\S*" + (r"|귀찮\S*" if out.get("dishes") else ""), " ", t)):
        out["easy"] = True
    return out


def label(want: dict) -> str:
    bits = [f"{want['people']}인분"] if want.get("people") else ["가족이 드실 양"] if want.get("family") else []
    bits += [f"{want['minutes']}분 안"] if want.get("minutes") else []
    return " · ".join(bits + [LABEL[k] for k in ("dishes", "easy") if want.get(k)])


def phrase(want: dict) -> str:
    """다시 부를 때 문장에 붙일 말 — read 가 그대로 다시 읽는다."""
    bits = [f"{want['people']}인분"] if want.get("people") else ["가족이 먹을"] if want.get("family") else []
    bits += [f"{want['minutes']}분 안에"] if want.get("minutes") else []
    return " ".join(bits + [w for k, w in (("dishes", "설거지 적게"), ("easy", "간단한 걸로")) if want.get(k)])


def minutes(title: str) -> int | None:
    m = _COOK.search(title or "")
    return int(m[1] or m[2]) if m else None


def marks(card: dict, want: dict) -> dict[str, tuple[int, str]]:
    """조건마다 (0 표기로 맞음 · 1 확인 필요 · 2 맞지만 넉넉함 · 9 표기로 어긋남, 근거)."""
    title = card.get("title") or ""
    out: dict[str, tuple[int, str]] = {}
    if need := want.get("people"):
        lo, hi = kit_compare.serving_range(title) or (None, None)
        said = f"{lo}인분" if lo == hi else f"{lo}~{hi}인분"
        out["people"] = (
            (1, "상품명에 인분 표기가 없어 양은 판매처에서 확인이 필요해요")
            if lo is None
            else (0, f"상품명에 {said} 표기")
            if lo <= need <= hi
            else (2, f"{said} 표기라 말씀하신 {need}인분보다 많아요")
            if lo > need
            else (1, f"{said} 표기와 묶음 수가 함께 적혀 있어 전체가 몇 인분인지는 판매처에서 확인이 필요해요")
            if kit_compare.bundled(title)
            else (9, f"{said} 표기라 {need}인분에는 모자라요" + (f". {need}명이면 {cost}" if (cost := kit_compare.packs_cost(card, need)) else ""))
        )
    elif want.get("family"):
        lo, hi = kit_compare.serving_range(title) or (None, None)
        said = kit_compare.serving_text(title)
        out["family"] = (
            (1, "상품명에 인분 표기가 없어 양은 판매처에서 확인이 필요해요")
            if not hi
            else (0, f"상품명에 {said} 표기")
            if hi >= FAMILY_MIN
            else (9, f"{said} 표기예요. 예를 들어 세 분이면 {kit_compare.packs_cost(card, FAMILY_MIN)}")
        )
    if cap := want.get("minutes"):
        m = minutes(title)
        out["minutes"] = (
            (1, "상품명에 조리 시간 표기가 없어요")
            if m is None
            else (0, f"상품명에 조리 {m}분 표기")
            if m <= cap
            else (9, f"조리 {m}분 표기라 {cap}분을 넘어요")
        )
    if want.get("dishes"):
        d = _FEW_DISHES.search(title)
        out["dishes"] = (0, f"상품명에 '{d[0]}' 표기") if d else (1, "설거지가 적은지 알 수 있는 표기가 없어요")
    if want.get("easy"):
        rank, why = kit_compare.work(title)
        out["easy"] = (0, why) if rank < 2 else (1, "손질이 적은지 알 수 있는 표기가 없어요") if rank == 2 else (9, why)
    return out


def _key(card: dict, want: dict, in_budget: Callable[[dict], bool]) -> tuple[int, int]:
    got = [v for v, _why in marks(card, want).values()]
    off = sum(v == 9 for v in got) + (0 if in_budget(card) else 10) + (5 if card.get("bulk") or card.get("held") or card.get("off_ask") else 0)
    return off, sum(min(v, 1) for v in got if v != 9)  # 넉넉한 양과 표기 없음은 같은 줄 — 값으로 견준다


def apply(picked: dict, want: dict, *, choose: Callable, in_budget: Callable[[dict], bool]) -> dict:
    """표기가 가장 잘 맞는 상품끼리 먼저 견주고, 나머지는 까닭을 적어 뒤에 둔다. 상품을 없애지 않는다."""
    pool = list(picked["picks"]) + list(picked["others"])
    if not want or not pool or picked.get("grade_groups") or any(c.get("role") == "exact" for c in pool):
        return picked
    keys = {c["key"]: _key(c, want, in_budget) for c in pool}
    best = min(keys.values())
    top = [c for c in pool if keys[c["key"]] == best]
    if len(top) == len(pool):
        return dict(_serving_first(picked, want), by_serving=_by_serving(want))
    new = _serving_first(choose(top), want)
    rest = []
    for c in sorted((c for c in pool if keys[c["key"]] != best), key=lambda c: (not in_budget(c), bool(c.get("bulk")), keys[c["key"]])):
        why = [{"text": w, "basis": "mall"} for v, w in marks(c, want).values() if v]
        if c.get("twin"):                       # 거의 같은 상품이라 뒤에 둔 까닭은 남긴다
            why = [*(c.get("why") or [])[:1], *why]
        if not in_budget(c) or c.get("bulk") or c.get("held") or c.get("off_ask"):
            why = list(c.get("why") or []) + why
        rest.append(dict(c, role=None, role_label=None, why=why, reason=why[0]["text"] if why else "", evidence=[]))
    picks, rest, more = _with_packs(new["picks"], rest, want, in_budget)
    sure = any(v == 0 for c in top for v, _why in marks(c, want).values())       # 먼저 둔 것 가운데 표기로 맞는 것이 있나
    out = dict(picked, picks=picks, others=list(new["others"]) + rest, kit_top=len(top), kit_packs=more, kit_sure=sure, by_serving=_by_serving(want))
    for rank, c in enumerate(out["picks"] + out["others"], 1):
        c["rank"] = rank
    used = [n for k, n in (("people", "인분"), ("family", "인분"), ("minutes", "조리 시간"), ("dishes", "설거지"), ("easy", "손질"))
            if any(marks(c, want).get(k, (1,))[0] != 1 for c in pool)]  # fmt: skip
    out["attr"] = "·".join([*([picked["attr"]] if picked.get("attr") else []), *used]) or None
    return out


def _by_serving(want: dict) -> bool:
    """여럿이 먹을 인분을 먼저 본 순서인가 — 그러면 '100g당 가격으로 견줘 골랐다'고 말하지 않는다 (2026-12-28 맥 확인)."""
    return bool(want.get("people") or want.get("family"))


PACK_PICKS = 3


def _with_packs(picks: list[dict], rest: list[dict], want: dict, in_budget: Callable[[dict], bool]) -> tuple[list[dict], list[dict], int]:
    """맞는 상품이 한둘뿐이면 여러 팩으로 인원을 채우는 상품도 합계가 낮은 순으로 함께 (2026-12-26 실제 사이트: '네 명이야' 뒤 추천이 하나뿐)."""
    need = want.get("people")
    if not need or any((c.get("role") or "") == "exact" for c in picks):
        return picks, rest, 0
    able = []
    for c in rest:
        off = {k for k, (v, _why) in marks(c, want).items() if v == 9}
        got = kit_compare.packs(c.get("title") or "", need)
        if off != {"people"} or not got or got[0] != got[1] or not c.get("price") or any(c.get(k) for k in ("twin", "bulk", "off_ask", "held")):
            continue
        total = got[0] * c["price"]
        if in_budget(c) and in_budget(dict(c, price=total, total=None)):
            able.append((total, c, got[0]))
    able = sorted(able, key=lambda r: r[0])[: max(PACK_PICKS - len(picks), 0)]
    used = {c["key"] for _t, c, _n in able}
    more = [dict(c, role="alt", role_label=f"{n}팩으로 맞추기") for _t, c, n in able]
    return [*picks, *more], [c for c in rest if c["key"] not in used], len(more)


def packs_first(picked: dict, need: int, budget: dict | None = None) -> dict | None:
    """한 팩으로 맞는 상품이 없을 때 — 인분이 적힌 상품을 필요한 팩 수의 합계가 낮은 순으로 앞에 (2026-12-28 맥 확인: 떡볶이).

    인분 표기가 없는 상품이 앞에 서면 견주겠다던 팩 수와 합계를 보여 줄 수 없다. 견줄 것이 없거나 한 팩으로 맞는 것이 있으면 None."""
    from app.services.chat.budget import fits

    pool = [*picked["picks"], *picked["others"]]
    if any(marks(c, {"people": need})["people"][0] == 0 for c in pool if not c.get("off_ask")):
        return None
    able = []
    for c in pool:
        got = kit_compare.packs(c.get("title") or "", need)
        if not got or got[0] != got[1] or not c.get("price") or any(c.get(k) for k in ("twin", "bulk", "off_ask", "held")):
            continue
        total = got[0] * c["price"]
        if not budget or fits(dict(c, price=total, total=None), budget):
            able.append((total, c, got[0]))
    if not able:
        return None
    able = sorted(able, key=lambda r: r[0])[:PACK_PICKS]
    used = {c["key"] for _t, c, _n in able}
    picks = []
    for i, (_t, c, n) in enumerate(able):
        line = {"text": f"{kit_compare.serving_text(c['title'])} 표기라 {need}명이면 {kit_compare.packs_cost(c, need)}", "basis": "mall"}
        label = "합계가 가장 낮은 선택" if i == 0 and len(able) > 1 else f"{n}팩으로 맞추기" if n > 1 else "한 팩으로 넉넉해요"
        picks.append(dict(c, role="serving" if i == 0 else "alt", role_label=label, why=[line], reason=line["text"], evidence=[]))
    rest = [dict(c, role=None, role_label=None, evidence=[]) if c.get("role") else c for c in pool if c["key"] not in used]
    out = dict(picked, picks=picks, others=rest, by_serving=True, attr="인분")
    for k in ("kit_top", "kit_packs", "kit_sure"):
        out.pop(k, None)
    for rank, c in enumerate([*picks, *rest], 1):
        c["rank"] = rank
    return out


def packs_md(picked: dict, need: int) -> str:
    from app.services.chat import list_talk

    rows = [f"- {list_talk.mark(i)} {kit_compare.serving_text(c['title'])} 표기: {kit_compare.packs_cost(c, need)}" for i, c in enumerate(picked["picks"])]
    return (f"**{need}명** 기준으로, 상품명에 인분이 적힌 것부터 필요한 팩 수와 합계를 견줬어요.\n" + "\n".join(rows)
            + "\n\n인분 표기가 없거나 묶음이라 전체 양이 확실하지 않은 상품은 '다른 후보'에 두었어요.")  # fmt: skip


def _serving_first(picked: dict, want: dict) -> dict:
    """맞는 인분 → 필요한 팩 수 → 상품가 합계 순으로 1번을 정한다. 100g당 가격은 그다음 (2026-12-26 사용자).

    밀키트 무게에는 육수가 들어 있기도 해 100g당 가격이 낮다고 여럿이 먹기에 맞는 것은 아니다. 다른 자리와 순서는 그대로 둔다."""
    need, cards = want.get("people"), [*picked["picks"], *picked["others"]]
    fits = lambda c: marks(c, want).get("people" if need else "family", (1,))[0] == 0  # noqa: E731
    open_ = [c for c in cards if c.get("price") and not any(c.get(k) for k in ("bulk", "over_budget", "off_ask", "held", "twin"))]
    if want.get("family"):
        cand = [c for c in open_ if (kit_compare.serving_range(c["title"]) or (0,))[0] >= FAMILY_MIN]
        price, text = (lambda c: c["price"]), "상품명에 {said} 표기가 있어 둘보다 많은 가족이 드시기에 먼저 볼 만해요"
    elif not need or need < 2:
        return picked
    elif cand := [c for c in open_ if fits(c)]:
        price, text = (lambda c: c["price"]), f"상품명에 {{said}} 표기 — {need}인분에 맞는 표기 가운데 상품가가 가장 낮아요"
        if len(cand) == 1:
            text = f"상품명에 {{said}} 표기 — 말씀하신 {need}인분에 맞아요"
    else:       # 한 팩으로 되는 것이 없으면 필요한 팩 수로 셈한 합계
        packs = {c["key"]: p for c in open_ if (p := kit_compare.packs(c["title"], need)) and p[0] == p[1] > 1}
        if any(marks(c, want)["people"][0] != 9 for c in open_):
            return picked
        cand = [c for c in open_ if c["key"] in packs]
        price = lambda c: packs[c["key"]][0] * c["price"]  # noqa: E731
        text = f"{{said}} 표기라 {need}명이면 {{cost}}" + (". 견준 상품 가운데 합계가 가장 낮아요" if len(cand) > 1 else "")
    if not cand:
        return picked
    best = min(cand, key=price)
    line = {"text": text.format(said=kit_compare.serving_text(best["title"]), cost=kit_compare.packs_cost(best, need or FAMILY_MIN)), "basis": "mall"}
    first = picked["picks"][0] if picked["picks"] else None
    if first and first["key"] == best["key"]:
        if first.get("role") == "lowest":       # 하나뿐이면 '확인된 판매가'보다 인분이 맞는다는 까닭이 먼저
            lead = dict(first, role="serving", role_label="인분에 맞춘 선택", reason=line["text"],
                        why=[line, *(w for w in first["why"] if "이 상품 하나예요" not in w["text"])][:3])  # fmt: skip
        else:
            lead = dict(first, why=[*first["why"][:1], line, *first["why"][1:]][:3])
    else:
        role = {} if best.get("role") == "value" else {"role": "serving", "role_label": "인분에 맞춘 선택"}
        lead = dict(best, why=[line, *(best.get("why") or [])][:3], reason=line["text"], evidence=[], **role)
    picks = [lead, *(c for c in picked["picks"] if c["key"] != best["key"])]
    others = [c for c in picked["others"] if c["key"] != best["key"]]
    if len(picks) > max(len(picked["picks"]), 1) and len(picked["picks"]) >= 4:
        others.insert(0, dict(picks.pop(), role=None, role_label=None))
    if first and first["key"] != best["key"]:       # '1번보다 비싸요'의 1번이 바뀌었다 — 견준 상품의 이름표로 말한다
        ref = f"{first.get('role_label') or '견준'} 상품보다"
        fix = lambda c: dict(c, why=[dict(w, text=w["text"].replace("1번보다", ref)) if isinstance(w, dict) else w for w in c.get("why") or []])  # noqa: E731
        picks, others = [fix(c) for c in picks], [dict(f, reason=(f.get("reason") or "").replace("1번보다", ref)) for f in map(fix, others)]
    for rank, c in enumerate([*picks, *others], 1):
        c["rank"] = rank
    return dict(picked, picks=picks, others=others)


def note(picked: dict, want: dict) -> str:
    """무엇을 상품명에서 확인했고 무엇은 못 했는지 — 목록 앞에 한 번."""
    from app.services.chat import list_talk

    cards = list(picked["picks"]) + list(picked["others"])
    lines = []
    for k, name in (("people", f"{want.get('people')}인분"), ("family", "가족이 드실 양"), ("minutes", f"{want.get('minutes')}분 안"), ("dishes", LABEL["dishes"]), ("easy", LABEL["easy"])):  # fmt: skip
        if not want.get(k):
            continue
        by: dict[int, list[str]] = {}
        if k in ("people", "family") and all(marks(c, want)[k][0] == 9 for c in cards):
            lines.append(
                f"- **{name}**: 찾은 상품은 모두 표기된 양이 더 적어요. 한 팩으로는 모자라 여러 팩이 필요할 수 있어요"
            )
            continue
        for i, c in enumerate(cards):
            by.setdefault(marks(c, want)[k][0], []).append(list_talk.mark(i))
        bits = [f"표기로 맞는 것 {' '.join(by[0])}"] if by.get(0) else []
        if k == "family":       # 2026-12-26: 많아야 3인분인 '2~3인분'을 '3인분 이상'이라고 묶었다 — 걸친 표기는 적힌 그대로
            groups: dict[str, list[str]] = {}
            for i, c in enumerate(cards):
                if marks(c, want)[k][0] == 0:
                    low = kit_compare.serving_range(c["title"])[0]
                    said = f"{FAMILY_MIN}인분 이상" if low >= FAMILY_MIN else kit_compare.serving_text(c["title"])
                    groups.setdefault(said, []).append(list_talk.mark(i))
            bits = [f"{said} 표기 {' '.join(ms)}" for said, ms in groups.items()]
        bits += [f"더 많은 양 {' '.join(by[2])}"] if by.get(2) else []
        bits += [f"{'한 팩으로 모자랄 수 있는 것' if k == 'family' else '한 팩으로 모자란 것' if k == 'people' else '맞지 않는 것'} {' '.join(by[9])}"] if by.get(9) else []
        if by.get(1):
            bits.append(f"표기 없음 {' '.join(by[1])}" if bits else "상품명에 적힌 상품이 없어 확인하지 못했어요")
        lines.append(f"- **{name}**: {' · '.join(bits)}")
    tail = "상품명에 적힌 것만 봤어요. 조리 시간과 손질은 판매처의 조리법에서 확인해 주세요."
    if want.get("family"):
        tail = ("상품명에 적힌 인분만 봤어요. 몇 분이 드시는지는 정하지 않았으니, '네 명이야'처럼 알려 주시면 "
                "필요한 팩 수와 합계로 다시 견줘 드릴게요.")  # fmt: skip
    none = all(v != 0 for c in cards for v, _why in marks(c, want).values())
    head = (
        "에 상품명 표기가 맞는 것부터 놓았어요."
        if picked.get("kit_top") and picked.get("kit_sure")
        else "에 " + ("맞는다고 표기로 확인된 상품은 없어요. " if none else "") + "표기가 어긋나는 상품은 뒤에 두었어요."
        if picked.get("kit_top")
        else "을 상품명에서 확인해 봤어요. 적어 주신 이름과 같은 상품을 맨 앞에 두었어요."
        if any(c.get("role") == "exact" for c in cards)
        else "을 상품명에서 확인해 봤어요. 순서를 가를 만한 차이는 없었어요."
    )
    return f"말씀하신 조건(**{label(want)}**){head}\n" + "\n".join(lines) + f"\n\n{tail}"
