"""사이트 트렌드 글 보고서형 — 규칙 판 report v1.0 (2026-11-21, 채택 2026-11-20 23:41).

순서: 고지 → 제목(변화 중심) → 게시일·데이터 기준일 → 요약 3줄(무엇이·얼마나·왜)
      → ① 데이터(관심 변화 → 확인된 관련 행사·보도 → 가능한 해석 → 확인되지 않은 부분)
      → ② 이번에 볼 기준(2~3줄, 키워드 사실 1줄 이상) → ③ 상품 표 + 결제 전 확인 1줄 + 가격 참고 1줄
      → ④ 레시피(있을 때만) → 확인한 곳(+ 직접 사용 아님 1줄)
규칙 (설계 문서 claude/trend_post_format_feedback_2026-11-20.md §2)
* 원인이 확인되지 않았으면 억지로 채우지 않는다. 제목은 변화 중심 — '왜 뜨는지'는 출처 있는 행사·보도가 있을 때만.
* AI 가 블로그 제목으로 짐작한 계기는 '가능한 해석'에만, 추정이라고 밝혀서.
* 일반 문장('가격은 바뀔 수 있어요')은 가격 참고 한 곳에만. '구매 전에 알아 둘 것'은 키워드 고유 제약이 있을 때만.
* 블로그는 지금 형식(프레임 0.4) 그대로 — 이 모듈은 사이트 글만.
* 보류 결론·광고 고지·가격 규칙·사용 후기 표현 금지 검사는 다른 형식과 공통 (policy).
"""
from __future__ import annotations

import os

from app.services.trend_posts import frame
from app.services.trend_posts.model import Post, PostProduct, kind_products

FORMAT = "report"
RULES_VERSION = "report v1.1"

TITLE_CHANGE = ["요즘 검색이 늘어난 {k} — 무엇이 달라졌나", "{k} 검색이 늘었어요 — 데이터로 본 변화와 고를 때 볼 것"]
TITLE_CAUSE = ["{k} 검색이 늘어난 이유와 고를 때 볼 것", "{k} 검색이 늘어난 이유 — 확인된 소식과 고르는 기준"]  # 출처 있는 행사·보도가 있을 때만
TITLE_HOLD = ["요즘 검색이 늘어난 {k} — 지금 꼭 사야 할까", "{k} 검색이 늘었어요 — 사기 전에 필요한지부터"]
# 2026-11-30 글 틀(templates.choose)마다 제목을 다르게 — 전에는 보고서형이 틀과 상관없이 위 두 제목만 써서
# 모든 글이 '검색이 늘었어요 —' 로 같았다. 변화 중심(원인 단정 없음)은 그대로 지킨다: '왜·이유'는 TITLE_CAUSE 에만.
TITLES_BY_TEMPLATE = {
    "01": ["{k} 찾는 사람이 늘었어요 — 처음 산다면 확인할 것", "관심 커진 {k}, 처음 고를 때 정할 세 가지"],
    "03": ["요즘 많이 찾는 {k}, 얼마나 사야 할까 — 양 정하는 기준", "{k} 관심 증가, 큰 구성이 늘 나을까"],
    "05": ["{k} 찾는 사람이 늘었어요 — 받을 날짜부터 확인하세요", "관심 커진 {k}, 쓰는 날에 맞춰 받으려면"],
    "06": ["요즘 많이 찾는 {k}, 두 상품 나란히 비교", "{k} 관심 증가 — 같은 기준으로 놓고 비교하면"],
    "14": ["{k} 관심이 커졌어요 — 선물로 고를 때 볼 것", "요즘 많이 찾는 {k}, 받는 분 기준으로 고르는 법"],
    "26": ["요즘 많이 찾는 {k}, {r} 만들 때 필요한 재료부터", "{k} 관심 증가 — {r}에 쓸 때 고르는 법"],
    "28": ["{k} 관심이 커졌어요 — {h_or_k} 준비 일정과 고르는 기준", "요즘 많이 찾는 {k}, {h_or_k} 준비는 언제부터"],
    "32": ["요즘 많이 찾는 {k}, 사기 전에 확인할 것", "화제인 {k} — 데이터로 본 변화와 나에게 필요한지"],
}
TITLES_GIFT_WORD = ["{k} 관심이 커졌어요 — 고르기 전에 확인할 것", "요즘 많이 찾는 {k}, 받는 분 기준으로 고르는 법"]
TITLES_HOLD_BY_TEMPLATE = {
    "20": ["{k}, 지금 꼭 사야 할까 — 데이터로 본 변화", "관심 커진 {k}, 사기 전에 필요한지부터"],
    "32": ["화제인 {k}, 나에게도 필요한지부터", "요즘 많이 찾는 {k} — 유행만 보고 사야 할까"],
}

