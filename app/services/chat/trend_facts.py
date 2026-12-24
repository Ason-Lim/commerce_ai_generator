"""트렌드 근거 한 곳 (2026-12-21 사용자 시험 '홍화씨오일이 뜨는 이유').

무엇이 잘못됐나: '홍화씨 오일 뜨는 이유'에는 '근거가 없다'고 하고, 바로 뒤 '홍화씨오일'에는 '검색이 약 10.7배'라고 했다 —
이유를 답하는 길은 홈 카테고리 순위만, 상품을 찾는 길은 급상승 리포트만 봤고, 띄어 쓴 이름은 앞 낱말만 읽었다.

- 이름: 띄어쓰기만 다른 이름은 같은 식품이다. 긴 이름을 먼저 맞춘다. 원료('홍화씨')와 가공품('홍화씨오일')은 합치지 않는다.
- 근거: 급상승 리포트(네이버 데이터랩) · 홈 카테고리 순위 · 출처가 확인된 보도·방송(cause_say)을 함께 읽는다.
  한 자료에 없다는 말은 그 자료에만 한정한다.
- 늘었다는 사실과 왜 늘었는지는 나눠 말한다. 효능·유행 이유를 지어내지 않는다.
- 숫자에는 지표 이름·언제까지의 자료인지·출처를 붙인다. '평소'를 어떻게 셈하는지는 말하지 않는다 (2026-12-16 사용자 결정).
AI 호출 없음.
"""

from __future__ import annotations

import datetime as dt
import re

KST = dt.timezone(dt.timedelta(hours=9))
STALE_DAYS = 3
SOURCE = "네이버 데이터랩"
# 같은 물건을 부르는 다른 이름 — 사람이 확인한 것만 (통계는 오른쪽 검색어의 것이라고 밝힌다)
ALIASES = {"홍화씨유": "홍화씨오일", "홍화씨기름": "홍화씨오일"}
# 원료 이름 뒤에 붙어 다른 식품이 되는 말
FORMS = frozenset("오일 기름 유 가루 분말 즙 차 환 청 엑기스 식초 주스 말랭이 캔디 젤리 초콜릿 쿠키".split())
_JOSA = re.compile(r"(?:이랑|하고|에서|이|가|은|는|을|를|도|만|의|랑)$")


def flat(name: str | None) -> str:
    return re.sub(r"\s+", "", name or "").lower()


def names(report: dict | None, part: dict | None) -> dict[str, str]:
    """{띄어쓰기 없는 이름: 자료에 적힌 이름} — 급상승 리포트와 홈 카테고리 순위에 있는 식품."""
    out: dict[str, str] = {}
    for it in (report or {}).get("items") or []:
        if it.get("keyword") and it.get("status") in ("surging", "new"):
            out.setdefault(flat(it["keyword"]), it["keyword"])
    for tab in (part or {}).get("tabs") or []:
        for r in tab.get("items") or []:
            if r.get("keyword"):
                out.setdefault(flat(r["keyword"]), r["keyword"])
    return {k: v for k, v in out.items() if len(k) >= 2}


def match(text: str, known: dict[str, str]) -> str | None:
    """문장에 있는 식품 이름 — 낱말 경계에서 시작해 조사까지만 남을 때, 가장 긴 것 ('홍화씨 오일이' → 홍화씨오일)."""
    words = re.findall(r"[가-힣A-Za-z0-9]+", text or "")
    best = ""
    for i in range(len(words)):
        for j in range(i + 1, min(i + 4, len(words)) + 1):
            whole = flat("".join(words[i:j]))
            for w in (whole, _JOSA.sub("", whole)):
                if (w in known or w in ALIASES) and len(w) > len(best):
                    best = w
    return (known.get(best) or best) if best else None


def surge_item(name: str | None, report: dict | None) -> dict | None:
    """급상승 리포트의 그 식품 — 띄어쓰기는 무시하고, 원료와 가공품은 따로."""
    k = flat(name)
    if not k:
        return None
    return next(
        (
            it
            for it in (report or {}).get("items") or []
            if flat(it.get("keyword")) == k and it.get("status") in ("surging", "new")
        ),
        None,
    )


def times(item: dict | None) -> str | None:
    r = (item or {}).get("ratio_recent") if (item or {}).get("status") == "surging" else None
    return f"{r:.1f}".rstrip("0").rstrip(".") if r else None


def read(kw: str, report: dict | None, part: dict | None = None) -> dict:
    """한 식품의 확인된 자료 — 모든 길이 이것 하나를 본다."""
    from app.services.chat import cat_talk, cause_say

    part = cat_talk._part() if part is None else part
    known = names(report, part)
    key = flat(kw)
    alias = ALIASES.get(key) if key not in known else None
    name = known.get(flat(alias or kw)) or alias or kw
    near = next((v for k, v in known.items() if k.startswith(key) and k[len(key) :] in FORMS), None)
    return {
        "kw": name,
        "asked": kw if alias else None,
        "item": surge_item(name, report),
        "until": (report or {}).get("data_until"),
        "report": bool(report),
        "rank": cat_talk._find(part, name),
        "rank_date": part.get("rank_date"),
        "near": near,
        "src": cause_say.md(name, cause_say.sources(name)),
    }


def _day(day: str | None) -> str:
    m = re.match(r"\d{4}-(\d{2})-(\d{2})", day or "")
    return f"{int(m[1])}월 {int(m[2])}일" if m else ""


