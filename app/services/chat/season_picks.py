"""제철 추천 — '겨울철 제철 회' 같은 묶음 질문에 "이런 상품은 어때요?" (2026-12-04 사용자 요청).

예전에는 '겨울철 제철 회' 문장 그대로 쿠팡에서 검색했다. 이제 data/season_picks.csv 의 목록(제철·고르는 요령 한 줄)을
먼저 보여 주고, 앞의 3가지는 상품 후보를, 나머지는 칩으로 이어 간다.

* 목록 내용은 수산물 전문 유튜버 영상(입질의추억, 2026-12 연말 수산물 추천)과 공개 자료를 사람이 정리한 것 — 가격·효능 문구 금지.
  12-04 GPT 검토: 내장(간) 생식 권유 삭제, 단정 문장 완화('의견이 많아요'), 양식·축양 구분, 제목 '겨울에 즐기기 좋은 회'.
* 판별: 철 말(겨울·연말·제철·12월…) + 묶음 말(회·횟감·생선회…) 이 있고, 구체적인 생선 이름이 없을 때만.
  '방어회 추천'·'겨울 참돔회' 처럼 이름이 있으면 평소 상품 검색.
* 철은 오늘 달(months)로 고른다. '겨울'이라고 직접 말하면 달과 상관없이 겨울 목록.
* 12-04 2차: '광어 말고'(그 생선 빼고) · '하나만'(첫째 하나) · 맛(담백·기름진·쫄깃·사각 — taste 칸으로 거름, 맞는 게 없으면 전체).
  맛 표시는 흔히 알려진 식감·맛 경향일 뿐 개체·손질에 따라 다르다. '지금·이번 주'나 맛 말만 있어도 지금 달 목록으로 답한다.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "season_picks.csv"
SHOW_PRODUCTS = 3            # 상품 후보를 보여 줄 앞 항목 수 (쿠팡 호출 3번)
SHOW_LINES = 4               # 12-04 GPT 검토: 첫 답이 길다 — 목록은 앞 4가지만 설명하고 나머지는 이름만(칩으로 이어 감)
TITLES = {"겨울": "겨울에 즐기기 좋은 회"}   # 연중 양식 어종도 들어 있어 '제철 회'라고 단정하지 않는다 (GPT 검토)

SEASON_RE = re.compile(r"겨울|동절기|연말|송년|크리스마스|제철|(?<!\d)(?:12|1|2)\s*월")
GROUPS: dict[str, re.Pattern] = {
    "회": re.compile(r"횟감|회\s*거리|생선\s*회|사시미|모둠\s*회|(?<![가-힣])회(?=$|[\s?!.,~]|\s*(?:추천|뭐|어떤|종류|먹|좋|맛|는|가|를|로|도|요))"),
}
FISH_RE = re.compile(r"방어|참돔|도미|숭어|밀치|쥐치|돌돔|줄돔|감성돔|가자미|이시가리|광어|넙치|우럭|농어|도다리|연어|참치|민어|전어"
                     r"|고등어|삼치|갈치|대게|킹크랩|굴|과메기|문어|오징어|한치|전복|해삼|멍게|성게|새우|관자|홍어|복어|참복|능성어|다금바리")
NOT_RE = re.compile(r"곳|식당|맛집|횟집|가게|뜨는\s*법|써는\s*법|손질|레시피|만드|회사|회의|회식\s*장소")
_WINTER = {"겨울", "동절기", "연말", "송년", "크리스마스", "12월", "1월", "2월"}


@lru_cache(maxsize=1)
def _rows() -> tuple[dict, ...]:
    if not PATH.exists():
        return ()
    with PATH.open(encoding="utf-8-sig", newline="") as fh:
        return tuple(dict(r) for r in csv.DictReader(fh))


EXCLUDE_RE = re.compile(r"([가-힣]+?)\s*(?:은|는)?\s*(?:말고|빼고|말구|제외(?:하고)?|싫어(?:하는데)?|느끼한데)")
ONE_RE = re.compile(r"하나만|한\s*가지만|딱\s*하나|한\s*개만|1\s*개만|하나\s*(?:고르|골라|꼽)|한\s*가지\s*(?:고르|골라|꼽)")
# 맛·식감 → 목록의 taste 칸 (기름진 쪽을 물으면 고소한 것도 함께)
TASTES: tuple[tuple[str, re.Pattern, set[str]], ...] = (
    ("담백한", re.compile(r"담백|기름기\s*(?:적|없)|느끼하지\s*않|덜\s*느끼|느끼한데|느끼해서|깔끔한"), {"담백"}),
    ("기름진", re.compile(r"기름진|기름\s*(?:많|오른|낀)|고소"), {"기름진", "고소"}),
    ("쫄깃한", re.compile(r"쫄깃|씹는\s*맛|탱탱"), {"쫄깃"}),
    ("사각거리는", re.compile(r"사각|아삭"), {"사각"}),
)
NOW_RE = re.compile(r"지금|요즘|요새|이번\s*주|주말")       # 철 말이 없어도 지금 달 목록으로 (12~2월이면 겨울)


def _excluded(text: str) -> list[str]:
    return [w for w in EXCLUDE_RE.findall(text or "") if FISH_RE.search(w)]


def _hit(row: dict, word: str) -> bool:
    return bool(word in row["name"] or (row.get("must") and re.search(row["must"], word)))


# 2026-12-06 GPT 검토: '대방어가 비싼데 비슷한 생선' 에 대방어 상품 8개를 다시 보여 줬다 — 대체 요청은 **다른 어종** 후보로.
#   기준 어종을 빼고, 기준 어종의 맛 칸(taste)과 겹치는 어종을 '비슷한 쪽', 나머지를 '맛은 다른 쪽'으로 나눈다.
#   더 싸다는 말은 하지 않는다 (같은 중량·상태 가격이 확인될 때만 — 아래 상품 가격으로 견주게 한다).
SUB_RE = re.compile(r"비슷한|비슷하게|비슷하고|비슷한\s*맛|대신|대체|닮은|같은\s*맛|급\s*(?:으로|의)?\s*(?:맛|회)")
PRICY_RE = re.compile(r"비싸|비싼|부담|돈이|가격이\s*(?:높|세|올라)|살\s*떨")
_PARTICLE_TAIL = re.compile(r"(?:회|가|이|는|은|를|을|도|만|이랑|랑|하고|와|보다|처럼|만큼|의)+$")


def _substitute_base(text: str) -> str | None:
    """'대방어가 비싼데 비슷한 생선' → '대방어'. 대체 말(비슷한·대신·대체 …)이 있고 생선 이름이 하나일 때만."""
    if not SUB_RE.search(text):
        return None
    words = []
    for tok in re.split(r"[\s,.!?~]+", text):
        if FISH_RE.search(tok):
            word = _PARTICLE_TAIL.sub("", tok) or tok
            if word not in words:
                words.append(word)
    return words[0] if len(words) == 1 else None


def detect(text: str, today: dt.date | None = None) -> dict | None:
    """{'season','group','items','one','taste','excluded','substitute'} 또는 None (평소 경로)."""
    t = (text or "").strip()
    if not t or len(t) > 50 or NOT_RE.search(t):
        return None
    base = _substitute_base(t)
    if base:
        return _substitute(t, base, today)
    excluded = _excluded(t)
    rest = EXCLUDE_RE.sub(" ", t) if excluded else t          # '광어 말고' 의 광어는 생선 이름 검사에서 뺀다
    if FISH_RE.search(rest):
        return None
    group = next((g for g, rx in GROUPS.items() if rx.search(t)), None)
    if group is None and any(w.endswith("회") for w in excluded):      # '광어회 말고 다른 거'
        group = "회"
    if group is None:
        return None
    taste = next(((label, tags) for label, rx, tags in TASTES if rx.search(t)), None)
    if not (SEASON_RE.search(t) or NOW_RE.search(t) or taste or excluded):   # '방어 말고 맛있는 회' 도 지금 달 목록
        return None
    said = {m.replace(" ", "") for m in SEASON_RE.findall(t)}
    month = (today or dt.date.today()).month
    winter_said = bool(said & _WINTER)
    items = [r for r in _rows() if r["group"] == group
             and (r["season"] == "겨울" if winter_said else str(month) in r["months"].split("|"))]
    items = [r for r in items if not any(_hit(r, w) for w in excluded)]
    if not items:
        return None
    taste_miss = False
    if taste:
        fit = [r for r in items if set((r.get("taste") or "").split("|")) & taste[1]]
        if fit:
            items = fit
        else:
            taste_miss = True
    one = bool(ONE_RE.search(t))
    return {"season": items[0]["season"], "group": group, "items": items[:1] if one else items, "more": items[1:] if one else [],
            "one": one, "taste": taste[0] if taste else None, "taste_miss": taste_miss, "excluded": excluded}


def _substitute(t: str, base: str, today: dt.date | None) -> dict | None:
    rows = [r for r in _rows() if r["group"] == "회"]
    base_row = next((r for r in rows if _hit(r, base)), None)
    if base_row is None:                       # 목록에 없는 어종('갈치 대신') — 평소 경로
        return None
    month = (today or dt.date.today()).month
    base_tags = {x for x in (base_row.get("taste") or "").split("|") if x}
    items = [r for r in rows if r is not base_row and str(month) in r["months"].split("|")]
    if not items:
        return None
    taste = next(((label, tags) for label, rx, tags in TASTES if rx.search(t)), None)
    want = taste[1] if taste else base_tags                # '담백한 걸로' 라고 하면 그 맛 기준
    def shared(r: dict) -> int:
        return len(set((r.get("taste") or "").split("|")) & want)

    similar = sorted((r for r in items if shared(r)), key=lambda r: -shared(r))   # 겹치는 맛이 많은 순 (같으면 목록 순)
    other = [r for r in items if r not in similar]
    pricy = bool(PRICY_RE.search(t))
    if pricy:                      # 가격 부담을 말했으면 고급 횟감(premium)은 맨 뒤로 — 빼지는 않는다
        similar = [r for r in similar if not r.get("premium")] + [r for r in similar if r.get("premium")]
        other = [r for r in other if not r.get("premium")] + [r for r in other if r.get("premium")]
        items_all = [r for r in similar + other if not r.get("premium")] + [r for r in similar + other if r.get("premium")]
    else:
        items_all = similar + other
    return {"season": items[0]["season"], "group": "회", "items": items_all, "more": [], "one": False,
            "taste": taste[0] if taste else None, "taste_miss": False, "excluded": [base],
            "substitute": {"base": base, "base_tags": sorted(base_tags), "similar": [r["name"] for r in similar],
                           "pricy": pricy}}


def _sub_intro(plan: dict) -> str:
    sub = plan["substitute"]
    base, tags = sub["base"], set(sub["base_tags"])
    why = "가격 부담이 덜할 수 있는 " if sub["pricy"] else ""
    lines = [f"**{base} 대신** 먹을 {why}횟감을 찾으시는군요. {base}{_eun(base)} 빼고, "
             f"{'·'.join(sorted(tags)) + ' 맛' if tags else '맛'}이 비슷한 쪽과 맛은 다른 쪽을 나눠 봤어요.", ""]
    shown = plan["items"][:SHOW_LINES]
    for r in shown:
        rt = [x for x in (r.get("taste") or "").split("|") if x]
        same = [x for x in rt if x in tags]
        diff = [x for x in rt if x not in tags]
        if same:
            rel = f"비슷한 점: {'·'.join(same)}" + (f" / 다른 점: {'·'.join(diff)}" if diff else "")
        else:
            rel = f"다른 점: {'·'.join(rt)}" if rt else "맛 정보 없음"
        if sub["pricy"] and r.get("premium"):
            rel += " / 고급 횟감이라 가격 부담은 클 수 있어요"
        lines.append(f"- **{r['name']}** ({rel}) — {r['note']}")
    rest = plan["items"][SHOW_LINES:]
    if rest:
        lines += ["", f"그 밖에 **{'·'.join(_short(r['name']) for r in rest)}**도 있어요."]
    heads = [r["query"].removesuffix("회") for r in plan["items"][:SHOW_PRODUCTS]]
    lines += ["", f"아래에는 {'·'.join(heads)} 상품을 모았어요. 어느 쪽이 더 싼지는 **같은 중량·손질 상태의 가격**으로 견줘 보세요."]
    return "\n".join(lines)


def sub_chips(plan: dict) -> list[str]:
    """대체 답 아래 — 같은 어종을 싸게 사는 길은 따로."""
    base = plan["substitute"]["base"]
    return [f"{base} 가격 낮은 순으로 보여 줘"]


def _eun(word: str) -> str:
    """받침이 있으면 '은', 없으면 '는'."""
    ch = (word or " ")[-1]
    return "은" if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else "는"


def _tags(row: dict) -> str:
    tags = [x for x in (row.get("taste") or "").split("|") if x]
    return f" · {'·'.join(tags)}" if tags else ""


def intro(plan: dict) -> str:
    if plan.get("substitute"):
        return _sub_intro(plan)
    head = f"**{TITLES.get(plan['season'], plan['season'] + ' ' + plan['group'])}**"
    pre = []
    if plan.get("excluded"):
        words = "·".join(plan["excluded"])
        pre.append(f"{words}{_eun(words)} 빼고 골랐어요.")
    if plan.get("taste_miss"):
        pre.append(f"{plan['taste']} 쪽으로 따로 표시한 횟감이 없어 전체 목록을 보여 드려요.")
    if plan.get("one"):
        r = plan["items"][0]
        lines = pre + [f"{head} 하나만 고른다면 **{r['name']}**이에요{_tags(r).replace(' · ', ' — ', 1)}.", "", r["note"]]
        return "\n".join(lines)
    if plan.get("taste") and not plan.get("taste_miss"):
        lines = pre + [f"{head} 중 **{plan['taste']}** 쪽이라면, 이런 상품은 어때요?", ""]
    else:
        lines = pre + [f"{head}, 이런 상품은 어때요?", ""]
    shown, rest = plan["items"][:SHOW_LINES], plan["items"][SHOW_LINES:]
    lines += [f"- **{r['name']}**{_tags(r)} — {r['note']}" for r in shown]
    if rest:
        lines += ["", f"그 밖에 **{'·'.join(_short(r['name']) for r in rest)}**도 있어요. 맨 아래 버튼으로 이어서 볼 수 있어요."]
    heads = [r["query"].removesuffix("회") for r in plan["items"][:SHOW_PRODUCTS]]
    lines += ["", f"아래에는 {'·'.join(heads)} 상품을 모았어요."]
    return "\n".join(lines)


def _short(name: str) -> str:
    return name.split(" (")[0]


NOTE = "수산물 전문가들의 연말 추천 의견과 공개 자료를 정리했어요. 맛·기름 오른 정도는 바다·해마다·개체마다 달라요."
AFTER = "상품마다 자연산·양식·축양 여부와 손질 상태가 달라요. 상품명과 판매처 표기를 확인해 주세요."


def shopping(plan: dict) -> tuple[list[str], dict[str, str], list[str]]:
    """(상품을 찾을 검색어, 검색어별 상품명에 있어야 할 말, 칩으로 넘길 나머지 이름)."""
    head = plan["items"][:SHOW_PRODUCTS]
    queries = [r["query"] for r in head]
    must = {r["query"]: r["must"] for r in head if r.get("must")}
    rest = [r["query"] for r in plan["items"][SHOW_PRODUCTS:]] + [r["query"] for r in plan.get("more", [])[:3]]
    return queries, must, rest