NO_CAUSE = "왜 늘었는지는 아직 확인되지 않았어요."
UNKNOWN_GUESS = "위 해석은 블로그 제목을 바탕으로 한 추정이라, 실제 원인인지는 확인되지 않았어요."
UNKNOWN_EVENTS = "출처로 확인한 관련 행사·보도는 아직 찾지 못했어요."
UNKNOWN_SALES = "검색이 늘었다고 해서 많이 팔렸거나 품질이 좋다는 뜻은 아니에요."
MULTIPLIER_NOTE = "배수는 그 단어의 평소 검색량과 비교한 값이고, 다른 단어와 검색량 크기를 비교한 값은 아니에요."
# 2026-12-01 글 유형 (claude/trend_post_types_design_2026-12-01.md 4단계) — 근거에 맞는 것 중 위에서부터, 최근 게시 2편과 다른 것 먼저
POST_TYPES = {"cause": "원인 탐색형", "compare": "상품 비교형", "choose": "선택 도움형", "contrast": "신호 대조형",
              "scope": "확인 범위형", "change": "관심 변화형",
              # 2026-12-03 구매 상황 유형 (purchase.py, claude/trend_post_purchase_types_2026-12-03.md)
              "size": "소량·대용량 판단형", "gift": "선물 맞춤형", "scene": "먹는 장면형"}
# 2026-12-08 사용자 결정(머랭롤): 새 유형을 만들지 않고 기존 유형에 '전개 방식'을 붙인다 — 관리자 화면 '선택 도움형 · 구분 안내'
TYPE_MODES = {"distinguish": "구분 안내", "purpose": "용도 선택", "options": "고를 축"}


def type_label(post_type: str | None, mode: str | None = None) -> str:
    base = POST_TYPES.get(post_type or "", post_type or "")
    return f"{base} · {TYPE_MODES[mode]}" if mode in TYPE_MODES and base else base


def _alts(products) -> list:
    from app.services.trend_posts.draft import ALT_KIND

    return [p for p in products if (p.pairing or "").startswith(ALT_KIND)]


def type_mode(post_type: str | None, products) -> str | None:
    """선택 도움형의 전개 방식 — 종류 혼동(다른 종류 묶음)이 있으면 구분 안내, 아니면 고를 축."""
    if post_type != "choose":
        return None
    return "distinguish" if _alts(products) else "options"


# 2026-12-03 외부 검토: 고객의 구매 질문에 답하는 유형이 먼저, 트렌드 관점 유형은 뒤 (근거가 있는 것만 후보)
BUY_TYPES = ("compare", "size", "choose", "gift", "scene")
TREND_TYPES = ("cause", "contrast", "scope", "change")
RECENT_AVOID = 2
TITLES_TYPE = {
    "choose": ["{k}, {opts} 중 무엇을 볼까", "{k} 고르기 전에 {axes}부터 나눠 보기"],
    "contrast": ["{k} 검색은 크게 늘었는데, 식품 순위는 내려갔어요", "{k}, 검색과 식품 순위가 다르게 움직였어요"],
    "scope": ["{k} 검색 약 {r}배, 지금 확인되는 것들", "{k} 관심이 늘었어요 — 지금 데이터로 알 수 있는 것"],
}
HEADS = {"change": "관심 변화", "events": "확인된 관련 행사·보도", "reading": "가능한 해석", "unknown": "확인되지 않은 부분"}


