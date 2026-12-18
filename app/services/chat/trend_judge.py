"""'두바이 초콜릿 아직도 유행이야?' — 상품 목록 대신 지금 위치를 말한다 (2026-12-17, roadmap_next_trend_judgment T-2·T-3).

식품 이름 + 유행이 지났는지 묻는 말이 함께 있을 때만. 사는 말('추천해 줘')이나 '왜 유행해?'는 원래 길로 둔다.
- 위치는 trends/interest.py 가 물을 때마다 잰다. 자료가 없으면 모른다고 하고 식품의 특징만 말한다.
- 매장 줄·대기 시간·매장 수·판매량은 자료가 없다 — 모른다고 말한다. 앞으로의 예측도 하지 않는다.
- 식품 이름·특징은 data/trend_foods.csv. 표에 없는 이름은 식품 순위 파일에 있던 이름만 받는다. AI 호출 없음.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "trend_foods.csv"
SHOW_NEXT = 5

_STRONG = re.compile(
    r"(?:아직도?|여전히|지금도|요즘도|요새도)\s*(?:계속\s*)?(?:많이\s*)?(?:유행|인기|핫|뜨거|난리|대세|잘\s*(?:나가|팔))|"
    r"(?:아직도?|여전히|지금도|요즘도|요새도)\s.{0,14}?많이\s*(?:들\s*)?(?:해\s*)?(?:먹는\s*(?:편|거|것|음식)|먹어요?\s*\?|먹나|찾아\S*\s*\?|찾는\s*(?:편|거))|"
    r"한물|끝물|유행(?:은|이|도)?\s*(?:다\s*|이미\s*|벌써\s*|완전히\s*)?(?:끝|지났|지나|식었|갔)|"
    r"인기(?:는|가|도)?\s*(?:다\s*|이미\s*|많이\s*)?(?:끝|식었|식은|떨어|사라|시들)|"
    r"(?:이제|완전히|벌써|이미|다)\s*(?:완전히\s*|다\s*)?끝(?:난|났)"
)
_WEAK = re.compile(
    r"유행(?:이야|인가|이에요|인가요|이니|\s*중이야|\s*중인가)|줄\s*(?:서|설)|(?:사|먹어)\s*볼\s*만|먹을\s*만|사도\s*될까"
)
_NOT = re.compile(
    r"추천|골라|찾아\s*줘|보여\s*줘|주문|배송|최저|왜\s(?!안\s*보|난리)|이유|간은|간을|레시피|만드는|만들|끓이|유통기한|소비기한|상했|상한|먹어도|보관|냉장|냉동|남은"
)
# 유행 식품 표(trend_foods.csv)에 있는 이름일 때만 쓰는 넓은 말 (2026-12-17 150문장 시험: 좁은 말만으로는 50개 중 15개)
_WIDE = re.compile(
    r"유행|인기|열풍|붐|대세|정점|반짝|거품|뒷북|잠잠|시들|꺾[였이]|핫(?:해|한가|하|플)|난리|잘\s*나가|예전만|추억의|옛날\s*(?:거|것|음식|간식)|"
    r"(?:뜨|지)는\s*(?:중|거|건|추세)|철\s*지[난났]|관심\S*\s*(?:많이\s*|좀\s*)?(?:줄|식|떨어|없)|"
    r"(?:요즘|요새|지금|아직)(?:도|은|까지)?\s.{0,8}?(?:사람들?\S*\s*(?:찾|먹|사)|(?:많이\s*)?(?:들\s*)?(?:먹어|먹나|마셔|마시나|찾아|찾나)\S*\s*\?)|"
    r"(?:아무도|이제)\s*안\s*(?:먹|마시|마셔|찾)|끝(?:난|났|물)|일상\s*\S{0,3}\s*(?:된|됐)|"
    r"어디\s*쯤|어느\s*(?:단계|위치|쯤)"     # 2026-12-18 사용자 설문 '이 간식 어디쯤일까요?'
)
_WIDE_NOT = re.compile(  # 유행이라는 말이 있어도 다른 것을 묻는 말
    r"차이|칼로리|카페인|무슨\s*맛|몇\s*(?:분|개|g|시간)|\d\s*(?:kg|g|개|인분|원)|선물|이하|사고\s*싶|예약|세일|품절(?!\s*대란)|매일|효과|살찌|언제\s*부터\s*(?:팔|파|나오|나와)|어디(?:서|에서)?\s*(?:사|팔|파)|사고|"
    r"(?:유행|인기)\s*(?:많은|있는|좋은|하는)\s*(?:맛|브랜드|제품|상품|가게|곳|집|걸)|인기\s*(?:순|상품|제품|브랜드)"
)
_NEXT = re.compile(r"대신|다음|후속|그럼\s*요즘|요즘\s*(?:애들|아이들|학생|십대|10대)|뭐\s*(?:먹|가\s*유행|가\s*인기)")
_QUEUE = re.compile(r"줄\s*(?:서|설)|웨이팅|대기|오픈\s*런")
_LEAD = re.compile(r"^(?:요즘|요새|지금|근데|그런데|혹시|저기|음|그|이제)\s+")


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s or "").lower()


@lru_cache(maxsize=1)
def foods() -> tuple[dict, ...]:
    with PATH.open(encoding="utf-8", newline="") as fh:
        return tuple(dict(r, aliases=r["aliases"].split("|")) for r in csv.DictReader(fh))


def keywords(row: dict) -> list[str]:
    return list(dict.fromkeys([*row["aliases"], *(_flat(a) for a in row["aliases"])]))


_FUTURE = re.compile(
    r"언제\s*까지|앞으로|곧\s|오래\s*(?:갈|가)|얼마나\s*(?:더\s*)?(?:갈|가겠)|더\s*갈까|언제\s*(?:꺼|끝|식)"
)
FUTURE_MD = (
    "**앞으로 얼마나 더 갈지** — 예측은 하지 않아요. 맞는지 확인한 방법이 아직 없어서, 지금까지의 흐름만 말씀드려요."
)


def future(t: str) -> bool:
    return bool(_FUTURE.search(t or ""))


def food_in(text: str) -> dict | None:
    """문장에 있는 표의 식품 — 여러 개면 긴 이름, 먼저 나온 이름."""
    flat = _flat(text)
    hits = [(len(_flat(a)), -flat.index(_flat(a)), f) for f in foods() for a in f["aliases"] if _flat(a) in flat]
    return max(hits, key=lambda h: h[:2])[2] if hits else None


def only_food(text: str) -> dict | None:
    """'두쫀쿠'·'두쫀쿠 추천해 줘' 처럼 표의 식품만 찾는 말이면 그 줄 — '두쫀쿠 만들기 재료'는 아니다."""
    row = food_in(text)
    if row is None:
        return None
    rest = re.sub(r"(?:추천|찾아|골라|보여)\s*(?:해\s*)?(?:줘|주세요|줄래|봐)?|[\s.!?~]", "", text.lower())
    return row if rest in {_flat(a) for a in row["aliases"]} else None


def other_ask(t: str) -> bool:
    """사기·조리·보관처럼 유행이 아닌 것을 묻는 말."""
    return bool(_NOT.search(t) or _WIDE_NOT.search(t))


def shape(row: dict, t: str) -> dict:
    return {
        "food": row,
        "next": bool(_NEXT.search(t)),
        "queue": bool(_QUEUE.search(t)),
        "when": occasion(t),
        "future": future(t),
    }


def detect(text: str, known=None) -> dict | None:
    """{'food': 표의 줄, 'next': bool, 'queue': bool} 또는 None. known(name) -> 식품 순위에 있던 이름인지."""
    t = " ".join(re.sub(r"[\"'“”‘’]", " ", text or "").split())
    if not t or len(t) > 100 or _NOT.search(t):
        return None
    strong, row = _STRONG.search(t), food_in(t)
    wide = bool(row and _WIDE.search(t) and not _WIDE_NOT.search(t))
    if not (strong or wide or _WEAK.search(t)):
        return None
    if row is None and strong:
        head = re.sub(r"\([^)]*\)", " ", t[: strong.start()]).strip(" ,.?!")
        name = re.sub(r"(?:은|는|이|가|도)$", "", _LEAD.sub("", head)).strip()
        said = next((w for w in (head.split()[-1] if head else "", name) if _typo(w)), None)
        if said:
            return dict(shape(_typo(said), t), typo=said)
        if not known or strong.group(0).startswith("끝물"):  # '딸기 끝물이야?' 는 유행이 아니라 제철 질문
            return None
        if not re.fullmatch(r"[가-힣A-Za-z0-9]{2,10}(?: [가-힣A-Za-z0-9]{1,8})?", name) or not known(_flat(name)):
            return None
        row = {"name": name, "aliases": [name], "cand": "0", "what": "", "fit": "", "skip": ""}
    return shape(row, t) if row else None


def _typo(name: str) -> dict | None:
    """'참숑이' → 참송이 — 표의 이름과 자모 하나 차이이고 후보가 하나일 때만 (세 글자 이상)."""
    from app.services.chat import name_typo

    w = _flat(name)
    if len(w) < 3 or not re.fullmatch(r"[가-힣]+", w):
        return None
    hits = {
        f["name"]: f
        for f in foods()
        for a in f["aliases"]
        if len(_flat(a)) == len(w) and name_typo._dist(name_typo.jamo(w), name_typo.jamo(_flat(a))) == 1
    }
    return next(iter(hits.values())) if len(hits) == 1 else None


def candidates(row: dict) -> dict[str, list[str]]:
    return {f["name"]: keywords(f) for f in foods() if f["cand"] == "1" and f["name"] != row["name"]}


def _bat(w: str) -> bool:
    c = ord((w or " ")[-1]) - 0xAC00
    return 0 <= c < 11172 and c % 28 != 0


def _pct(p: float) -> str:
    return "1% 미만" if p < 0.01 else f"약 {round(p * 100)}%"


def _times(x: float) -> str:
    return f"{x:.0f}배" if x >= 5 else f"{x:.1f}배".replace(".0", "")


def _month(day: str) -> str:
    return f"{day[:4]}년 {int(day[5:7])}월"


HEAD = {
    "over": "유행은 지나갔어요. 다만 없어진 것은 아니고, 지금도 찾는 사람은 있어요.",
    "cooling": "한창때는 지났고, 관심이 내려가는 중이에요.",
    "low": "한창때보다는 낮지만, 관심이 더 줄지 않고 이어지고 있어요.",
    "rising": "지금 관심이 오르는 중이에요.",
    "peak": "지금이 한창때에 가까워요.",
    "steady": "한때 반짝한 유행이라기보다 꾸준히 찾는 식품이에요.",
    "holiday": "유행이라기보다 **설·추석 앞에** 특히 많이 찾는 식품이에요.",
    "growing": "유행이 지난 것이 아니라, 작년 같은 때보다 찾는 사람이 늘었어요.",
    "turned": "얼마 전까지 오르다가 **최근 꺾였어요.** 지금은 한창때보다 내려가는 중이에요.",
    "season": "유행이라기보다 해마다 제철이 되면 많이 찾는 식품이에요.",
}


_OCCASION = (
    (re.compile(r"연말|크리스마스|성탄|12\s*월"), 12, "연말"),
    (re.compile(r"연초|새해|1\s*월"), 1, "연초"),
    (re.compile(r"여름|복날"), 7, "여름"),
)


def occasion(text: str) -> tuple[int, str] | None:
    return next(((m, w) for rx, m, w in _OCCASION if rx.search(text or "")), None)


def occasion_md(row: dict, pos: dict | None, occ: tuple[int, str]) -> str | None:
    """'LA갈비 아직도 연말에 많이 해먹는 편이야?' — 물은 때를 달별 검색 관심으로 답한다."""
    months = (pos or {}).get("months") or {}
    if occ[0] not in months:
        return None
    lv, top = months[occ[0]], max(months, key=months.get)
    name, when = f"**{row['name']}**", occ[1]
    if lv >= 0.8:
        head = f"네, {name}{'은' if _bat(row['name']) else '는'} **{when}에 많이 찾는 편**이에요."
    elif lv >= 0.5:
        head = f"{name}{'은' if _bat(row['name']) else '는'} {when}에도 찾지만, **가장 많이 찾는 때는 아니에요.**"
    else:
        head = f"{name}{'은' if _bat(row['name']) else '는'} **{when}에 많이 찾는 편은 아니에요.**"
    if pos["stage"] == "holiday" and lv < 0.8:
        head += " 설·추석 앞에 훨씬 많이 찾아요."
    return (
        f"{head}\n\n- 최근 3년 동안 {occ[0]}월 검색 관심은 가장 높은 달({top}월)의 **{_pct(lv)}**{'이에요' if lv < 0.01 else '예요'}."
        + (
            f"\n- 그래도 {when} 모임에 잘 어울리는지는 검색량과 다른 이야기예요. 여럿이 구워 먹기 좋으면 고르셔도 돼요."
            if lv < 0.8
            else ""
        )
    )


def position_md(row: dict, pos: dict | None) -> str:
    name = row["name"]
    if pos is None:
        return f"**{name}**{'이' if _bat(name) else '가'} 지금도 유행인지는 **확인할 자료가 부족해요.** 추측해서 말씀드리지 않을게요."
    head = HEAD[pos["stage"]]
    if pos["stage"] == "over" and (pos["before"] or 0) >= 2:
        head = "한창때의 유행은 지나갔어요. 다만 유행 전보다는 여전히 많이 찾아요."
    lines = [f"**{name}** — {head}", ""]
    span = f"{pos['since']}년 이후" if pos.get("since") else "최근 5년"
    lines.append(
        f"- 최근 4주 검색 관심은 {span} 중 가장 높던 때({_month(pos['peak'])} 무렵)의 **{_pct(pos['pct'])}**{'이에요' if pos['pct'] < 0.01 else '예요'}."
    )
    if pos.get("since"):
        lines.append(f"- 가장 높던 때가 5년보다 앞이라 {pos['since']}년부터의 자료로 봤어요.")
    if pos.get("yoy") and pos["yoy"] >= 1.2:
        lines.append(f"- 작년 같은 때와 견주면 **약 {_times(pos['yoy'])}**로 늘었어요.")
    if pos["stage"] not in ("season", "holiday", "growing"):
        lines.append(
            {
                "up": "- 석 달 전보다는 다시 오르고 있어요.",
                "down": "- 최근 석 달 사이에도 줄었어요.",
                "flat": "- 석 달 전과는 비슷해요.",
            }[pos["trend"]]
        )
    if pos["stage"] in ("over", "cooling", "low") and pos["before"]:
        if pos["before"] >= 1.5:
            lines.append(f"- 유행하기 전과 견주면 **약 {_times(pos['before'])}** 수준이에요.")
        elif pos["before"] <= 0.8:
            lines.append("- 유행하기 전보다도 낮아요.")
    if line := teen_line(pos):
        lines.append(line)
    if line := shop_line(pos.get("shop")):
        lines.append(line)
    return "\n".join(lines)


_TEEN_WORD = {"rising": "오르는 중", "peak": "한창때", "growing": "작년보다 느는 중", "turned": "최근 꺾임",
              "cooling": "내려가는 중", "over": "지난 편", "low": "낮은 채 이어짐"}


def teen_line(pos: dict) -> str | None:
    """2026-12-18 사용자 결정 3번: 10대 검색이 전체와 다르게 움직이면 한 줄 — 디저트 유행은 10대가 먼저 오르고 먼저 꺼지는 일이 많다."""
    t = pos.get("teen")
    if not t or t["stage"] == pos["stage"] or t["stage"] not in _TEEN_WORD:
        return None
    return f"- 10대(네이버 계정 나이 기준) 검색만 보면 **{_TEEN_WORD[t['stage']]}**이에요 — 전체와 흐름이 달라요."


def shop_line(shop: dict | None) -> str | None:
    """2026-12-18 사용자 결정 4번: 온라인 장보기 검색 순위 — 이름만 찾는지, 사려고 찾는지."""
    if not shop:
        return None
    if shop["rank"] is None:
        return "- 온라인 장보기 검색 순위(식품 500위)에는 최근 2주 동안 없어요 — 사려고 찾는 사람은 많지 않아 보여요."
    move = {"up": "오르는 중", "down": "내려가는 중", "flat": "비슷", "none": ""}[shop["direction"]]
    return f"- 온라인 장보기 검색 순위는 최근 2주 가장 좋을 때 **{shop['rank']}위**" + (f"이고 {move}이에요." if move else "예요.")


SHORT = {
    "over": "유행이 지난 편이에요",
    "cooling": "한창때를 지나 내려가는 중이에요",
    "low": "한창때보다 낮은 채로 이어지고 있어요",
    "rising": "오르는 중이에요",
    "peak": "한창때에 가까워요",
    "turned": "얼마 전 정점을 찍고 꺾였어요",
}


def line_md(row: dict, pos: dict | None) -> str | None:
    """상품 답 앞에 붙이는 위치 한 줄 — 유행한 적이 있는 식품이고 자료가 있을 때만 (제철·명절·꾸준한 식품은 붙이지 않음)."""
    if not pos or pos["stage"] not in SHORT:
        return None
    until = f"{int(pos['until'][5:7])}/{int(pos['until'][8:10])}"
    name = row["name"]
    return (
        f"**{name}** 검색 관심은 {SHORT[pos['stage']]} — {str(pos['since']) + '년 이후' if pos.get('since') else '최근 5년'} 중 가장 높던 때의 {_pct(pos['pct'])} "
        f"(네이버 데이터랩 {until}까지, 판매량 아님)."
    )


def queue_md(row: dict, pos: dict | None) -> str:
    out = "**줄 설 만한지** — 매장 줄이나 대기 시간은 저희가 받는 자료가 없어 모르겠어요."
    if pos and pos["stage"] in ("over", "cooling", "low"):
        out += " 다만 관심이 한창때보다 크게 줄어서, 유행을 놓칠까 봐 서두르실 때는 아니에요. 맛이 궁금하시면 그때 드셔도 돼요."
    elif pos and pos["stage"] in ("peak", "rising"):
        out += " 관심이 높은 때라 붐빌 수 있으니, 가시기 전에 매장에 확인해 보세요."
    return out


def fit_md(row: dict) -> str | None:
    if not row.get("fit"):
        return None
    what = (
        f"{row['name']}{'은' if _bat(row['name']) else '는'} {row['what']}이에요."
        if _bat(row["what"])
        else (f"{row['name']}{'은' if _bat(row['name']) else '는'} {row['what']}예요.")
    )
    return f"{what}\n\n- **드셔 볼 만한 분** — {row['fit']}\n- **넘기셔도 되는 분** — {row['skip']}"


def next_md(row: dict, rows: list[dict]) -> str | None:
    """13~18세 검색 관심이 물어본 식품보다 많은 간식."""
    top = [r for r in rows if r["times"] >= 1.2][:SHOW_NEXT]
    if not top:
        return None
    name = row["name"]
    lines = [f"**대신 무엇을 찾나** — 13~18세가 최근 4주 동안 **{name}**보다 많이 검색한 간식이에요.", ""]
    for i, r in enumerate(top, 1):
        mark = " · 최근 크게 늘었어요" if r["trend"] == "up" else " · 줄어드는 중이에요" if r["trend"] == "down" else ""
        lines.append(f"{i}. **{r['name']}** — {name}의 약 {_times(r['times'])}{mark}")
    return "\n".join(lines)


def note_md(pos: dict | None, n_cand: int | None) -> str | None:
    if pos is None and not n_cand:
        return None
    until = f"{int(pos['until'][5:7])}/{int(pos['until'][8:10])}까지" if pos else "지난주까지"
    out = f"네이버 데이터랩 검색어 트렌드({until}) 기준이에요. 검색한 정도일 뿐 판매량이나 매장 수가 아니고, 익숙해진 음식은 먹어도 검색은 덜 할 수 있어요."
    if n_cand:
        out += f" 대신 찾는 간식은 저희가 지켜보는 {n_cand}가지 안에서 견줬고, 나이는 네이버 계정 기준이에요."
    return out
