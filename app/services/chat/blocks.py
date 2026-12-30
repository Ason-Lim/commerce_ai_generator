"""Server-driven UI blocks — same contract the React ui_ux BlockRenderer reads.

Only block types the existing front end already renders are produced:
text · notice · verdict · chips · clarify_form · product_list, plus recipe_card
(rendered by components/RecipeCard.tsx).
"""
from __future__ import annotations


def text(md: str, more: str | None = None, more_label: str | None = None) -> dict:
    """more: 2026-12-08 — 처음에는 접어 두는 자세한 설명 ('자세히' 눌러 펼침). 없으면 키를 넣지 않는다.
    more_label: 2026-12-16 — 펼치기 줄의 말 (없으면 '자세히')."""
    data = {"md": md}
    if more:
        data["more"] = more
        if more_label:
            data["more_label"] = more_label
    return {"type": "text", "data": data}


def conditions(items: list[str], hint: str | None = None) -> dict:
    """2026-12-08 사용자: 대화가 기억하는 조건을 화면에도 — '지금 조건' 한 줄 (바꾸려면 말로)."""
    return {"type": "conditions", "data": {"items": [str(x) for x in items if x], "hint": hint}}


def shop_list(data: dict) -> dict:
    """2026-12-30 여러 요리의 장보기 체크리스트 — 파는 자리별 묶음, 줄마다 이름·양·쓰는 요리·당일 살 것 (chat/shop_list.py). 산 표시는 브라우저에만."""
    return {"type": "shop_list", "data": data}


def prep_card(data: dict) -> dict:
    """2026-12-09 준비 목록 5단계: 준비 카드 — 요리·기준량·재료 줄(역할·상태·조건·필요량·고른 상품). 읽기 전용."""
    return {"type": "prep_card", "data": data}


def ingredient_actions(data: dict) -> dict:
    """2026-12-10 요리에 곁들일 재료 — 재료별 [상품 보기]·[있어요]·[빼기] (누르면 그 말을 대화로 보냄)."""
    return {"type": "ingredient_actions", "data": data}


def prep_pick(ingredient: str, rows: list[dict], note: str | None = None) -> dict:
    """2026-12-09 5단계: 보여 준 상품의 조건 판정(충족·확인 필요·불일치)과 [이 상품으로] (준비 목록 표시일 뿐 — 주문 아님)."""
    return {"type": "prep_pick", "data": {"ingredient": ingredient, "rows": rows, "note": note}}


def dish_image(src: str, alt: str, *, kind: str, caption: str | None = None) -> dict:
    """2026-11-28: 요리 사진 한 장 (kind='source' 공공 레시피 사진 · 'ai' AI 생성 예시 — caption 에 표시)."""
    return {"type": "dish_image", "data": {"src": src, "alt": alt, "kind": kind, "caption": caption}}


def food_photos(items: list[dict]) -> dict:
    """2026-12-25 사용자('치즈 사진도 종류별로'): 답에 나온 식품의 사진 [{photo, name, by, license, url, license_url}].
    photo 는 frontend/src/assets/food/cheese 아래 파일 이름, 다른 폴더면 'mushroom/enoki'처럼 폴더까지 — 사진마다 찍은 사람과 사용 조건을 함께 적는다."""
    return {"type": "food_photos", "data": {"items": list(items)}}


def cook_status(dish: str, piece: str, tags: list[str], history: list[dict] | None = None) -> dict:
    """2026-12-16 조리 상담의 지금 상태 한 줄(요리 · 몇 번째 장 · 말씀하신 상태)과 접어 둔 이전 기록 [{label, tags[]}]."""
    return {"type": "cook_status", "data": {"dish": dish, "piece": piece, "tags": list(tags), "history": list(history or [])}}


def notice(md: str, tone: str = "info") -> dict:
    return {"type": "notice", "data": {"md": md, "tone": tone}}


def caption(md: str) -> dict:
    """2026-12-22: 상자 없이 작은 글씨 한 줄 — 답의 흐름을 끊지 않는 덧붙임(AI 정리·검토 표시 등)."""
    return notice(md, "caption")


def criteria(line: str) -> dict:
    """2026-12-22: 무엇으로 골랐는지 상품 위 상자로 (예전에는 본문과 같은 한 줄)."""
    return {"type": "text", "data": {"md": f"**고른 기준** {line}", "box": True}}


def season(got: dict) -> dict:
    """2026-12-22 제철 결론 한 줄 + 열두 달 칸 (season_answer.conclusion)."""
    return {"type": "season", "data": dict(got)}


def refine(block: dict) -> dict:
    """2026-12-22: 조건을 바꾸는 칸(예산 안내·칩) 표시 — season_answer.arrange 가 첫 상품 목록 위로 올린다."""
    return dict(block, data=dict(block["data"], refine=True))


def affiliate_notice(md: str) -> dict:
    """경제적 이해관계 표시 — 응답 맨 위, 본문보다 눈에 띄게 (쿠팡 파트너스 가이드 #160, 2026-11-04 확인)."""
    return {"type": "notice", "data": {"md": md, "tone": "info", "affiliate": True}}