def default_format() -> str:
    """**새 초안**의 기본 형식 (기본 report). .env TREND_POST_FORMAT=frame04 면 새 초안만 프레임 0.4 로 만든다.
    이미 만든 글은 저장된 Post.format 대로 그리므로 이 값을 바꿔도 바뀌지 않는다 — 전체 되돌리기가 아님
    (보고서형으로 게시된 글을 되돌리려면 그 글을 내리고 새로 만든다)."""
    return "frame04" if (os.environ.get("TREND_POST_FORMAT") or "").strip().lower() == "frame04" else FORMAT


def _md(day: str | None) -> str:
    return f"{int(day[5:7])}월 {int(day[8:10])}일" if day and len(day) >= 10 else ""


def _cause(item: dict) -> str | None:
    from app.services.trends.surge import _public
    c = item.get("cause")
    if c and c.get("kind") != "불명" and _public(c) and (c.get("cause") or "").strip():
        got = frame.soften_guess(c["cause"])          # 2026-12-01: 판매 단정 빼고 '후기'→'블로그 글'
        return got.rstrip(".") if got else None
    return None


def post_cross(item: dict) -> dict | None:
    """2026-12-01 '함께 움직인 신호'를 글의 다른 문장과 같은 기준으로 — 식품 순위는 순위 문장과 같은 rank_direction,
    블로그·순위 자료가 없으면 None(판단할 자료 부족). 급상승 화면의 교차 확인 값은 그대로 둔다."""
    cross = item.get("cross") or {}
    parts = dict(cross.get("parts") or {})
    if not parts:
        return None
    rank = item.get("rank_trend") or {}
    if "식품 순위 상승" in parts:
        if rank.get("status") == "ok" and rank.get("first") and rank.get("last"):
            parts["식품 순위 상승"] = frame.rank_direction(rank["first"]["rank"], rank["last"]["rank"]) == "up"
        else:
            parts["식품 순위 상승"] = None
    if "블로그 글 증가" in parts and (item.get("blog") or {}).get("status") != "ok":
        parts["블로그 글 증가"] = None
    return {"parts": parts}


def events_of(item: dict) -> list[str]:
    """출처가 붙은 관련 행사·보도만 — item['events'] = [{label, url, date?}] (지금은 수집기가 없어 운영자가 채운다)."""
    out = []
    for e in item.get("events") or []:
        label, url = (e.get("label") or "").strip(), (e.get("url") or "").strip()
        if label and url.startswith(("http://", "https://")):
            out.append((f"{_md(e.get('date'))} " if e.get("date") else "") + f"{label} (출처: {url})")
    return out


def change_lines(item: dict, data_until: str | None) -> list[str]:
    kw = item["keyword"]
    until = f"{_md(data_until)}까지 " if data_until else ""
    out = []
    if item.get("status") == "surging" and item.get("ratio_recent"):
        out.append(f"{until}최근 3일 네이버 검색량이 평소(약 한 달 전)의 약 {item['ratio_recent']:.1f}배예요.")
    else:
        out.append(f"'{kw}'{frame._j(kw, '은', '는')} 한 달 전에는 거의 검색되지 않다가 최근 검색되기 시작했어요.")
    if item.get("onset"):
        out.append(f"검색이 늘기 시작한 때는 {_md(item['onset'])} 무렵이에요.")
    rank = item.get("rank_trend") or {}
    if rank.get("status") == "ok" and rank.get("first") and rank.get("last"):
        out.append(frame.rank_sentence(_md(rank['first']['date']), rank['first']['rank'],
                                          _md(rank['last']['date']), rank['last']['rank']))
    blog = item.get("blog") or {}
    if blog.get("status") == "ok" and blog.get("last7"):
        clue = frame.clue_phrase(blog.get("clues"))
        out.append(f"최근 7일 이 단어가 들어간 블로그 글이 {blog['last7']}건 있었어요"
                   + (f" (그중 {clue})." if clue else "."))
    sig = frame.signals_line(post_cross(item))
    if sig:
        out.append(sig.rstrip(".") + ".")
    return out


def reading_lines(item: dict) -> list[str]:
    c = _cause(item)
    return [f"블로그 제목으로 본 추정(AI): {c}."] if c else []


