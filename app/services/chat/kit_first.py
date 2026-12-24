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
    r"(?<!\d)(\d)\s*(?:인분|인용|명|식구)|(한|두|세|네|다섯|여섯)\s*(?:명|사람|식구|분이)|(?<![가-힣])(둘|셋|넷|다섯|여섯)(?:이|이서|\s|$)(?!\s*(?:다|중|모두)(?![가-힣]))"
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

LABEL = {"dishes": "설거지 적게", "easy": "손 덜 가게"}


def _n(w: str) -> int:
    return int(w) if w.isdigit() else _KO[w]


def read(text: str | None, query: str | None) -> dict:
    """{'people','minutes','dishes','easy'} 가운데 말한 것만. 밀키트를 찾는 말이 아니면 빈 dict."""
    t = " ".join((text or "").split())
    if not KIT.search(f"{query or ''} {t}") or re.search(r"\d?\s*(?:한|두|\d)\s*팩.{0,16}팩", t):
        return {}
    out: dict = {}
    adult, kid = _ADULT.search(t), _KID.search(t)
    if adult:
        out["people"] = _n(adult[1]) + (_n(kid[1]) if kid else 0)
    elif not kid and (m := _PEOPLE.search(t)):  # '아이 둘'만 말하면 모두 몇 명인지 모른다
        out["people"] = _n(next(g for g in m.groups() if g))
    elif re.search(r"(?<![가-힣])혼자|1인\s*가구|혼밥", t):
        out["people"] = 1
    if m := _WANT_MIN.search(t):
        out["minutes"] = _KO_MIN.get(m[1]) or int(m[1])
    if _DISHES.search(t):
        out["dishes"] = True
    if _EASY.search(re.sub(r"설거지\S*\s*\S*" + (r"|귀찮\S*" if out.get("dishes") else ""), " ", t)):
        out["easy"] = True
    return out


def label(want: dict) -> str:
    bits = [f"{want['people']}인분"] if want.get("people") else []
    bits += [f"{want['minutes']}분 안"] if want.get("minutes") else []
    return " · ".join(bits + [LABEL[k] for k in ("dishes", "easy") if want.get(k)])


def phrase(want: dict) -> str:
    """다시 부를 때 문장에 붙일 말 — read 가 그대로 다시 읽는다."""
    bits = [f"{want['people']}인분"] if want.get("people") else []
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
            else (9, f"{said} 표기라 {need}인분에는 모자라요")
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
    off = sum(v == 9 for v in got) + (0 if in_budget(card) else 10) + (5 if card.get("bulk") or card.get("held") else 0)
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
        return picked
    new = choose(top)
    rest = []
    for c in sorted((c for c in pool if keys[c["key"]] != best), key=lambda c: (not in_budget(c), bool(c.get("bulk")), keys[c["key"]])):
        why = [{"text": w, "basis": "mall"} for v, w in marks(c, want).values() if v]
        if not in_budget(c) or c.get("bulk") or c.get("held"):
            why = list(c.get("why") or []) + why
        rest.append(dict(c, role=None, role_label=None, why=why, reason=why[0]["text"] if why else "", evidence=[]))
    out = dict(picked, picks=new["picks"], others=list(new["others"]) + rest, kit_top=len(top))
    for rank, c in enumerate(out["picks"] + out["others"], 1):
        c["rank"] = rank
    used = [n for k, n in (("people", "인분"), ("minutes", "조리 시간"), ("dishes", "설거지"), ("easy", "손질"))
            if any(marks(c, want).get(k, (1,))[0] != 1 for c in pool)]  # fmt: skip
    out["attr"] = "·".join([*([picked["attr"]] if picked.get("attr") else []), *used]) or None
    return out


def note(picked: dict, want: dict) -> str:
    """무엇을 상품명에서 확인했고 무엇은 못 했는지 — 목록 앞에 한 번."""
    from app.services.chat import list_talk

    cards = list(picked["picks"]) + list(picked["others"])
    lines = []
    for k, name in (("people", f"{want.get('people')}인분"), ("minutes", f"{want.get('minutes')}분 안"), ("dishes", LABEL["dishes"]), ("easy", LABEL["easy"])):  # fmt: skip
        if not want.get(k):
            continue
        by: dict[int, list[str]] = {}
        if k == "people" and all(marks(c, want)[k][0] == 9 for c in cards):
            lines.append(
                f"- **{name}**: 찾은 상품은 모두 표기된 양이 더 적어요. 한 팩으로는 모자라 여러 팩이 필요할 수 있어요"
            )
            continue
        for i, c in enumerate(cards):
            by.setdefault(marks(c, want)[k][0], []).append(list_talk.mark(i))
        bits = [f"표기로 맞는 것 {' '.join(by[0])}"] if by.get(0) else []
        bits += [f"더 많은 양 {' '.join(by[2])}"] if by.get(2) else []
        bits += [f"맞지 않는 것 {' '.join(by[9])}"] if by.get(9) else []
        if by.get(1):
            bits.append(f"표기 없음 {' '.join(by[1])}" if bits else "상품명에 적힌 상품이 없어 확인하지 못했어요")
        lines.append(f"- **{name}**: {' · '.join(bits)}")
    tail = "상품명에 적힌 것만 봤어요. 조리 시간과 손질은 판매처의 조리법에서 확인해 주세요."
    head = (
        "에 상품명 표기가 맞는 것부터 놓았어요."
        if picked.get("kit_top")
        else "을 상품명에서 확인해 봤어요. 순서를 가를 만한 차이는 없었어요."
    )
    return f"말씀하신 조건(**{label(want)}**){head}\n" + "\n".join(lines) + f"\n\n{tail}"