def growth(f: dict) -> str | None:
    """늘었다는 사실 한 줄 — 지표·배수·언제까지·출처. 날짜를 모르면 숫자를 말하지 않는다."""
    if not f["item"] or not _day(f["until"]):
        return None
    old = (dt.datetime.now(KST).date() - dt.date.fromisoformat(f["until"][:10])).days > STALE_DAYS
    basis = f"{_day(f['until'])}까지의 자료 · {SOURCE}" + (" · 그 뒤로 갱신되지 않았어요" if old else "")
    if n := times(f["item"]):
        return f"**{f['kw']}** 네이버 검색량이 평소의 **약 {n}배**로 늘었어요 ({basis})."
    if f["item"].get("status") == "new":
        return f"**{f['kw']}**{_eun(f['kw'])} 최근 네이버에서 새로 검색되기 시작했어요 ({basis})."
    return None


def _eun(w: str) -> str:
    from app.services.chat import cat_talk

    return cat_talk._eun(w)


def rank_line(f: dict) -> str | None:
    from app.services.chat import cat_talk

    if not (r := f["rank"]):
        return None
    basis = f"네이버 식품 검색어 순위({f['rank_date']}, 하루 한 번)" if f["rank_date"] else "네이버 식품 검색어 순위"
    return f"{basis}에서 **{f['kw']}**{_eun(f['kw'])} 지금 **{r['rank']}위**예요 ({cat_talk._change(r)})."


NO_RANK = "저희 홈 카테고리 순위 목록에는 없어요 — 그 목록에 없다는 뜻이고, 검색이 늘지 않았다는 뜻은 아니에요."
# 2026-12-22 사용자 결정: 확인되지 않은 계기는 솔직하게 '찾지 못했다'고 — 짐작한 원인(AI 추정)은 손님에게 말하지 않는다
NO_CAUSE = "최근 검색이 늘어난 건 맞지만, **왜 늘었는지** 확인된 보도나 방송은 아직 찾지 못했어요. 원인을 짐작해서 말하지 않을게요."
NO_CAUSE_RANK = "**왜 순위가 올랐는지** 확인된 보도나 방송은 아직 찾지 못했어요. 원인을 짐작해서 말하지 않을게요."
# 2026-12-24 사용자 결정: 계절·명절 수요는 '추정'이라고 밝히고 말한다 (행사 달력 + 함께 늘어난 식품 — 방송·연예인 이야기는 아님)
GUESS_HEAD = "**왜 늘었는지** 확인된 보도나 방송은 아직 찾지 못했어요."
OFFER = "대신 어떤 식품인지, 어떻게 먹는지 알려 드릴까요?"
OFFER_CHIP = "어떤 식품인지 알려줘"
LIMIT = "검색 관심이 높다는 뜻이지, 많이 팔렸다는 뜻은 아니에요."


def guess_line(f: dict | None) -> str | None:
    """'**추정**: 크리스마스를 앞두고 …' — 확인된 계기가 없을 때만."""
    s = ((f or {}).get("item") or {}).get("season") if f and not f.get("src") else None
    if not s:
        return None
    near = f" 같은 때 {', '.join(s['with'])} 검색도 함께 늘었어요." if s.get("with") else ""
    return f"**추정**: {s['text']}.{near} 확인된 이유는 아니에요."


def why_md(f: dict) -> str:
    """'왜 떴어?' — 확인된 증가 → 순위 → 이유(출처가 있을 때만) → 숫자의 뜻."""
    up, rank = growth(f), rank_line(f)
    out = []
    if f["asked"]:
        out.append(f"'{f['asked']}'와 같은 기름을 부르는 이름인 **{f['kw']}** 검색어로 확인했어요.")
    if not up and not rank:
        where = "검색 급상승 목록과 홈 카테고리 순위" if f["report"] else "홈 카테고리 순위"
        head = f"**{f['kw']}**{_eun(f['kw'])} 지금 저희 {where}에서 찾지 못했어요."
        out.append(head + ("" if f["src"] else " 그래서 검색이 늘었는지도, 왜 늘었는지도 아직 확인하지 못했어요."))
        if f["src"]:
            out.append(f["src"])
        if f["near"]:
            out.append(
                f"이름이 비슷한 **{f['near']}**{_eun(f['near'])} 따로 집계된 자료가 있어요. 다른 식품이라 숫자를 합치지 않았어요."
            )
        return "\n\n".join(out)
    if up:
        out.append(up)
    if rank:
        out.append(rank)
    elif f["rank_date"]:
        out.append(NO_RANK)
    guess = guess_line(f)
    if guess:
        out.append(f"{GUESS_HEAD}\n\n{guess}")
    else:
        out.append(f["src"] or (NO_CAUSE if up else NO_CAUSE_RANK))
    out += [LIMIT] + ([] if f["src"] else [OFFER])
    return "\n\n".join(out)


def why_chips(f: dict) -> list[str]:
    """상품은 버튼으로만 — 누르기 전에는 찾지 않는다."""
    if f["near"] and not growth(f):
        return [f"{f['near']} 얘기야", f"{f['kw']} 제품도 볼래"]
    offer = [OFFER_CHIP] if not f["src"] and (growth(f) or f["rank"]) else []      # 2026-12-22 OFFER 의 버튼
    return offer + [f"{f['kw']} 제품도 볼래"]