def unknown_lines(item: dict, events: list[str], reading: list[str]) -> list[str]:
    out = []
    if not reading and not events:
        out.append(NO_CAUSE)
    elif reading and not events:
        out.append(UNKNOWN_GUESS)
    if not events:
        out.append(UNKNOWN_EVENTS)
    out.append(UNKNOWN_SALES)
    if item.get("status") == "surging" and item.get("ratio_recent"):
        out.append(MULTIPLIER_NOTE)
    return out


def summary_lines(item: dict, data_until: str | None, events: list[str], reading: list[str],
                  post_type: str | None = None) -> list[str]:
    """요약 3줄 — 무엇이 · 얼마나 · 왜 (원인 미확인이면 그렇게)."""
    kw = item["keyword"]
    what = (f"'{kw}' 네이버 검색이 {_md(item['onset'])} 무렵부터 늘었어요." if item.get("onset")
            else f"'{kw}' 네이버 검색이 최근 늘었어요.")
    if item.get("status") == "surging" and item.get("ratio_recent"):
        much = f"최근 3일 검색량은 평소(약 한 달 전)의 약 {item['ratio_recent']:.1f}배예요."
        rank = item.get("rank_trend") or {}
        if post_type == "contrast" and rank.get("first") and rank.get("last"):   # 2026-12-01 신호 대조형: 두 신호를 한 줄에
            much = (f"최근 3일 검색량은 평소의 약 {item['ratio_recent']:.1f}배인데, 네이버 식품 검색어 순위는 "
                    f"{_md(rank['first']['date'])} {rank['first']['rank']}위에서 {_md(rank['last']['date'])} "
                    f"{rank['last']['rank']}위로 내려갔어요.")
    else:
        much = "한 달 전에는 거의 검색되지 않던 단어예요."
    if events:
        # 2026-12-03 사용자: 요약 셋째 줄이 '확인됐어요'만으로는 무엇인지 몰라 — 첫 출처의 한 줄을 그대로 (출처 주소는 데이터 절에)
        first = events[0].split(" (출처: ")[0].strip()
        why = f"{first} — 출처는 아래 데이터 절에 적었어요." if first else "관련 행사·보도가 출처로 확인됐어요 — 아래 데이터 절에 적었어요."
    elif reading:
        why = "원인은 아직 확인되지 않았어요 — 블로그 제목으로 본 추정은 아래 데이터 절에 적었어요."
    else:
        why = NO_CAUSE
    return [what, much, why]


def trend_types(item: dict, events: list[str], reading: list[str]) -> list[str]:
    """트렌드 관점 — 원인 탐색(출처 있는 행사·보도) · 신호 대조 · 확인 범위 · 관심 변화(늘 마지막)."""
    out = ["cause"] if events else []
    rank = item.get("rank_trend") or {}
    if (item.get("status") == "surging" and rank.get("status") == "ok" and rank.get("first") and rank.get("last")
            and frame.rank_direction(rank["first"]["rank"], rank["last"]["rank"]) == "down"):
        out.append("contrast")
    blog = item.get("blog") or {}
    if not events and not reading and (blog.get("status") != "ok" or (blog.get("last7") or 0) < 3):
        out.append("scope")
    return out + ["change"]


def trend_angle(item: dict, events: list[str], reading: list[str]) -> str:
    return trend_types(item, events, reading)[0]