def verdict(md: str) -> dict:
    return {"type": "verdict", "data": {"md": md}}


def help_card(data: dict) -> dict:
    """문의 도우미 카드 (2026-12-29) — ask·choices(고르면 그 말을 보냄) / md / actions(label·href·primary). 제휴 링크는 넣지 않는다."""
    return {"type": "help_card", "data": data}


def chips(items: list, mode: str = "message") -> dict:
    return {"type": "chips", "data": {"items": list(items), "mode": mode}}


def clarify(question_id: str, label: str, options: list[dict], *, why: str | None = None,
            skippable: bool = False, submit: str = "선택", layout: str = "sequential") -> dict:
    """layout 'cards' (recipe choices): one row per option with photo · one line · '레시피 보기' button."""
    q = {"id": question_id, "label": label, "options": options, "skippable": skippable}
    if why:
        q["why"] = why
    return {"type": "clarify_form", "data": {"questions": [q], "submit": submit, "layout": layout}}


def product_list(items: list[dict], *, title: str | None = None, note: str | None = None,
                 collapsed: bool = False) -> dict:
    """title/note: 목록 머리말 (예: '다른 후보 6개').  collapsed: 처음에는 접어 둔다 (2026-11-01)."""
    data: dict = {"items": items}
    if title:
        data["title"] = title
    if note:
        data["note"] = note
    if collapsed:
        data["collapsed"] = True
    return {"type": "product_list", "data": data}


def search_links(links: list[dict], *, title: str, badge: str | None = None, note: str | None = None) -> dict:
    """네이버쇼핑 검색 링크 (2026-11-04) — 추천 카드보다 조용한 보조 영역 (components/SearchLinks.tsx).
    links: [{query, url, check}] · 상품이 아니라 검색 화면으로만 연결, 제휴 아님."""
    data: dict = {"title": title, "links": list(links)}
    if badge:
        data["badge"] = badge
    if note:
        data["note"] = note
    return {"type": "search_links", "data": data}


def media_links(videos: list[dict], posts: list[dict], more: list[dict], *, note: str | None = None) -> dict:
    """2026-12-29 사용자('블로그나 유튜브 영상을 찾아 주세요'): 찾은 영상 [{title, url, source, date, thumb}]과 블로그 글, 검색 화면 [{query, url}].
    제목과 주소만 보인다 (components/MediaLinks.tsx)."""
    return {"type": "media_links", "data": {"videos": list(videos), "posts": list(posts), "more": list(more), "note": note}}


def direct_buy(key: str, label: str, status: str, note: str | None = None, domestic: dict | None = None,
               compare: list[dict] | None = None, term: str | None = None) -> dict:
    """해외 직구 칸 (2026-11-27) — Shopify 상품은 담지 않는다(저장·캐시 금지). 화면이 /api/direct/item/{key} 로 그때 조회.
    status blocked 면 조회 없이 안내 한 줄만."""
    data: dict = {"key": key, "label": label, "status": status}
    if note:
        data["note"] = note
    if domestic:                       # {"per100", "unit", "n"} — 직구 추정가와 견줄 국내 후보 중간값(화면이 그대로 넘김)
        data["domestic"] = domestic
    if term and term != label:         # 손님 검색어 ('버터 쿠키') — 꾸밈말을 해외 검색어에 반영
        data["term"] = term
    if compare:                        # 국내 추천 후보 줄 — 같은 응답 상품 목록의 값 (국내·직구 함께 비교 표)
        data["compare"] = compare
    return {"type": "direct_buy", "data": data}


def trend_list(items: list[dict], *, data_until: str | None, title: str, note: str | None = None) -> dict:
    """지금 검색이 늘어난 식품 목록 (2026-11-06, components/TrendList.tsx).
    items: surge.public_view 항목 중 손님에게 보이는 칸만 (customer_item)."""
    from app.services.trends.surge import customer_item

    data: dict = {"title": title, "data_until": data_until, "items": [customer_item(it) for it in items]}
    if note:
        data["note"] = note
    return {"type": "trend_list", "data": data}


def recipe_card(card: dict) -> dict:
    """Source recipe card: photo, source badge, meta, ingredient checklist, steps, tips."""
    return {"type": "recipe_card", "data": card}


def compare_cta(label: str, sub: str, send: str) -> dict:
    """상품 목록 끝의 비교 카드 (2026-11-09 A안): 누르면 ``send`` 를 메시지로 보낸다 (예: '굴 상품 비교')."""
    return {"type": "compare_cta", "data": {"label": label, "sub": sub, "send": send}}


def trend_post(card: dict) -> dict:
    """트렌드 글 원문 보기 카드 (2026-11-16, 2단계 Q&A · components/TrendPostCard.tsx).
    card: {id, title, summary, url(/trends/…), published, has_ad} — 누르면 공개 페이지를 옆 패널에 그대로 띄운다."""
    return {"type": "trend_post", "data": dict(card)}