def qualifying_types(item: dict, products: list[PostProduct], events: list[str], reading: list[str],
                     recipe=None) -> list[str]:
    """근거에 맞는 글 유형 — 우선순위 순. 출처 있는 행사·보도가 있으면 원인 탐색형이 맨 앞, 그다음 2026-12-03
    구매 질문 유형(비교·소량대용량·선택·선물·먹는 장면), 트렌드 관점 유형(대조·확인 범위·관심 변화)은 뒤 — 관심 변화형은 늘 마지막."""
    from app.services.trend_posts import buying, purchase, templates

    # 2026-12-08 사용자 결정: 선택 도움형 조건을 넓힌다 — 종류·형태를 구분할 필요가 있으면(머랭롤 ↔ 머랭쿠키, 근거: 상품명)
    #   구분 안내로. 다른 종류는 비교·고를 축 계산에서 뺀다 (같은 종류끼리만)
    alts = _alts(products)
    products = kind_products(products)
    titles = [p.title for p in products]
    # 출처로 확인된 행사·보도가 있으면 원인 탐색형이 먼저 (드물고 확인된 소식 — 12-01 결정 유지). 그 밖엔 구매 질문 유형이 먼저.
    out = ["cause"] if events else []
    if alts:
        out.append("choose")
    got = buying.kind_of(item.get("keyword") or "", titles)
    pair = templates.compare_pair([{"title": p.title, "rocket": p.rocket} for p in products])
    if pair and sum(1 for t in titles if frame.grams_total(t)) >= 2 and \
            (not got or buying.same_choices(got["kind"], titles[pair[0]], titles[pair[1]])):
        out.append("compare")
    buy = purchase.qualifying(item.get("keyword") or "", products, recipe)
    if "size" in buy:
        out.append("size")
    if got and buying.has_choices(got["kind"], titles) and "choose" not in out:
        out.append("choose")
    out += [t for t in ("gift", "scene") if t in buy]
    return out + [t for t in trend_types(item, events, reading) if t not in out]


def pick_type(qualifying: list[str], recent: list[str] | None = None) -> str:
    """맞는 유형 중 최근 게시 RECENT_AVOID 편과 다른 것 먼저 (모두 겹치면 첫 번째)."""
    avoid = set((recent or [])[:RECENT_AVOID])
    return next((t for t in qualifying if t not in avoid), qualifying[0])


def _ratio_of(lines: list[str]) -> str | None:
    import re

    m = next((re.search(r"약 (\d+(?:\.\d)?)배", x) for x in lines if "배" in x), None)
    return m.group(1) if m else None


def type_title(post_type: str | None, topic: str, products: list[PostProduct], ratio: str | None,
               recipe=None) -> str | None:
    """유형별 제목 (선택 도움·신호 대조·확인 범위 · 2026-12-03 소량대용량·선물·먹는 장면). 그 밖 유형은 None → 글 틀 제목."""
    from app.services.trend_posts import buying, purchase

    if post_type in purchase.TYPES:
        return purchase.title(post_type, topic, recipe)
    bank = TITLES_TYPE.get(post_type or "")
    if not bank:
        return None
    if post_type == "choose" and (alts := _alts(products)):
        # 2026-12-08 구분 안내: '머랭롤 찾고 있다면, 머랭쿠키와 먼저 구분해 보세요' ('이유·왜' 제목은 쓰지 않음)
        from app.services.chat.explain import wa

        other = alts[0].pairing.split("—", 1)[-1].strip()
        bank = [f"{topic} 찾고 있다면, {other}{wa(other)} 먼저 구분해 보세요", f"{topic}{wa(topic)} {other}, 사기 전에 종류부터 구분하기"]
        return frame.pick(bank, topic, "rtype")
    if post_type == "choose":
        titles = [p.title for p in kind_products(products)]
        got = buying.kind_of(topic, titles)
        phr = buying.choice_phrase(got["kind"], titles) if got else None
        if not phr:
            return None
        return frame.pick(bank, topic, "rtype").format(k=topic, opts=phr[0], axes=phr[1])
    if post_type == "scope":
        return (bank[0] if ratio else bank[1]).format(k=topic, r=ratio)
    return frame.pick(bank, topic, "rtype").format(k=topic)


def title(topic: str, *, hold: bool, has_events: bool, template: str | None = None, kind: str = "general",
          recipe=None, post_type: str | None = None, products: list[PostProduct] = (), ratio: str | None = None) -> str:
    """제목 — 출처 있는 행사·보도가 있으면 원인 제목, 2026-12-01 유형 제목(선택 도움·신호 대조·확인 범위),
    그 밖엔 글 틀(template)별 변화 중심 제목. 틀을 모르면(옛 글) 예전 공통 제목으로."""
    from app.services.trend_posts import templates
    if not hold:
        t = type_title(post_type, topic, list(products), ratio, recipe)
        # 2026-12-03: 구매 질문 유형이 글의 중심이면 출처 있는 행사가 있어도 그 제목 (행사는 데이터 절에)
        if t and (not has_events or post_type in BUY_TYPES):
            return t
        if post_type == "compare":
            return frame.pick(TITLES_BY_TEMPLATE["06"], topic, "rtb06").format(k=topic)
    if hold:
        bank = TITLES_HOLD_BY_TEMPLATE.get(template or "") or TITLE_HOLD
    elif has_events:
        bank = TITLE_CAUSE
    elif template == "14" and any(w in topic for w in templates.GIFT_WORDS):
        bank = TITLES_GIFT_WORD
    else:
        bank = TITLES_BY_TEMPLATE.get(template or "") or TITLE_CHANGE
    t = frame.pick(bank, topic, "rt" + ("h" if hold else "b") + (template or ""))
    r = getattr(recipe, "name", None) or topic
    h_or_k = frame.HOLIDAY_NAME.get(kind) or {"family_month": "가정의 달", "event": "행사",
                                              "anniversary": "기념일", "birthday": "생일"}.get(kind, topic)
    out = t.format(k=topic, r=r, h_or_k=h_or_k)
    return out.replace(f"{topic} 준비, {topic} ", f"{topic} 준비, ").replace(f"{topic} — {topic} 준비", f"{topic} — 준비")


def amount_fact(products: list[PostProduct]) -> str | None:
    """2026-12-07 (해각포·GPT 검토): '1팩·12g'처럼 서로 다른 상품의 표기를 한데 묶으면 한 상품의 구성처럼 읽혔다 —
    몇 개 상품에 양이 적혀 있었는지와 함께. 대부분 표기가 없으면 '양부터 확인'으로."""
    seen: list[str] = []
    marked = 0
    for p in products:
        got = frame.amounts(p.title)
        marked += bool(got)
        for a in got:
            if a not in seen:
                seen.append(a)
    if not seen:
        return None
    n = len(products)
    if marked * 2 < n:
        return (f"이번에 찾은 상품 {n}개 중 {marked}개만 상품명에 양({'·'.join(seen[:4])})이 적혀 있어요 — "
                "나머지는 판매 페이지에서 실제 중량부터 확인하세요.")
    return f"상품명에 적힌 양: {'·'.join(seen[:4])} (상품마다 달라요 — 같은 단위로 맞춰 비교하세요)."


def look_for(topic: str, kind: str, products: list[PostProduct]) -> list[str]:
    """② 이번에 볼 기준 — 키워드 유형별 기준 2줄 + 이번 상품의 구성(키워드 사실). 상품이 없으면 기준 3줄.
    2026-12-01: 품목 사전(data/buying_criteria.csv)에 있는 품목은 품목 기준 3줄 + 상품명에 적힌 선택지(밀원·용기…) 한 줄."""
    from app.services.trend_posts import buying

    titles = [p.title for p in products]
    got = buying.kind_of(topic, titles)
    if got and got["criteria"]:
        fact = buying.facts_line(got["kind"], titles) or amount_fact(products)
        return got["criteria"][:3] + ([fact] if fact else [])
    crit = frame.criteria(topic, "site", kind)
    fact = amount_fact(products)
    return (crit[:2] + [fact]) if fact else crit[:3]


def own_constraints(topic: str, kind: str) -> list[str]:
    """키워드 고유 제약만 — 공통 문장(가격 바뀜·교환반품)은 가격 참고 한 곳·판매처 안내에 맡긴다."""
    common = set(frame.CONSTRAINTS_COMMON["site"])
    return [c for c in frame.constraints(topic, "site", kind) if c not in common]


def fields(item: dict, data_until: str | None, products: list[PostProduct], kind: str, *, hold: bool = False,
           template: str | None = None, recipe=None, sections: list | None = None, post_type: str | None = None) -> dict:
    """build 가 Post 에 넣을 보고서형 칸 (제목은 [광고] 전 — 붙이는 건 build·service). post_type 은 build 가 고른 유형."""
    topic = item["keyword"]
    events = events_of(item)
    reading = reading_lines(item)
    post_type = post_type or pick_type(qualifying_types(item, products, events, reading, recipe))
    angle = trend_angle(item, events, reading)
    summ = summary_lines(item, data_until, events, reading, angle)
    ratio = f"{item['ratio_recent']:.1f}" if item.get("status") == "surging" and item.get("ratio_recent") else None
    series = [[x.get("date"), x.get("value")] for x in (item.get("series") or []) if isinstance(x, dict)][-60:]
    from app.services.trend_posts import purchase

    return {"format": FORMAT, "rules_version": RULES_VERSION, "post_type": post_type, "trend_angle": angle,
            "type_mode": type_mode(post_type, products),
            "purpose": purchase.section(post_type, topic, products, recipe),
            "search_series": series, "search_onset": item.get("onset"),
            "title": title(topic, hold=hold, has_events=bool(events), template=template, kind=kind, recipe=recipe,
                           post_type=post_type, products=products, ratio=ratio),
            "template": template,
            "summary": " ".join(summ[:2]), "summary_lines": summ,
            "data_change": change_lines(item, data_until), "data_events": events, "data_reading": reading,
            "data_unknown": unknown_lines(item, events, reading),
            "criteria": look_for(topic, kind, products), "constraints": own_constraints(topic, kind),
            "checklist": frame.checklist(topic, "site") if products else None,
            # 2026-12-01: 글 틀 절(두 상품의 차이·양 정하기…)도 본문에 — 제목이 약속한 내용을 본문이 담게 (외부 검토)
            "sections": _sections(sections)}


def _sections(raw) -> list:
    from app.services.trend_posts.model import PostSection
    return [PostSection(heading=h, items=list(lines)) for h, lines in (raw or []) if lines]


def apply_conclusion(post: Post, conclusion: str) -> Post:
    """보고서형 글의 결론 바꾸기 — 데이터 절·요약은 그대로, 제목·기준·제약·결론 칸만 다시."""
    from app.services.trend_posts import templates
    from app.services.trend_posts.draft import cause_of
    from app.services.trend_posts.model import PostSection
    topic, has_events = post.topic, bool(post.data_events)
    status = "new" if post.topic_kind == "viral" else None
    if conclusion == "hold":
        ch = templates.hold(topic, status=status, channel="site", cause=cause_of(post))
        return post.model_copy(update={
            "conclusion": "hold", "title": title(topic, hold=True, has_events=has_events, template=ch.id, kind=ch.kind),
            "template": ch.id, "topic_kind": ch.kind, "question": ch.question, "answer": ch.answer,
            "criteria": ch.criteria, "constraints": [], "checklist": None,
            "sections": [PostSection(heading=h, items=lines) for h, lines in ch.sections]})
    kind = frame.keyword_type(topic, status=status)
    # 보류에서 되돌릴 때 hold 틀(20·32)이 남아 있으면 상품 기준으로 틀을 다시 고른다. 지금 상품으로 그 틀을 못 쓰면(06 인데
    # 다른 점 있는 두 상품이 없음 등) choose 가 다음 후보로 내려간다 — 제목과 본문 절을 같은 틀로.
    keep = post.template if post.template in templates.NAMES and post.template not in templates.HOLD_NAMES else None
    ch = templates.choose(topic, status=status, recipe=post.recipe, channel="site", override=keep,
                          products=[{"title": p.title, "rocket": p.rocket} for p in kind_products(post.products)])
    tid = ch.id
    return post.model_copy(update={
        "conclusion": "buy", "title": title(topic, hold=False, has_events=has_events, template=tid, kind=kind,
                                            recipe=post.recipe, post_type=post.post_type,
                                            products=kind_products(post.products),
                                            ratio=_ratio_of(post.summary_lines)), "topic_kind": kind,
        "template": tid, "question": None, "answer": [], "sections": _sections(ch.sections),
        "type_mode": type_mode(post.post_type, post.products),
        "criteria": look_for(topic, kind, kind_products(post.products)), "constraints": own_constraints(topic, kind),
        "checklist": frame.checklist(topic, "site") if post.products else None})
