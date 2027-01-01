"""상품 검색·선택 서비스 — /api/chat 쇼핑 턴(ChatService._shopping_turn)과 같은 순서·같은 함수.

화면 블록·대화 상태 저장은 하지 않는다 (그건 REST 어댑터의 일).  반환은 CommerceResult.
기존 경로와 상품·순위·역할·사유가 같은지는 tests/services/chat/test_commerce_contract.py 가 고정한다.
"""
from __future__ import annotations

import logging
import os
import re
import math
import uuid
from collections.abc import Callable

from app.domain.commerce import policies
from app.domain.commerce.models import (
    CommerceError, CommerceResult, Evidence, Followup, Offer, Product, Provenance, ScoreDetail, ScoreReason,
    ShoppingItem,
)
from app.domain.commerce.requests import SearchRequest

log = logging.getLogger(__name__)

ENGINE = "chat.explain.choose"
FROZEN_NOTE = "상품명에 냉동 표기가 있어 위 후보와 같은 기준으로 견주지 않았어요"
PREVIEW_WARNING = "미리 보기: 업체 상품은 허락 전 예시 데이터예요. 실제 상품·가격이 아니에요."


def _priority(text: str, nlu_parse: Callable | None) -> str:
    """ChatService._priority 와 같은 판정 (규칙 먼저, 그다음 NLU, 없으면 ranking)."""
    from app.services.chat.service import NLU_PRIORITY, PRIORITY_RULES

    for name, pattern in PRIORITY_RULES:
        if pattern.search(text):
            return name
    parsed = None
    if nlu_parse is not None:
        try:
            parsed = nlu_parse(text)
        except Exception:  # noqa: BLE001
            parsed = None
    if parsed:
        return NLU_PRIORITY.get(parsed.get("action_intent") or "", "ranking")
    return "ranking"


# 2026-11-03 p36: 업체 상품은 검색어의 '상품 낱말'을 모두 담아야 한다 ('한우 등심'에 '한우 양지'가 들어오던 문제).
# 용도·포장·때를 나타내는 꾸밈 낱말은 요구하지 않는다 ('명절 한우 세트' → '한우'만 필수).
# p37: 원산지·보관 상태(국산·국내산·수입·냉장·냉동)는 꾸밈이 아니라 고객의 조건일 수 있다 → 상품명에 같은 뜻의 표기가
# 있어야 한다 (표기가 없으면 조건을 확인할 수 없으므로 뺀다).
_QUALIFIER = re.compile(r"(?:.+용|세트|선물세트|선물|명절|추석|설날|설|답례|기념|산지|산지직송|"
                        r"직송|대용량|소포장|가정용|특가|할인|당일|프리미엄|고급)$")
CONDITIONS = {"국산": ("국산", "국내산"), "국내산": ("국산", "국내산"), "수입": ("수입",), "수입산": ("수입",),
              "냉장": ("냉장",), "냉동": ("냉동",)}


def partner_terms_required(terms: list[str]) -> list[str]:
    """꾸밈 낱말과 조건 낱말을 뺀 상품 낱말.  남는 것이 없으면 원래 낱말을 그대로 쓴다."""
    core = [t for t in terms if not _QUALIFIER.fullmatch(_w(t)) and _w(t) not in CONDITIONS]
    return core or [t for t in terms if _w(t) not in CONDITIONS] or list(terms)


def partner_conditions(terms: list[str]) -> list[tuple[str, ...]]:
    """조건 낱말(원산지·보관 상태) → 상품명에서 찾을 표기들."""
    return [CONDITIONS[_w(t)] for t in terms if _w(t) in CONDITIONS]


def _w(term: str) -> str:
    return re.sub(r"\s+", "", term or "")


def partner_match(title: str, terms: list[str]) -> bool:
    """업체 상품 관련성: 상품 낱말 하나하나가 상품명(또는 품목·품종)에 있고, 조건 낱말은 같은 뜻의 표기가 상품명에
    있어야 한다 (쿠팡 결과의 'relevant'는 그대로)."""
    from app.services.chat.service import relevant

    if not all(relevant(title, [t]) for t in partner_terms_required(terms)):
        return False
    return all(any(form in (title or "") for form in forms) for forms in partner_conditions(terms))


def collect(req: SearchRequest, *, shopping: Callable, keyword_extractor: Callable | None = None,
            nlu_parse: Callable | None = None, annotate_prices: bool = True, allow_preview: bool | None = None,
            extra_cards: Callable | None = None) -> dict:
    """기존 함수들로 카드 묶음을 만든다 (dict 그대로 — 어댑터가 화면용·공통 모델용으로 각각 투영).

    extra_cards (p47, 연결 검증용 · 앱 경로는 넘기지 않음): (query, terms) → 이미 만든 카드들 (예: UCP cards_from).
    쇼핑 카드와 같은 enrich · 관련성 필터 · choose 를 지난다.  실패하면 그 출처만 빠진다 (쇼핑 결과는 그대로).

    Returns {"query", "label", "terms", "priority", "budget", "picked", "partner_list", "frozen_list", "connect", "raw", "error",
             "preview", "found", "recommendation_path"}
    """
    from app.services.chat import explain
    from app.services.chat.budget import parse_budget, strip_budget
    from app.services.chat.service import (
        ChatService, _content_tokens, _label, connect_links, item_to_card, relevant, shopping_terms,
    )
    from app.services.commerce import use_fit
    from app.services.partners import feed as partner_feed
    from app.services.public_price import kamis

    from app.services.privacy import pii

    text = fix_typos(pii.mask(req.text.strip())[0])     # 2026-11-21: MCP 경로도 개인정보 모양은 가리고 찾는다
    from app.services.commerce import bake_kind

    pasted = explain.looks_like_title(text)             # 붙여 넣은 상품명은 표기를 바꾸지 않는다
    text = text if pasted else bake_kind.spell(text)    # 2026-12-24 사용자 PDF: '케익'은 1개, '케이크'는 10개를 받았다
    priority = req.priority or _priority(text, nlu_parse)
    budget = parse_budget(text)
    search_text = strip_budget(text) if budget and not budget.get("none") else text
    # 2026-11-24: '카카오 70% 이상' 은 상품어가 아니라 거르는 조건 — 검색어에서 떼고 아래에서 상품명 표기 함량으로 거른다
    from app.services.commerce import cacao, recalls

    cacao_cond = cacao.parse_condition(search_text)
    if cacao_cond:
        search_text = cacao.strip_condition(search_text, cacao_cond)
    from app.services.commerce import asked_for

    only_home = asked_for.required(text)
    if only_home:                               # 원산지는 검색어가 아니라 자격 — '국내산'만 검색어로 남던 것도 막는다
        search_text = asked_for.without_origin(search_text) or search_text
        # '고등어 최저가' — 값 순서를 부탁한 말이 검색어에 남아 국내산 표기 상품이 0개로 나왔다 (12-16 실제 서버)
        search_text = re.sub(r"\s*(?:최저가|가성비)(?:로|인|순)?", " ", search_text).strip() or search_text
    query, terms = shopping_terms(search_text, keyword_extractor)
    # 2026-12-09 사용자('퓨도토 올리브유'): 문장이 길면 검색어가 품목 이름('올리브유')만 남아 브랜드가 빠졌다 — 표에 있는 브랜드는 붙인다
    from app.services.commerce import brands as brands_mod

    if (said := brands_mod.find(search_text)) and not brands_mod.in_title(said, query):
        query = f"{said['name']} {query}"
    # 2026-12-15 사용자 PDF('파스키에 팬케이크 추천해 줘'): 긴 문장의 첫 낱말이 브랜드라 조사로 잘린 '파스키'만 남았다 —
    # 브랜드를 뺀 나머지 문장에서 품목을 찾아 '브랜드 + 품목'으로
    if said and (core := brands_mod.without(said, search_text)):
        cq, cterms = shopping_terms(core, keyword_extractor)
        if cq and not brands_mod.in_title(said, cq) and cq not in query:
            query, terms = f"{said['name']} {cq}", cterms
    from app.services.commerce import sauce as sauce_mod

    if (sq := sauce_mod.asked(search_text)) and not sauce_mod.rule_for(query):
        query = sq                              # 'LA갈비 소스를 추천해 주세요' → 'LA갈비 소스' (고기가 아니라 양념)
    fresh_item = fresh_request(search_text, query)
    if fresh_item and not re.search(r"(?:^|\s)생\s*" + re.escape(fresh_item), query):
        query = f"생 {query}"                   # 2026-11-21: '생 올리브'의 '생'이 검색어에서 빠져 '올리브'와 같은 답이 나왔다
    from app.services.chat import search_gate

    if (tidy := search_gate.tidy(query)) != query:      # 2026-12-22: '간식이나'·'빵과'로 찾았다
        query, terms = tidy, [tidy if t == query else search_gate.tidy(t) for t in terms] if terms else terms
    if (search_gate.after(query) or search_gate.stray(query, search_text)) and (better := search_gate.rescue(search_text)):
        query, terms = better, [better, *[t for t in terms or [] if t != better and not search_gate.after(t)]]                 # '평일 저녁 반찬으로 삼배체굴 …' — '평일'이 아니라 '삼배체굴'
    # 2026-12-24 사용자 PDF('크리스마스 케익'에 쿠키, '만들기 키트'에 완제품): 상품 종류부터 맞춘다 (bake_kind.py)
    bake = None if pasted else bake_kind.asked(search_text, query)
    if bake:
        query = bake_kind.query_of(bake, query, search_text)
        terms = [query] if bake["form"] == "done" else []
    from app.services.commerce import main_food

    if (plain := main_food.without_particle(query, search_text)) != query:      # '고구마 된장국이 있어요?'
        query, terms = plain, [plain if t == query else t for t in terms or []]
    # 2026-12-30 사용자: '쫀득한 떡'이면 쫀득하게 하는 재료·종류의 상품을 앞에 (texture_fit.py)
    from app.services.chat import texture_fit

    texture = None
    if not (pasted or said or bake):
        plain = texture_fit.bare(query)
        plain = main_food.dish_item(plain, texture_fit.bare(search_text)) or plain      # '쫄깃한 떡국 떡'의 '떡' → '떡국 떡'
        if (texture := texture_fit.want(plain, search_text)) and texture.get("name") and plain != query:
            query, terms = plain, [plain if t == query else texture_fit.bare(t) or t for t in terms or []]
    label = _label(query)
    # 2026-12-24 사용자 PDF: 상표·별명·판매자 이름은 상품명에 그 이름이 있는 것만 권한다 (표: data/hot_names.csv)
    from app.services.trends import hot_names

    named = hot_names.product_names(query)
    if named and terms:
        terms = list(dict.fromkeys([*terms, *(hot_names.norm(n) for n in named["find"])]))
    if search_gate.after(query) or search_gate.stray(query, search_text):
        # 2026-12-20 Gemini 평가(층별 검사 '실행'): '근데'·'조건'·'이전'처럼 식품 아닌 말만 남은 검색어로 쿠팡을 부르고 결과를
        #   버렸다 (손님에게는 안 보였지만 호출은 나갔다). 부르기 전에 멈춘다 — 대화 쪽은 이 검색어를 보고 되묻는다.
        return dict(query=query, label=label, terms=terms, priority=priority, budget=budget, picked=[], partner_list=[],
                    frozen_list=[], more_list=[], more_as=[], kind_alts=[], grade_unknown=[], more_tried=[], connect=[],
                    raw={}, error=None, preview=None, found=0, recommendation_path=None, non_food=None, fresh_miss=None,
                    search_note=None, searched_as=None, cacao=None, brand_miss=None, origin=None, line=None,
                    line_chips=[], meta_only=True)

    raw: dict[str, dict] = {}
    error = None
    recommendation_path = None

    def fetch(q: str) -> list[dict]:
        nonlocal recommendation_path
        result = shopping(q, priority, req.session_id) or {}
        recommendation_path = result.get("recommendation_path")
        if not isinstance(recommendation_path, str):
            recommendation_path = None
        if recommendation_path == "provider_failed":
            # 2026-11-16 R3 ④: 주 경로 실패 — 예비 경로 없이 예외와 같은 '불러오지 못했어요'
            raise RuntimeError("shopping provider failed (no db fallback)")
        got_cards = []
        for it in (result.get("items") or [])[:req.limit]:
            card = dict(explain.enrich(item_to_card(it, 0), it), _q=query)
            # 2026-12-26: 이름과 값이 같은 상품이 두 번 오면 화면은 하나만 보여 '후보 9개'와 번호가 어긋났다 — 세기 전에 하나로
            if any(c["title"].strip() == card["title"].strip() and c.get("price") == card.get("price") for c in got_cards):
                continue
            raw[card["key"]] = it
            got_cards.append(card)
        return got_cards

    searched_as = None
    from app.services.commerce import coupang_gaps

    from app.services.commerce.nonfood import is_non_food_category

    def usable(cs: list[dict], q: str, *, grade: bool = True) -> bool:
        """걸러도 남을 상품이 하나라도 있나 — 관련성(검색어 묶음 + 이번에 찾은 말)·식품 분류."""
        keep = list(terms or []) + [q]
        if not grade and (base := _item_base(q)) and base != q:
            keep.append(base)                    # 등급 말을 뗀 품목 이름('올리브유 500ml')으로도 관련성을 본다
        # 2026-12-08 (사용자 PDF '엑스트라 버진'): 쿠팡이 '엑스트라버진 올리브유'에 **등급 표기 없는 해표 압착**만 주기 시작했다
        # — 관련 상품이라 다시 찾기가 돌지 않았고, 등급 거르기 뒤 견줄 후보가 0이었다(11-22에는 0건·무관한 상품이라 다시 찾았음).
        # 등급 말을 찾으면 상품명에 그 등급이 적힌 상품이 있어야 '쓸 결과'로 본다.
        need_grade = grade and bool(_GRADE.search(query or ""))
        return any((not terms or relevant(c["title"], keep)) and not is_non_food_category(c.get("category"))
                   and (not need_grade or _GRADE.search(c.get("title") or ""))
                   for c in cs)

    gap_logged = False
    first_cards: list[dict] = []                # 2026-11-30: 처음 받은 그대로 — 0건일 때 조각만 맞는 추가 후보에 쓴다
    try:
        cards = fetch(query)
        first_cards = list(cards)
        # 2026-12-24 사용자 PDF: 케이크는 10개를 받아 종류를 가리면 몇 개 안 남는다 — 맞는 것이 모일 때까지 두 번 더
        need = (bake_kind.DONE_MIN if bake["form"] == "done" else BAKE_MIN) if bake else 0
        for q in bake_kind.more_queries(bake, query) if bake else []:
            if not bake_kind.SEEN.get() and bake_kind.good(bake, cards, text) >= need:
                break
            have = {c["key"] for c in cards} | {_title_key(c["title"]) for c in cards}
            cards += [c for c in fetch(q) if c["key"] not in have and _title_key(c["title"]) not in have]
        if named:                                # 별명('한효주김')은 상품명에 없다 — 실제 상품 이름으로도 찾는다 (최대 2번 더)
            for q in [n for n in map(hot_names.norm, named["find"]) if n != hot_names.norm(query)][:MORE_CALLS]:
                have = {c["key"] for c in cards} | {_title_key(c["title"]) for c in cards}
                cards += [c for c in fetch(q) if c["key"] not in have and _title_key(c["title"]) not in have]
        # 2026-11-22: 쿠팡은 '엑스트라버진 올리브유'(붙여 씀)에 0건을 돌려줬다 ('올리브유 엑스트라'·'버진 올리브유'는 나옴).
        # 같은 날 오후에는 같은 말에 **건전지·클렌징 폼·놀이공원 표 같은 무관한 10개**를 돌려줬다(쿠팡이 맞는 상품이
        # 없을 때 채우는 결과로 보임) → 0건이거나 쓸 상품이 하나도 없으면 띄어 쓴 말 → 등급 말을 뺀 품목 이름
        # (또는 바꿔 쓸 말 표) 순으로 한 번씩만 다시 찾는다 (쿠팡 호출 최대 2번 더).
        if not named and not usable(cards, query):
            coupang_gaps.record(query, "zero" if not cards else "filtered")
            gap_logged = True
            from app.services.chat import turn_metrics   # 2026-11-23 3-D ②: 자동 다시 찾기 시도·성공

            fallback = None
            for alt in retry_queries(query):
                turn_metrics.flag("refetch_tried")
                alt_cards = fetch(alt)
                if usable(alt_cards, alt):
                    cards, searched_as = alt_cards, alt
                    coupang_gaps.record(query, "retry_found", alt)
                    turn_metrics.flag("refetch_found")
                    break
                if fallback is None and usable(alt_cards, alt, grade=False):
                    fallback = (alt_cards, alt)
            else:
                # 2026-12-09 (사용자 PDF '엑스트라 버진을 추천해 주세요'): 다시 찾아도 등급 표기 상품이 없으면, 처음 결과가
                # 관련 없을 때 관련 있는 다시 찾은 결과(등급 표기 없는 올리브유)를 '등급 확인 필요' 칸으로 — "찾지 못했어요"만 남지 않게
                if fallback and not usable(cards, query, grade=False):
                    cards, searched_as = fallback
            if not searched_as:                 # 2026-12-29: '용암보일링시푸드' — 앞에 붙은 별명을 떼고 (쿠팡 호출 최대 2번 더)
                tail = coupang_gaps.tail_query(query, [c["title"] for c in first_cards])
                for alt in [tail] if tail else coupang_gaps.tail_guesses(query):
                    alt_cards = fetch(alt)
                    if coupang_gaps.says_tail(alt, [c["title"] for c in alt_cards]) and usable(alt_cards, alt):
                        cards, searched_as = alt_cards, alt
                        coupang_gaps.record(query, "retry_found", alt)
                        break
    except Exception:  # noqa: BLE001 — 같은 상황에서 웹은 '불러오지 못했어요' 안내
        log.exception("shopping provider failed")
        cards, error = [], CommerceError(code="source_unavailable", message=f"'{query}' 상품을 불러오지 못했어요.",
                                         scope="source", source="shopping")
    if extra_cards is not None:
        try:
            cards += [dict(explain.enrich(dict(c), {}), _q=query) for c in (extra_cards(query, terms) or [])]
        except Exception:  # noqa: BLE001
            log.exception("extra card source failed")
    # 2026-12-02 (사용자): 상품명을 그대로 넣었는데 검색어가 짧게 잘려(쉼표 뒤 옵션이 빠짐) 그 상품이 결과에 없으면,
    # 태그를 뗀 상품명 전체로 한 번만 더 찾아 **같은 상품명**인 것만 붙인다 (쿠팡 호출 최대 1번 더).
    title_ask = error is None and explain.looks_like_title(text)
    # (옵션까지 같은 상품이 없을 때 — 쿠팡은 같은 상품 번호의 옵션을 검색마다 다르게 준다)
    if title_ask and explain.pasted_title(text) and not any(explain.title_match(text, c["title"]) == 2 for c in cards):
        full = re.sub(r"\s+", " ", explain._TITLE_TAG.sub(" ", text)).strip()
        if full and full != query:
            try:
                have = {c["key"] for c in cards}
                cards += sorted((dict(c, _q=query) for c in fetch(full)
                                 if c["key"] not in have and explain.title_match(text, c["title"])),
                                key=lambda c: -explain.title_match(text, c["title"]))[:1]
            except Exception:  # noqa: BLE001 — 더 찾기 실패는 처음 결과 그대로
                log.exception("exact title refetch failed")
    # 2026-12-08 (사용자 결정, 빵 이름 10개 × 붙임·띄움·뗌 30번 비교): 'ㅇㅇ빵'으로 찾은 결과에 그 이름이 들어간 상품이
    # 적으면 띄어 쓴 'ㅇㅇ 빵'으로 한 번 더 찾아 합친다 — 두 결과에 겹치지 않는 빵이 2~5개씩 있었다 (쿠팡 호출 최대 1번 더).
    # '빵'을 뗀 이름('소금'·'크림')으로는 찾지 않는다 (소금·화장품이 나왔다).
    if error is None and not searched_as and (bm := BREAD_QUERY.fullmatch(query or "")):
        name = bm.group(1)
        # 2026-12-08 GPT 검토: '이름이 든 상품 수'가 아니라 '고를 수 있는 후보 수' — 같은 상품의 옵션은 하나로,
        # 예산을 말했으면 예산에 맞는 것만 센다
        from app.services.chat.budget import fits as _fits

        usable_titles = {_title_key(c["title"]) for c in cards
                         if name in re.sub(r"\s+", "", c.get("title") or "")
                         and not is_non_food_category(c.get("category"))
                         and (not budget or budget.get("none") or _fits(c.get("total") or c.get("price") or 0, budget))}
        if len(usable_titles) < BREAD_MIN_HITS:
            try:
                have = {c["key"] for c in cards} | {_title_key(c["title"]) for c in cards}
                more = [c for c in fetch(f"{name} 빵") if c["key"] not in have and _title_key(c["title"]) not in have]
                cards += more
                from app.services.chat import turn_metrics

                turn_metrics.flag("bread_spaced_tried")
                turn_metrics.flag("bread_spaced_found", bool(more))
            except Exception:  # noqa: BLE001 — 더 찾기 실패는 처음 결과 그대로
                log.exception("bread spaced refetch failed")
    if only_home and error is None and not asked_for.DOMESTIC.search(query or "") \
            and sum(asked_for.origin_of(c, query)[0] == "domestic" for c in cards) < HOME_MIN:
        # 2026-12-16: 검색어에서 '국내산'이 빠져 표기 상품이 적으면 붙여서 한 번 더 찾는다 (쿠팡 호출 최대 1번 더)
        try:
            have = {c["key"] for c in cards} | {_title_key(c["title"]) for c in cards}
            cards += [c for c in fetch(f"국내산 {query}") if c["key"] not in have and _title_key(c["title"]) not in have]
        except Exception:  # noqa: BLE001 — 더 찾기 실패는 처음 결과 그대로
            log.exception("domestic refetch failed")
    exact_keys = {c["key"] for c in cards if title_ask and explain.title_match(text, c["title"])}
    received = len(cards)                       # 2026-11-22: 걸러지기 전 받은 수 ('쿠팡 빈칸' filtered 판정)
    if terms:
        # 다시 찾았으면 그 말도 관련성 기준에 넣는다 — '올리브유'로 받은 상품이 '엑스트라버진 올리브유' 묶음과
        # 글자 겹침이 모자라 빠지지 않게 (등급은 grade_filter 가 거름)
        keep_terms = list(terms) + ([searched_as] if searched_as else [])
        if searched_as and (base := _item_base(searched_as)) and base != searched_as:
            keep_terms.append(base)              # 2026-12-09: 등급 표기 없는 상품은 아래 grade_filter 가 '등급 확인 필요'로
        # 2026-11-24: 함량 조건이 있으면 '드림카카오 82%'처럼 상품명에 '다크초콜릿'이 없어도 함량 표기 초콜릿은 관련 상품
        cards = [c for c in cards if relevant(c["title"], keep_terms) or c["key"] in exact_keys
                 or (bake and bake_kind.same_cake(query, c["title"]))
                 or (cacao_cond and cacao.is_cacao_product(c["title"]))]
        # 2026-11-12: Jev 관련성 보조 — 기본 꺼짐(RELEVANCE_ASSIST=off). 실패·지연이면 카드 그대로 (규칙이 기본)
        from app.services.commerce import relevance_assist

        cards = relevance_assist.apply(query, cards)
    # 2026-12-09 사용자: '퓨도토 올리브유'에 해표 압착을 '조건에 맞는 후보 하나'로 보여 줬다 — 손님이 말한 브랜드(표에 있는 것)
    # 상품이 없으면 다른 브랜드로 바꾸지 않는다. 그 브랜드 상품이 있으면 그것만 견준다.
    brand = brands_mod.find(text) if error is None else None
    brand_miss = None
    if brand:
        hit = [c for c in cards if brands_mod.in_title(brand, c["title"]) or c["key"] in exact_keys]
        if not hit:
            brand_miss = {"brand": brand["name"], "en": brand.get("en"), "dropped": len(cards)}
            if not gap_logged:
                coupang_gaps.record(query, "filtered")   # 받았지만 그 브랜드 상품이 없음
                gap_logged = True
        cards = hit
    name_miss, name_other = None, []
    if named and error is None:
        hit = {c["key"] for c in hot_names.only_named(query, cards)} | exact_keys
        name_other = [c for c in cards if c["key"] not in hit and not is_non_food_category(c.get("category"))]
        cards = [c for c in cards if c["key"] in hit]
        if not cards:
            name_miss = {"name": named["name"]}
    # 2026-12-28 사용자 PDF: '고구마 된장국'에 시래기 된장국을 '조건에 맞는 후보'로 — 요리 이름의 주재료가 상품명에 있는 것만
    dish_miss = False
    if not named and not brand and not bake and error is None and not exact_keys:
        # 2027-01-02: '볶음용 멸치'는 볶음 요리가 아니라 멸치다 — '볶음'이 적힌 상품만 남기지 않는다 (쓰임은 아래 use_fit 이 가른다)
        cards, miss = main_food.only(use_fit.plain(query), cards)
        name_miss, dish_miss = miss, bool(miss)
        if not main_food.ASKS_SET.search(text or ""):       # 2026-12-29 사용자: '소고기 미역국'에 여러 국이 섞인 세트가 나왔다
            cards = main_food.unmixed(query, cards)
    # 2026-12-18 사용자 PDF('비요뜨 초코링'): 다른 회사 초코링 시리얼·요거트 세트·토핑 단독이 비요뜨와 한 줄로 100g당 가격 비교됐다.
    # 표(data/product_lines.yaml)에 있는 제품 라인을 찾으면 본품끼리만 견주고, 다른 형태·다른 맛·다른 회사 상품은 관계 안내와
    # 함께 아래 칸에 따로 둔다 (버리지 않음). 브랜드 표(brands)가 맞은 질문은 그 규칙이 먼저.
    from app.services.commerce import product_line

    line = product_line.find(text) if error is None and not brand else None
    line_info, line_related = None, []
    if line and cards:
        cards, line_related, line_info = product_line.split(line, cards, text, exact_keys)
    # 2026-12-09 GPT 검토 2차('LA갈비 소스'): 구매 대상은 그 요리용 양념 단품 — 돼지갈비 양념·양념된 고기는 추천 후보에서 뺀다
    sauce_rule = sauce_mod.rule_for(query) if error is None else None
    sauce_counts = [0, 0]
    if sauce_rule:
        cards, n_other, n_not = sauce_mod.split(cards, sauce_rule[1]["must"])
        sauce_counts = [n_other, n_not]
    cards = processed_seafood_filter(query, cards)
    cards = finished_vs_mix(query, text, cards)
    from app.services.commerce import kitchen_names

    cards = kitchen_names.only_same(query, cards)       # 2026-12-24: '달걀'에 계란틀·펀칭기, '박력분'에 핫케익믹스
    # 2026-12-16 사용자: '오렌지'에 오렌지 소다가, '국내산'에 노르웨이 고등어·남방대구가 추천됐다 (asked_for.py)
    cards, fruit_note = asked_for.fresh_fruit(cards, query, text)
    # 2026-12-24: '마늘'에 다진마늘, '한우 안심'에 등심이 1번 — 맞지 않는 까닭을 붙이고 choose 가 뒤에 둔다 (as_asked.py)
    from app.services.commerce import as_asked

    cards = as_asked.mark(cards, query, text)
    cards = use_fit.mark(use_fit.note(cards, query), query, text)       # 2027-01-02: '볶음용 멸치'에 육수용이 1번 (use_fit.py)
    if texture and (named or error is not None or not cards):
        texture = None
    if texture:
        near: list[dict] = []
        if texture.get("find") and sum(texture_fit.fits(c["title"], texture) for c in cards) < texture_fit.ENOUGH:
            try:                                # 맞는 종류로 한 번 더 (쿠팡 호출 최대 1번 더)
                have = {c["key"] for c in cards} | {_title_key(c["title"]) for c in cards}
                near = [c for c in fetch(texture["find"]) if texture_fit.fits(c["title"], texture)
                        and c["key"] not in have and _title_key(c["title"]) not in have]
            except Exception:  # noqa: BLE001 — 더 찾기 실패는 처음 결과 그대로
                log.exception("texture refetch failed")
        near = [c for c in as_asked.mark(near, texture["find"], texture["find"]) if not c.get("off_ask")] if near else []
        cards, hits = texture_fit.mark([*cards, *near[:texture_fit.MORE]], texture)
        texture = dict(texture, hits=hits)
    bake_dropped: dict = {}
    bake_more = None
    if bake:
        cards, bake_more = bake_kind.unseen(bake, cards)
        cards, bake_dropped = bake_kind.split(bake, cards, exact_keys, text)
    cards, grade_info = grade_filter(query, cards)
    grade_unknown = list((grade_info or {}).get("unknown_cards") or [])
    # 2026-11-21: 쿠팡 분류가 분명히 식품 밖(신발·가전·문구…)이면 뺀다 — '엑스트라 버전'에 신발·커팅기가 추천됐다
    non_food = sum(1 for c in cards if is_non_food_category(c.get("category")))
    if non_food:
        cards = [c for c in cards if not is_non_food_category(c.get("category"))]
    grade_unknown = [c for c in grade_unknown if not is_non_food_category(c.get("category"))
                     and (explain.wants_frozen(text) or not explain.is_frozen(c["title"]))]
    cacao_info = None
    if cacao_cond:
        cards, cacao_info = cacao.filter_cards(cards, cacao_cond)
    if received and not cards and error is None and not gap_logged:
        coupang_gaps.record(query, "filtered")     # 2026-11-22: 받았지만 관련성·비식품·등급으로 모두 빠짐
    origin = None
    if only_home:
        # 2026-12-16 사용자 결정: 국내산은 추천 자격 — 냉동 칸·추가 후보·가격 비교로 나누기 **전에** 가른다
        got_o = asked_for.split(cards, query)
        got_g = asked_for.split(grade_unknown, query)
        cards, grade_unknown = got_o["keep"], got_g["keep"]
        origin = {"unsure": got_o["unsure"] + got_g["unsure"], "foreign": len(got_o["foreign"]) + len(got_g["foreign"])}
        asked_for.note_words(origin, got_o, got_g)
    fresh_miss = bool(fresh_item and cards and not any(_says_fresh(c["title"], fresh_item) for c in cards))
    # 2026-11-11: 냉동 상품은 고객이 냉동을 찾지 않았으면 따로 보기로 나눈다 (생과와 같은 기준으로 견주지 않음).
    # 냉동이 아닌 후보가 하나도 없으면 나누지 않는다.
    # 2026-12-28 사이트: '오징어'에 손질 오징어는 냉동이라 따로 빠지고 간식만 앞에 남았다 — 냉동이 아닌 후보가 모두 '다른 상품'이고
    # 찾은 식품은 냉동뿐이면 나누지 않는다.
    frozen_list: list[dict] = []
    thawed = [c for c in cards if not explain.is_frozen(c["title"])]
    only_frozen_fits = (all(c.get("off_ask") for c in thawed)
                        and any(not c.get("off_ask") for c in cards if explain.is_frozen(c["title"])))
    if (not explain.wants_frozen(text) and thawed and not only_frozen_fits
            and not explain.frozen_by_nature(cards)
            # 2026-12-07 GPT 검토: 냉동은 보관 상태 — 고기(스테이크·한우 등)는 냉동 원육도 같은 후보로 견준다
            and not explain.MEAT_ASK.search(query or "")
            # 2026-12-08 GPT 검토(통밀 포켓빵): 빵·떡·만두는 냉동도 같은 제품 — '생과·생물' 기준을 쓰지 않는다
            and not bake and not explain.KEEP_FROZEN_ASK.search(f"{query or ''} {text or ''}")):
        # 붙여 넣은 상품명과 같은 상품은 냉동이어도 추천 후보에 둔다 (고객이 그 상품을 찾음)
        # 2027-01-02: 찾은 쓰임('볶음용')이 적힌 상품은 냉동 표시가 있어도 후보다 — 냉동은 보관 방법일 뿐 가공 상태를 말하지 않는다
        apart = lambda c: explain.is_frozen(c["title"]) and c["key"] not in exact_keys and not c.get("use_fit")  # noqa: E731
        frozen_list = [dict(c, frozen=True) for c in cards if apart(c)]
        cards = [c for c in cards if not apart(c)]

    # 2026-11-22 (쿠팡 빈칸 3단계 앞당김): 견줄 후보가 적으면 바꿔 쓸 말로 더 찾아 **따로** 붙인다.
    # 위 후보·순서는 그대로(순위 동결) — 더 찾은 상품은 '추천순 아님' 칸에, 같은 관련성·등급·식품 거르기를 지난 것만.
    more_list: list[dict] = []
    more_as: list[str] = []
    more_tried: list[str] = []
    kind_alts: list[str] = []
    if error is None and cards and not named and len(cards) <= FEW_RESULTS and more_on_few_on():
        few_alts = [a for a in dict.fromkeys(retry_queries(searched_as or query, purpose="few")
                                             + size_variants(searched_as or query, cards)
                                             + coupang_gaps_siblings(searched_as or query))
                    if a not in (query, searched_as) and keeps_head(searched_as or query, a)]
        # 2026-12-07 GPT 검토: '스테이크'가 적다고 '함박스테이크'(가공 제품)를 6개 자동으로 붙였다 — 다른 제품군은
        # 찾지 않고 '함박스테이크도 보기' 칩으로만 (kind_alts)
        kind_alts = [a for a in few_alts if other_kind(searched_as or query, a)]
        more_list, more_as = search_more(
            query, terms, [a for a in few_alts if a not in kind_alts],
            fetch, {c["key"] for c in cards + line_related} | {_title_key(c["title"]) for c in cards + frozen_list + line_related},
            text=text, searched_as=searched_as, tried=more_tried)
        from app.services.chat import turn_metrics       # 2026-11-23 3-D ②: 후보 적을 때 더 찾기 시도·성공
        if cacao_cond:                          # 더 찾은 상품도 같은 함량 조건으로
            more_list, _ = cacao.filter_cards(more_list, cacao_cond)
        more_list = main_food.only(query, kitchen_names.only_same(query, more_list), strict=True)[0]
        if not main_food.ASKS_SET.search(text or ""):
            more_list = main_food.unmixed(query, more_list, strict=True)
        more_list = [c for c in as_asked.mark(asked_for.only_fruit(more_list, query, text), query, text) if not c.get("off_ask")]
        more_as = [a for a in more_as if any(c.get("more_as") == a for c in more_list)]
        turn_metrics.flag("more_tried", bool(more_tried))
        turn_metrics.flag("more_found", bool(more_list))

    # 2026-11-25 (3-D 남은 항목): 쿠팡 0건 — 다시 찾기까지 했는데 추천 후보가 없으면, 범위를 넓힌 말(broaden)로 찾은 상품을
    # **추천 후보가 아닌 '추가 후보' 칸에만** 보인다(안내 문구 필수). 추천 후보·순서는 그대로 0. 끄기: COUPANG_BROADEN_ON_ZERO=off.
    if error is None and not cards and not grade_unknown and not brand_miss and not named and not dish_miss and broaden_on_zero_on():
        broad_alts = [a for a in retry_queries(searched_as or query, purpose="few")
                      if a not in (query, searched_as) and keeps_head(searched_as or query, a)
                      and (coupang_gaps.is_broaden(searched_as or query, a) or coupang_gaps.is_broaden(query, a))]
        if broad_alts:
            more_list, more_as = search_more(query, terms, broad_alts, fetch, {_title_key(c["title"]) for c in frozen_list},
                                             text=text, searched_as=searched_as, tried=more_tried)
            more_list = [c for c in more_list if c.get("more_broad")]
            more_list = main_food.only(query, more_list, strict=True)[0]      # 2026-12-28: 넓혀 찾은 것도 재료·요리가 맞아야
            if cacao_cond:
                more_list, _ = cacao.filter_cards(more_list, cacao_cond)

    # 2026-11-30 (검색어를 스스로 바꾸기 1단계): 그래도 비었으면 **처음 받은 상품** 중 검색어 조각만 맞는 것을 '추가 후보'
    # 칸에만(추천 후보 아님, 안내 줄 필수). 쿠팡을 다시 부르지 않는다. 끄기: COUPANG_PARTIAL_ON_ZERO=off.
    if error is None and not cards and not grade_unknown and not more_list and not brand_miss and not named and not dish_miss \
            and coupang_gaps.partial_on():
        more_list = main_food.only(query, partial_cards(query, first_cards, text=text), strict=True)[0]
        if cacao_cond:
            more_list, _ = cacao.filter_cards(more_list, cacao_cond)
        if more_list:
            coupang_gaps.record(query, "partial", "·".join(dict.fromkeys(c["more_as"] for c in more_list)))

    if more_list and sauce_rule:                 # 추가 후보에도 같은 기준 (양념LA한입갈비가 '추가 후보'로 나왔다)
        more_list, n_other, n_not = sauce_mod.split(more_list, sauce_rule[1]["must"])
        sauce_counts = [sauce_counts[0] + n_other, sauce_counts[1] + n_not]
    if more_list and _OLIVE_OIL.search(query or ""):
        # 2026-12-09 실검색('스페인 올리브유'): 추가 후보에 '스페인산 해바라기씨유 선물세트'가 섞였다 — 올리브유 검색이면 올리브 상품만
        more_list = [c for c in more_list if re.search(r"올리브|olive", c.get("title") or "", re.IGNORECASE)]
    if more_list:                                # 추가 후보에도 같은 기준 (맞는 것이 없으면 칸을 비운다)
        kept_more, miss = asked_for.fresh_fruit(more_list, query, text)
        more_list = [] if miss and cards else kept_more
        if origin is not None:                   # 더 찾은 상품도 국내산 표기가 있는 것만 — 나머지는 '확인 필요'로
            got_m = asked_for.split(more_list, query)
            seen_o = {c["key"] for c in origin["unsure"]}
            more_list = got_m["keep"]
            origin["unsure"] += [c for c in got_m["unsure"] if c["key"] not in seen_o]
            origin["foreign"] += len(got_m["foreign"])
            asked_for.note_words(origin, got_m)
    if bake:                                     # 더 찾은 상품도 같은 종류만
        more_list = bake_kind.split(bake, more_list, ask=text)[0]
        more_as = [a for a in more_as if any(c.get("more_as") == a for c in more_list)]
    if line_info and line_info.get("in_line") and more_list and cards:
        more_list, moved = product_line.sort_more(line, more_list, text)   # 더 찾은 상품도 같은 관계로 나눈다
        line_related = line_related + moved
    if line_related and cards:                   # 제품 라인 관계 칸 (추천 후보 아님) — 관계 안내가 이유 줄
        order = {rel: n for n, rel in enumerate(product_line.GROUP_ORDER)}
        more_list = more_list + sorted(line_related, key=lambda c: order.get(c.get("related_rel"), 9))
    if named and named["other"] and cards:       # 같은 종류지만 이름이 다른 상품은 견주지 않고 따로 (이름이 맞는 상품이 있을 때만)
        more_list = more_list + [dict(
            c, more_as=named["other"], related_rel="name", related_collapsed=True,
            related_note=f"상품명에 '{named['name']}'과 이어지는 이름이 없는 다른 상품이에요",
            related_group_note="찾으신 이름의 상품이 아니라서 위 상품과 견주지 않았어요.") for c in name_other[:MORE_MAX]]
    partner_terms = terms or _content_tokens(label)
    partner_cards = [ChatService._partner_card(it, query) for it in
                     (partner_feed.offers(lambda t: partner_match(t, partner_terms), preview=allow_preview)
                      if partner_terms else [])]
    partner_cards, _ = recalls.visible(partner_cards)     # 2026-12-23: 업체 상품도 회수·판매중지 제품과 이름이 같으면 뺀다
    if brand:                                   # 업체 제공 상품도 손님이 말한 브랜드만
        partner_cards = [c for c in partner_cards if brands_mod.in_title(brand, c["title"])]
    if origin is not None:                       # 업체 상품은 산지 칸까지 보고 같은 기준으로
        got_p = asked_for.split(partner_cards, query)
        partner_cards = got_p["keep"]
        origin["unsure"] += got_p["unsure"]
        origin["foreign"] += len(got_p["foreign"])
        asked_for.note_words(origin, got_p)
    cards = cards + [c for c in partner_cards if c["partner_mode"] == "compare"]
    partner_list = [c for c in partner_cards if c["partner_mode"] == "list"]
    preview = any(c.get("partner_preview") for c in partner_cards)

    connect_terms = terms or _content_tokens(label)
    connect = (connect_links(connect_terms)
               if connect_terms and not policies.is_alcohol_request(text) else [])
    if origin is not None:
        connect = asked_for.split(connect, query)["keep"]

    if budget and not budget.get("none"):       # 2026-12-24: 냉동 칸·추가 후보에도 말한 예산을 지킨다
        frozen_list, more_list = ([c for c in cs if explain.fits(explain._basis(c), budget)] for cs in (frozen_list, more_list))
        more_as = [a for a in more_as if any(c.get("more_as") == a for c in more_list)]
    found = len(cards)                          # 견준 후보 수 (화면 머리말 '후보 n개를 같은 기준으로…')
    picked = None
    if cards:
        picked = grade_choose(query, cards, budget, text) or use_fit.choose(cards, budget, query, text) or explain.choose(cards, budget=budget, ask=text)
        if cacao_cond:                          # 2026-11-24 사용자 결정: 함량 높은 순이 기본 ('함량 낮은 순으로' 칩)
            picked = cacao.order_picked(picked, high_first=True)
        # 2026-11-10: 오래된·확인 시각 없는 가격으로는 가격 우위 문구를 내지 않는다 (선택·순서는 그대로)
        from app.services.commerce import price_claims

        price_claims.restrict(picked, raw, recommendation_path)
        if annotate_prices:                     # _result_blocks 와 같은 순서: 고른 뒤 시세 참고 한 줄
            kamis.annotate(picked["picks"] + picked["others"])
        for c in picked["picks"] + picked["others"]:
            if c.get("partner_note") and c["partner_note"] not in (c.get("why") or []):
                c["why"] = (c.get("why") or []) + [c["partner_note"]]
            # 2026-12-08: 같은 판매 항목 안내를 이유 줄에서 이미 했으면 되풀이하지 않는다
            if ((line := options_line(c)) and line not in (c.get("why") or [])
                    and not any("항목별 중량을 확인하지 못해" in ((w.get("text") or "") if isinstance(w, dict) else str(w))
                            for w in c.get("why") or [])):
                c["why"] = (c.get("why") or []) + [line]
        start = max([c["rank"] for c in picked["picks"] + picked["others"]] or [0])
        partner_list = [dict(c, rank=start + n, why=[c["partner_note"]]) for n, c in enumerate(partner_list, 1)]
        start = max([start] + [c["rank"] for c in partner_list])
        # why 줄은 다른 카드와 같은 모양 {"text", "basis"} — 문자열로 넣었더니 화면(WhyList)이 멈췄다 (2026-11-11)
        frozen_list = [dict(c, rank=start + n, why=[{"text": FROZEN_NOTE, "basis": "calc"}])
                       for n, c in enumerate(frozen_list, 1)]
        start = max([start] + [c["rank"] for c in frozen_list])
        bulk = [c for c in picked["others"] if c.get("bulk") or c.get("over_budget")]      # 접어 두는 칸 (12-24 예산 밖도)
        if frozen_list and bulk and not partner_list and not picked.get("grade_groups"):
            # 2026-12-22 사용자 PDF: 펼쳐진 카드가 ①②④ 로 보였다(③은 접힌 대용량) — 접어 둔 대용량이 맨 뒤 번호
            first = min(c["rank"] for c in bulk)
            for n, c in enumerate([*frozen_list, *bulk], first):
                c["rank"] = n
        more_list = [dict(c, rank=start + n, why=[{"text": c.get("related_note") or more_note(c["more_as"], c.get("more_broad")),
                                                   "basis": "note"}])
                     for n, c in enumerate(more_list, 1)]
        start = max([start] + [c["rank"] for c in more_list])
        grade_unknown = [dict(c, rank=start + n, why=[c["grade_note"]]) for n, c in enumerate(grade_unknown, 1)]
        start = max([start] + [c["rank"] for c in grade_unknown])
        connect = [dict(c, rank=start + n) for n, c in enumerate(connect, 1)]
        # 2026-12-09: 머리 안내의 개수는 견준 후보(머리말 '후보 n개')와 같게 — 추가 후보 칸에도 등급 줄은 붙인다
        # 등급별 칸이면 칸 제목·설명이 등급을 말하므로 카드마다 되풀이하지 않는다
        grade_mix = olive_grades(query, picked["picks"] + picked["others"], annotate=not picked.get("grade_groups"))
        olive_grades(query, more_list)
    else:
        grade_mix = None
        partner_list = []                       # 웹도 쿠팡 결과가 없으면 업체 목록을 보여 주지 않는다
        frozen_list = []
        # 2026-11-25: 0건일 때 넓힌 말로 찾은 '추가 후보'만 남긴다(추천 후보 아님, 안내 줄 필수)
        more_list = [dict(c, rank=n, why=[{"text": partial_note(c["more_as"], query) if c.get("more_partial")
                                           else more_note(c["more_as"], True), "basis": "note"}])
                     for n, c in enumerate(more_list, 1) if c.get("more_broad")]
        more_as = list(dict.fromkeys(c["more_as"] for c in more_list))
        # 표기 상품이 없고 표기 없는 상품만 있으면 그 칸만 (추천 후보 아님)
        grade_unknown = [dict(c, rank=n, why=[c["grade_note"]]) for n, c in enumerate(grade_unknown, 1)]
        connect = [dict(c, rank=len(grade_unknown) + n) for n, c in enumerate(connect, 1)]
    return dict(query=query, label=label, terms=terms, priority=priority, budget=budget, picked=picked,
                partner_list=partner_list, frozen_list=frozen_list, more_list=more_list, more_as=more_as,
                kind_alts=kind_alts, grade_unknown=grade_unknown, more_tried=more_tried,
                connect=connect, raw=raw, error=error, preview=preview, found=found,
                recommendation_path=recommendation_path, non_food=non_food,
                fresh_miss=fresh_note(fresh_item) if fresh_miss else None,
                search_note=_join_notes(search_note(query, searched_as, grade_info) if (picked or grade_unknown) else None,
                                        cacao.note(cacao_info) if cacao_info else None, grade_mix,
                                        None if bake else as_asked.none_note(cards, query, text), use_fit.none_note(cards, query, text),
                                        *((fruit_note, asked_for.note(origin)) if picked else ()),
                                        _named_note(hot_names, named, picked) if named and picked else None,
                                        sauce_mod.note(sauce_rule[0], len(cards), *sauce_counts) if sauce_rule else None,
                                        (line_info or {}).get("note") if picked else None,
                                        bake_kind.note(bake, found, bake_dropped, [c.get("title") for c in cards], bake_more) if bake and picked else None),
                searched_as=searched_as, cacao=cacao_info, brand_miss=brand_miss, name_miss=name_miss, origin=origin,
                line=line_info, line_chips=[*((line_info or {}).get("chips") or []), *(bake_kind.chips(bake, bake_dropped) if bake else [])] if picked else [],
                bake=bake, texture=texture if picked else None,
                recall_note=recalls.note(text))      # 2026-12-23: 이름을 대고 찾은 제품이 회수 목록에 있으면 왜 안 보이는지


def _named_note(hot_names, named: dict, picked: dict) -> str | None:
    """찾은 이름과 상품명이 다르면 밝힌다 — 같은 제품이라고 말하지 않는다 (확인하지 못했다)."""
    titles = [c["title"] for c in picked["picks"] + picked["others"]]
    shown = [n for n in named["find"] if hot_names.norm(n) != hot_names.norm(named["name"])
             and any(hot_names.in_title(n, t) for t in titles)]
    if not shown or any(hot_names.in_title(named["name"], t) for t in titles):
        return None
    return (f"상품명에 **{named['name']}**이라고 적힌 상품은 없어서 **{'·'.join(shown)}** 이름이 적힌 상품을 골랐어요. "
            "같은 제품인지는 확인하지 못했어요")


def _join_notes(*notes: str | None) -> str | None:
    return " · ".join(n for n in notes if n) or None


# ── 2026-11-22 후보가 적을 때 더 보여 주기 ─────────────────
CHECK_AT_MALL = "평점·후기·도착일은 판매처 페이지에서 확인해 주세요."
HOME_MIN = 3         # 국내산을 찾을 때 표기 상품이 이보다 적으면 '국내산'을 붙여 한 번 더 찾는다 (2026-12-16)
FEW_RESULTS = 5      # 견줄 후보(서로 다른 상품)가 6개 미만이면 다른 검색어로 더 찾는다 (2026-11-22 사용자 결정, 전 4)
MORE_CALLS = 2       # 더 찾기 쿠팡 호출 상한
MORE_MAX = 6         # 더 찾은 상품 칸 상한


# 2026-11-22: 용량을 붙인 검색어 — 쿠팡 검색 API 는 '엑스트라버진 올리브유'에 해표만, '…500ml' 에는 다른 상품을 줬다.
_LIQUID = re.compile(r"(?:유|오일|기름|식초|간장|소스|주스|우유|두유|청|시럽|액젓|육수|음료|물)$")
_HAS_SIZE = re.compile(r"\d+(?:\.\d+)?\s*(?:ml|l|리터|g|kg|킬로|근|개|입|팩|봉|병)", re.IGNORECASE)


def size_variants(query: str, cards: list[dict] | None = None) -> list[str]:
    """['올리브유 500ml', '올리브유 1L'] — 검색어에 양이 없을 때만. 액체(상품명 용량·이름 끝말)면 ml·L, 무게 표기
    상품이 많으면 kg·g. 어느 쪽인지 모르면 붙이지 않는다."""
    q = " ".join((query or "").split())
    if not q or _HAS_SIZE.search(q):
        return []
    cards = cards or []
    liquid = sum(1 for c in cards if c.get("volume_ml")) + (2 if _LIQUID.search(q.split()[-1]) else 0)
    solid = sum(1 for c in cards if c.get("weight_g") and not c.get("volume_ml"))
    if liquid and liquid >= solid:
        return [f"{q} 500ml", f"{q} 1L"]
    if solid >= 2:
        import statistics

        mid = statistics.median(c["weight_g"] for c in cards if c.get("weight_g") and not c.get("volume_ml"))
        sizes = ("200g", "500g") if mid < 400 else ("500g", "1kg") if mid < 1500 else ("2kg", "5kg")
        return [f"{q} {x}" for x in sizes]
    return []


def options_line(card: dict) -> dict | None:
    """같은 상품 페이지로 묶은 항목을 근거 줄로 — 카드 표시(weight_note)보다 잘 보이게 (2026-11-22 사용자: 묶음 유지·표시 개선).
    2026-12-08: '같은 이름 옵션' → '같은 상품 페이지의 판매 항목' (옵션 관계·판매자는 확인하지 않았다)."""
    from app.services.chat import explain

    opts = card.get("same_name_options")
    if not isinstance(opts, dict) or (opts.get("count") or 0) < 2:
        return None
    return {"text": f"{explain.page_options_text(opts)} — 보이는 가격은 그중 한 항목이에요", "basis": "mall"}


# 2026-12-03 '파라타생지' → '소금빵생지'를 더 찾아 붙였다. 끝말이 상태·형태를 말하는 말(생지·반죽·세트…)이면
# 그 끝말은 품목이 아니다 — 더 찾을 때도 앞쪽 품목 이름('파라타')을 지킨다. (효소처럼 끝말이 품목이면 그대로)
FORM_TAILS = ("선물세트", "생지", "반죽", "냉동", "세트", "대용량", "소포장", "가정용", "업소용", "밀키트")


def item_core(query: str) -> str | None:
    """'파라타생지' → '파라타'. 끝말이 FORM_TAILS 가 아니면 None."""
    q = re.sub(r"\s+", "", query or "")
    for t in FORM_TAILS:
        if q.endswith(t) and len(q) - len(t) >= 2:
            return q[: -len(t)]
    return None


# 가공·조리 제품 형태 — 찾은 말에 없는데 바꿔 쓸 말에만 붙으면 다른 제품군 (스테이크 → 함박스테이크)
_KIND_SHIFT = re.compile(r"함박|떡갈비|미트볼|돈까스|돈가스|까스|커틀릿|패티|너겟|동그랑땡|소시지|밀키트|도시락")


def other_kind(query: str, alt: str) -> bool:
    """alt 가 query 와 다른 제품군(가공·조리 제품)인가 — '스테이크'→'함박스테이크' True, '스테이크'→'소고기 스테이크' False."""
    return bool(_KIND_SHIFT.search(alt or "")) and not _KIND_SHIFT.search(query or "")


BREAD_QUERY = re.compile(r"([가-힣A-Za-z]{2,10})빵")     # '소금빵'·'파라타빵' (호빵·찐빵·식빵처럼 한 글자 이름은 제외)
BREAD_MIN_HITS = 6


def keeps_head(query: str, alt: str) -> bool:
    core = item_core(query)
    return core is None or core in re.sub(r"\s+", "", alt or "")


def coupang_gaps_siblings(query: str) -> list[str]:
    """2026-11-22 캡슐레이션효소: 끝말이 같은 다른 순위 키워드 (coupang_gaps.sibling_queries)."""
    from app.services.commerce import as_asked, coupang_gaps

    if as_asked.is_raw_food(query):              # 2026-12-24: '블루베리'의 추가 후보에 하스카프베리 영양제
        return []
    try:
        return coupang_gaps.sibling_queries(query)
    except Exception:  # noqa: BLE001 — 순위 파일 문제로 검색을 막지 않는다
        return []


def broaden_on_zero_on() -> bool:
    """0건일 때 넓힌 말 '추가 후보' 칸 (2026-11-25). 끄기: COUPANG_BROADEN_ON_ZERO=off."""
    return (os.environ.get("COUPANG_BROADEN_ON_ZERO") or "on").strip().lower() not in ("off", "0", "false")


def more_on_few_on() -> bool:
    """끄기: COUPANG_MORE_ON_FEW=off."""
    return (os.environ.get("COUPANG_MORE_ON_FEW") or "on").strip().lower() not in ("off", "0", "false")


def _title_key(title: str) -> str:
    return re.sub(r"[\s\W_]+", "", (title or "").lower())


def search_more(query: str, terms: list[str] | None, alts: list[str], fetch: Callable[[str], list[dict]],
                seen: set[str], *, text: str = "", searched_as: str | None = None,
                max_calls: int = MORE_CALLS, tried: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """바꿔 쓸 말로 더 찾기 — (더 찾은 카드, 실제로 상품이 나온 말).  collect(후보가 적을 때)와 대화 '더 찾아보기'가 같이 쓴다.
    같은 관련성·식품 분류·등급 거르기, 냉동은 찾지 않았으면 뺌, seen(키·이름)에 있는 상품은 뺌, 최대 MORE_MAX."""
    from app.services.chat import explain
    from app.services.chat.service import relevant
    from app.services.commerce.nonfood import is_non_food_category

    more_list: list[dict] = []
    more_as: list[str] = []
    seen = set(seen)
    from app.services.commerce import as_asked, coupang_gaps

    for alt in alts[:max_calls]:
        broad = coupang_gaps.is_broaden(searched_as or query, alt) or coupang_gaps.is_broaden(query, alt)
        if tried is not None:           # 2026-11-22: 상품이 안 나온 말도 '써 봄'으로 남겨 다음 '더 찾아보기'에서 다시 부르지 않는다
            tried.append(alt)
        try:
            got_more = fetch(alt)
        except Exception:  # noqa: BLE001 — 더 찾기는 덤: 실패하면 있는 후보만
            log.warning("more search failed: %s", alt)
            break
        keep = list(terms or []) + [alt] + ([searched_as] if searched_as else [])
        got_more = [c for c in got_more if (not terms or relevant(c["title"], keep))
                    and not is_non_food_category(c.get("category"))
                    and (explain.wants_frozen(text) or not explain.is_frozen(c["title"]))]
        got_more, _ = grade_filter(query, got_more)
        got_more = [c for c in got_more if not as_asked.other_tteok(query, c["title"], text)]      # '조랭이떡'에 꿀떡 (2026-12-29)
        added = 0
        for c in got_more:
            k = _title_key(c["title"])
            if c["key"] in seen or k in seen:
                continue
            seen |= {c["key"], k}
            more_list.append(dict(c, more_as=alt, more_broad=broad, more_q=searched_as or query))   # more_q: 12-01 학습용
            added += 1
        if added:
            more_as.append(alt)
        if len(more_list) >= MORE_MAX:
            break
    return more_list[:MORE_MAX], more_as


def fetch_cards(shopping: Callable, q: str, *, query: str, priority: str | None, session_id: str | None,
                limit: int = 10) -> list[dict]:
    """쇼핑 검색 한 번 → 카드 (collect 밖에서 쓰는 더 찾기용).  주 경로 실패면 예외."""
    from app.services.chat import explain
    from app.services.chat.service import item_to_card

    result = shopping(q, priority, session_id) or {}
    if result.get("recommendation_path") == "provider_failed":
        raise RuntimeError("shopping provider failed")
    return [dict(explain.enrich(item_to_card(it, 0), it), _q=query) for it in (result.get("items") or [])[:limit]]


def more_note(alt: str, broad: bool = False) -> str:
    base = f"다른 검색어 '{alt}'(으)로 찾은 추가 후보 — 기존 추천 목록과 함께 정렬하지 않았어요"
    return base + (" · 찾으신 조건보다 넓은 말이라 조건에 맞는지 상품명을 확인해 주세요" if broad else "")


def partial_note(part: str, query: str) -> str:
    return f"상품명에 '{part}'만 있어요 — 찾으신 '{query}'와 다른 상품일 수 있어요 (추천순 아님)"


def partial_cards(query: str, received: list[dict], *, text: str = "") -> list[dict]:
    """2026-11-30: 처음 받은 상품 중 검색어 조각(coupang_gaps.query_parts)이 상품명에 있는 것 — 많이 나온 조각 순, 최대 MORE_MAX.
    식품 분류·냉동(찾지 않았으면 뺌)·등급 거르기는 다른 추가 후보와 같다. 카드에 more_as=조각, more_broad·more_partial 표시."""
    from app.services.chat import explain
    from app.services.commerce import coupang_gaps
    from app.services.commerce.nonfood import is_non_food_category

    pool = [c for c in received if not is_non_food_category(c.get("category"))
            and (explain.wants_frozen(text) or not explain.is_frozen(c["title"]))]
    pool, _ = grade_filter(query, pool)
    parts = coupang_gaps.query_parts(query, [c["title"] for c in pool])
    out: list[dict] = []
    seen: set[str] = set()
    for part in parts:
        for c in pool:
            k = _title_key(c["title"])
            if part in c["title"] and c["key"] not in seen and k not in seen:
                seen |= {c["key"], k}
                out.append(dict(c, more_as=part, more_broad=True, more_partial=True, more_q=query))
    return out[:MORE_MAX]


BROAD_NOTE = "'{alts}'는 찾으신 조건보다 넓은 말이에요 — 조건에 맞는지 상품명과 판매처 표시를 확인해 주세요. "


# ── 2026-11-21 대화 확인(올리브·올리브유·엑스트라 버전)에서 나온 고침 ─────────────────
# '엑스트라 버전'은 '엑스트라버진'(올리브유 등급)의 흔한 오타 — 그대로 찾으면 '와이드핏VER' 신발이 걸린다.
_TYPOS = ((re.compile(r"엑스트라\s*(?:버[전젼진]|virgin)", re.IGNORECASE), "엑스트라버진"),
          (re.compile(r"(?<![가-힣])엑버(?![가-힣])"), "엑스트라버진"))


BAKE_MIN = 3        # 케이크·키트: 종류가 맞는 상품이 이보다 적으면 한 번 더 찾는다


def fix_typos(text: str) -> str:
    for pattern, word in _TYPOS:
        text = pattern.sub(word, text or "")
    return text


# ── 2026-11-22 대화 확인(올리브유 → 엑스트라 버전 → 쿠팡 0건) ─────────────────
# 등급 말: 고객이 엑스트라버진을 찾으면 다른 등급(포마스·퓨어·정제)이라고 적힌 상품은 빼고,
# 등급 표기가 없는 상품은 엑스트라버진 표기 상품이 모자랄 때만 '판매처에서 등급 확인' 말을 붙여 남긴다.
# 2026-12-09 GPT 검토: 표기 변형(엑스트라 버진·Extra Virgin·이탈리아어 Extravergine·스페인어 Virgen Extra)을 같은 등급으로 · '포머스'도 포마스
_GRADE = re.compile(r"엑스트라\s*버진|extra\s*virgin|extra\s*vergine|extravergine|virgen\s*extra|\bEVOO\b", re.IGNORECASE)
_OTHER_GRADE = re.compile(r"포마스|포머스|pomace|퓨어|pure|정제|라이트|light", re.IGNORECASE)
GRADE_WORD = "엑스트라버진"
GRADE_UNKNOWN_NOTE = {"text": "상품명에 '엑스트라버진' 표기가 없어요 — 등급은 판매처에서 확인해 주세요", "basis": "mall"}


# 2026-12-07 (사용자 메모 '구운 대구 슬라이스' — 어포 간식과 생선 필렛은 상품명이 비슷하다): 검색어가 수산물의 가공 형태
#   ('구운 대구 슬라이스'·'오징어채'·'고등어 통조림')면 상품명에 가공 형태 표기가 없는 상품(원물 필렛·생물)은 뺀다.
#   검색어에 가공 표기가 없으면('대구 필렛') 그대로 — 원물을 찾는 손님에게 간식을 빼는 일은 하지 않는다.
def processed_seafood_filter(query: str, cards: list[dict]) -> list[dict]:
    from app.services.commerce import use_fit
    from app.services.trends.forecast import fish_price

    q = use_fit.plain(query)        # 2027-01-02: '볶음용 멸치'·'튀김용 새우'는 요리가 아니라 재료다 — 쓰임을 가공 표기로 읽지 않는다
    if not fish_price.is_processed(q) or not any(w in q.replace(" ", "") for w, *_ in fish_price.FISH + SEAFOOD_EXTRA):
        return cards
    kept = [c for c in cards if fish_price.is_processed(c.get("title") or "")]
    return kept if kept else cards           # 모두 빠지면 원래대로 (0건보다 낫고, 관련성 거르기는 이미 지남)


# 2026-12-15 GPT 검토(파스키에 PDF): '팬케이크'를 찾았는데 팬케이크 **믹스 가루**와 완제품을 같은 기준으로 견줬다 —
#   완제품 이름(팬케이크·와플…)을 찾고 믹스·가루·직접 만들기를 말하지 않았으면, 완제품이 하나라도 있을 때 믹스는 뺀다.
_FINISHED = re.compile(r"(?:팬케이크|핫케이크|와플|크레페|머핀|브라우니|스콘|마들렌|카스텔라|카스테라)$")
_MIX_TITLE = re.compile(r"믹스|가루|파우더|프리믹스|반죽용")
_WANTS_MIX = re.compile(r"믹스|가루|파우더|반죽|만들|굽는\s*재료|직접")


def finished_vs_mix(query: str, text: str, cards: list[dict]) -> list[dict]:
    if not _FINISHED.search(re.sub(r"\s+", "", query or "")) or _WANTS_MIX.search(text or ""):
        return cards
    kept = [c for c in cards if not _MIX_TITLE.search(c.get("title") or "")]
    if kept and len(kept) < len(cards):
        from app.services.chat import turn_metrics

        turn_metrics.note("mix_dropped", len(cards) - len(kept))
        return kept
    return cards


SEAFOOD_EXTRA = [(w,) for w in ("명태", "황태", "먹태", "노가리", "쥐치", "연어", "참치", "새우", "한치", "꼴뚜기", "멸치", "가자미")]


def retry_queries(query: str, *, purpose: str = "zero") -> list[str]:
    """다시 찾을 말 — 등급 말이면 ['엑스트라 버진 올리브유', '올리브유'], 아니면 바꿔 쓸 말 표
    (data/query_synonyms.csv, 2026-11-22 일반화 — app/services/commerce/coupang_gaps.py).
    purpose zero(쿠팡 0건 — 찾은 상품이 추천 후보) 는 범위 넓힌 말(broaden) 을 쓰지 않고, few('추가 후보' 칸) 만 쓴다."""
    from app.services.commerce import coupang_gaps

    return coupang_gaps.retry_queries(query, purpose=purpose)


def grade_filter(query: str, cards: list[dict]) -> tuple[list[dict], dict | None]:
    """엑스트라버진을 찾을 때 — (남길 카드, {'stated': n, 'unknown': n, 'dropped': n}). 등급 말이 없으면 그대로."""
    if not _GRADE.search(query or ""):
        return cards, None
    stated = [c for c in cards if _GRADE.search(c.get("title") or "")]
    others = [c for c in cards if not _GRADE.search(c.get("title") or "")
              and not _OTHER_GRADE.search(c.get("title") or "")]
    dropped = len(cards) - len(stated) - len(others)
    keep_unknown = len(stated) < 2               # 표기 상품이 둘 이상이면 표기 없는 상품은 보여 주지 않는다
    unknown = [dict(c, grade_note=GRADE_UNKNOWN_NOTE) for c in others] if keep_unknown else []
    # 2026-11-22 외부 검토 2: 표기 없는 상품은 견주는 후보에 섞지 않고 '등급 확인 필요' 칸으로 따로 (요청 등급을 만족한다고
    # 보지 않음).  반환 카드는 표기 상품만, 표기 없는 상품은 info['unknown_cards'].
    return stated, {"stated": len(stated), "unknown": len(unknown), "unknown_cards": unknown,
                    "dropped": dropped + len(others) - len(unknown)}


# 2026-12-09 GPT 검토(올리브유 첫 목록): 압착·퓨어·포마스가 같은 조건 상품처럼 가격순으로 섞였다 — 등급을 말하지 않은
# '올리브유' 검색이면 카드마다 상품명의 등급 표기를 한 줄로, 섞였으면 머리 안내 한 줄. 후보·순서는 그대로.
_OLIVE_OIL = re.compile(r"올리브\s*(?:유|오일)")
_GRADE_LINES = (
    (_GRADE, "엑스트라버진", "상품명 등급 표기 '엑스트라버진' (판매자 표기)"),
    (re.compile(r"포마스|포머스|pomace", re.IGNORECASE), "포마스",
     "상품명 등급 표기 '포마스' — 올리브를 짜고 남은 찌꺼기에서 뽑아 정제한 기름이 바탕이라 엑스트라버진과 다른 등급이에요"),
    (re.compile(r"퓨어|pure", re.IGNORECASE), "퓨어",
     "상품명 등급 표기 '퓨어' — 정제 올리브유에 버진 올리브유를 섞은 등급이라 엑스트라버진과 달라요"),
)


def _item_base(q: str) -> str:
    """등급 말·용량을 뗀 품목 이름 ('엑스트라버진 올리브유 500ml' → '올리브유')."""
    q = _GRADE.sub(" ", q or "")
    q = re.sub(r"\d+(?:\.\d+)?\s*(?:ml|mL|L|l|g|kg)\b", " ", q)
    return " ".join(q.split())


def olive_grade(title: str) -> tuple[str, str]:
    for rx, name, line in _GRADE_LINES:
        if rx.search(title or ""):
            return name, line
    return "표기 없음", "상품명에 등급(엑스트라버진·퓨어·포마스) 표기가 없어요 — 등급은 판매처에서 확인해 주세요"


GRADE_ORDER = ("엑스트라버진", "퓨어", "포마스", "표기 없음")


def grade_choose(query: str, cards: list[dict], budget, text: str) -> dict | None:
    """2026-12-09 사용자 결정(GPT 검토 '등급이 섞인 올리브유를 한 가격순으로 묶음'): 등급을 말하지 않은 올리브유 검색에서
    상품명 등급 표기가 둘 이상 섞이면 **등급별로 따로 견준다** — 역할(상품가 최저 등)·순서는 같은 등급 안에서만.
    칸 순서는 엑스트라버진 → 퓨어 → 포마스 → 표기 없음. 하나뿐이면 None (기존 그대로)."""
    from app.services.chat import explain

    if not _OLIVE_OIL.search(query or "") or _GRADE.search(query or "") or _OTHER_GRADE.search(query or ""):
        return None
    by: dict[str, list[dict]] = {}
    for c in cards:
        by.setdefault(olive_grade(c.get("title") or "")[0], []).append(c)
    if len(by) < 2:
        return None
    groups, picks, others, parts = [], [], [], []
    for g in GRADE_ORDER:
        if g not in by:
            continue
        part = explain.choose(by[g], budget=budget, ask=text)
        for c in part["picks"]:                 # 2026-12-09 사용자 PDF: 칸 안에 하나뿐인데 '조건에 맞는 후보가 이 상품 하나'
            for w in c.get("why") or []:
                if isinstance(w, dict) and w.get("text") == "조건에 맞는 후보가 이 상품 하나예요":
                    w["text"] = f"이 칸({'등급 표기 없음' if g == '표기 없음' else g + ' 표기'})의 후보가 이 상품 하나예요 — 다른 칸과는 견주지 않았어요"
        parts.append(part)
        picks += part["picks"]
        others += part["others"]
        groups.append({"grade": g, "picks": [c["key"] for c in part["picks"]], "others": [c["key"] for c in part["others"]]})
    ordered = [c for g in groups for k in g["picks"] + g["others"] for c in picks + others if c["key"] == k]
    for rank, c in enumerate(sorted(ordered, key=lambda c: bool(c.get("over_budget"))), 1):     # 예산 밖은 맨 뒤 칸
        c["rank"] = rank
    first = parts[0]
    return dict(first, picks=picks, others=others, pool=len(cards), total=sum(p.get("total") or 0 for p in parts),
                budget_miss=all(p.get("budget_miss") for p in parts),
                bulk_held=sum(p.get("bulk_held") or 0 for p in parts), amount_miss=None, grade_groups=groups)


def olive_grades(query: str, cards: list[dict], *, annotate: bool = True) -> str | None:
    """올리브유 검색(등급 말 없음)이면 카드 why 에 등급 표기 줄을 붙이고, 등급이 섞였으면 머리 안내 문장을 돌려준다."""
    if not _OLIVE_OIL.search(query or "") or _GRADE.search(query or "") or _OTHER_GRADE.search(query or ""):
        return None
    counts: dict[str, int] = {}
    for c in cards:
        name, line = olive_grade(c.get("title") or "")
        counts[name] = counts.get(name, 0) + 1
        if annotate and not any(line == (w.get("text") if isinstance(w, dict) else w) for w in c.get("why") or []):
            c["why"] = (c.get("why") or []) + [{"text": line, "basis": "mall"}]
    if len(counts) < 2:
        return None
    order = ["엑스트라버진", "퓨어", "포마스", "표기 없음"]
    mix = " · ".join(f"{k} {counts[k]}" for k in order if counts.get(k))
    return (f"올리브유 후보에 등급이 섞여 있어 **등급별로 나눠** 각각 견줬어요 (상품명 표기: {mix}) — 등급마다 원료·가공이 달라 "
            "서로 다른 칸끼리는 가격을 견주지 않았어요. '엑스트라 버진'처럼 등급을 말씀하시면 그 등급만 다시 골라 드려요")


def _ro(word: str) -> str:
    """받침에 맞는 '로/으로' ('포켓빵으로' · '사과로' · '귤로')."""
    ch = (word or " ").strip()[-1:] or " "
    if not ("가" <= ch <= "힣"):
        return "로"
    jong = (ord(ch) - 0xAC00) % 28
    return "로" if jong in (0, 8) else "으로"


def search_note(query: str, searched_as: str | None, grade: dict | None) -> str | None:
    """다시 찾았거나 등급으로 거른 경우 고객에게 한 줄."""
    from app.services.commerce import coupang_gaps
    parts = []
    bare = bool(_GRADE.search(query or "")) and not _GRADE.sub(" ", query or "").strip()
    if searched_as and bare:
        # 2026-11-22 외부 검토 2: 품목 없이 등급 말만 — 어떻게 해석했는지 밝힌다
        parts.append(f"'{query}'만 말씀하셔서 **엑스트라버진 올리브유**를 찾는 것으로 보고 '{searched_as}'로 찾았어요")
    elif searched_as and re.search(r"\d\s*(?:ml|L)$", searched_as) and not re.search(r"\d\s*(?:ml|L)", query or ""):
        # 2026-12-08 (사용자): '쿠팡이 ~주지 않아'는 탓하는 말 — 다른 안내 줄과 같이 확보하지 못한 사실만
        parts.append(f"'{query}' 검색에서 맞는 후보를 확보하지 못해 용량을 붙인 '{searched_as}'{_ro(searched_as)}도 찾았어요 "
                     "(용량은 상품마다 달라요)")
    elif searched_as and (pair := coupang_gaps.similar_pair(query, searched_as)):
        parts.append(f"쿠팡에서 '{pair[0]}'로는 상품이 나오지 않아 비슷한 말 **'{pair[1]}'**(으)로 보고 찾았어요 "
                     "— 찾으시던 상품이 맞는지 확인해 주세요")
    elif searched_as and searched_as != query and " " not in query and query.endswith(searched_as):
        parts.append(f"상품명에 **'{query}'**라고 적힌 상품은 찾지 못해서, 같은 종류인 **'{searched_as}'**{_ro(searched_as)} 찾았어요. "
                     "찾으시던 상품이 맞는지 이름을 확인해 주세요")
    elif searched_as:
        # 2026-12-08 GPT 검토: '쿠팡이 맞는 상품을 주지 않아'는 탓하는 말 — 확보하지 못한 사실만, 조사도 받침에 맞게
        parts.append(f"'{query}' 검색에서 맞는 후보를 확보하지 못해 '{searched_as}'{_ro(searched_as)}도 찾았어요")
    if grade and grade["stated"]:
        parts.append(f"상품명에 엑스트라버진 표기가 있는 상품 {grade['stated']}개만 견줬어요")
    elif grade:
        parts.append("이번에 받은 쿠팡 검색 결과에서는 상품명으로 엑스트라버진 등급을 확인할 후보를 얻지 못했어요")
    if grade and grade.get("unknown"):
        parts.append(f"표기가 없는 상품 {grade['unknown']}개는 '등급 확인 필요' 칸에 따로 두었어요")
    if grade and grade["dropped"]:
        parts.append(f"포마스·퓨어 등 다른 등급이거나 등급 표기가 없는 상품 {grade['dropped']}개는 뺐어요")
    return " · ".join(parts) or None


# '생'으로 시작하지만 '생 ○○'(날것)이 아닌 낱말 — 붙여 쓴 '생올리브'를 볼 때 뺀다
_SAENG_WORDS = frozenset({"생강", "생수", "생크림", "생크림케이크", "생선", "생일", "생맥주", "생막걸리", "생면", "생라면",
                          "생김", "생강차", "생강청", "생활", "생산", "생산지", "생과일주스", "생크림빵", "생초콜릿"})


def fresh_request(text: str, query: str) -> str | None:
    """'생 올리브'·'생올리브'·'생 연어' — '생' 뒤의 품목 (없으면 None).
    2026-11-21 (2차 확인): 붙여 쓴 '생올리브'도 본다. '생수'·'생크림'·'생강'·'생일' 같은 낱말과 한 글자 품목('생닭')은 보지 않는다."""
    m = re.search(r"(?:^|\s)생\s+([가-힣A-Za-z]{1,15})", text or "")
    if m:
        item = m.group(1)
        return item if item in (query or "") else None
    for tok in re.split(r"\s+", text or ""):
        tok = re.sub(r"(을|를|은|는|이|가|도|만)$", "", tok) if len(tok) > 3 else tok
        if tok.startswith("생") and len(tok) >= 3 and tok not in _SAENG_WORDS and re.fullmatch(r"[가-힣]+", tok):
            return tok[1:] if tok in (query or "") else None
    return None


def _says_fresh(title: str, item: str) -> bool:
    return bool(re.search(r"생\s*" + re.escape(item) + r"|생물|생과|fresh", title or "", re.IGNORECASE))


def fresh_note(item: str) -> str:
    return (f"상품명에 '생 {item}' 표기가 있는 상품이 없어요 · 아래 후보는 절임·가공 등 다른 형태일 수 있으니 "
            f"상품명과 판매처 표시를 확인해 주세요")


# ── 공통 모델로 투영 ───────────────────────────────────────

def _int(v) -> int | None:
    try:
        return None if v is None else int(round(float(v)))
    except (TypeError, ValueError):
        return None


def _reasons(card: dict) -> list[ScoreReason]:
    out = []
    for w in card.get("why") or []:
        if isinstance(w, dict) and w.get("text"):
            out.append(ScoreReason(text=str(w["text"]), basis=str(w.get("basis") or "")))
        elif isinstance(w, str) and w:
            out.append(ScoreReason(text=w, basis=""))
    if not out and card.get("reason"):
        out.append(ScoreReason(text=str(card["reason"]), basis="source"))
    return out


def _exact(value) -> str:
    """근거 값 문자열 — 반올림 없이 (p38: ':g' 형식은 유효숫자 6자리로 반올림)."""
    from decimal import Decimal

    d = Decimal(repr(float(value)))
    return format(d.normalize(), "f") if d != 0 else "0"


def _evidence(card: dict, item: dict | None) -> list[Evidence]:
    from app.services.chat import explain

    ev: list[Evidence] = []
    mall = card.get("mall") or None
    src = card.get("weight_source")
    if card.get("weight_g"):
        # 2026-11-03 p31: 숫자 일치로 추정하지 않고 explain.enrich 가 기록한 실제 출처(weight_source)를 쓴다
        raw = None
        if src == "title":
            method, source = "title_parse", "상품명 표기"
        elif src == "title_bonus_paid":       # 2026-12-06: '400g 사면 100g 증정 총 500g' → 산 양 400g
            method, source = "title_parse", "상품명 표기 (산 양 — 증정분은 조건 확인 필요라 빼고 계산)"
            raw = ", ".join(card.get("weight_found") or []) or None
        elif src == "title_multiplied":       # p32: '500g x 2' → 1000g (계산식을 원문으로 남김)
            method, source, raw = "title_parse", f"상품명 표기 {card.get('weight_formula')} 계산", card.get("weight_formula")
        elif src == "upstream":
            method, source = "unknown", "상위 추천 결과 weight_g (DB 대체 경로 snapshot)"
        else:
            method, source = "unknown", "중량 출처 기록 없음"
        ev.append(Evidence(field="weight_g", value=_exact(card["weight_g"]), unit="g", method=method,
                           source=source, raw_text=raw))
    elif src == "title_multiply_unclear":
        # p34: 소수 수량·여러 번 곱하기 — 일부만 계산하지 않고 쓰지 않는다
        ev.append(Evidence(field="weight_g", value=None, unit="g", method="title_parse", status="conflict",
                           source="곱하기 표기 해석 불가 (소수 수량·여러 번 곱하기)",
                           raw_text=", ".join(card.get("weight_found") or []) or None))
    elif src == "title_count_unclear":
        # p33: '100g 10팩' — 개당 중량인지 전체 중량인지 표기가 없어 쓰지 않는다
        ev.append(Evidence(field="weight_g", value=None, unit="g", method="title_parse", status="conflict",
                           source="총중량 불명확 (개당·전체 중량 표기 없음)",
                           raw_text=", ".join(card.get("weight_found") or []) or None))
    elif src == "title_bonus":
        # 2026-11-11: 증정분 표기('3kg+1kg', '1kg 증정', '1+1') — 증정 조건을 상품명만으로 알 수 없어 중량을 쓰지 않는다
        ev.append(Evidence(field="weight_g", value=None, unit="g", method="title_parse", status="conflict",
                           source="상품명에 증정분 표기 (증정 조건 확인 필요 — 100g당 계산 안 함)",
                           raw_text=", ".join(card.get("weight_found") or []) or None))
    elif src == "title_yield":
        # 2026-12-04: '원물 1kg → 손질 후 350g' — 옵션이 아니라 수율. 받는 양이 '약'이라 100g당 계산 안 함
        ev.append(Evidence(field="weight_g", value=None, unit="g", method="title_parse", status="conflict",
                           source="원물(손질 전) 무게와 손질 후 받는 양 표기 (받는 양이 약 — 100g당 계산 안 함)",
                           raw_text=", ".join(card.get("weight_found") or []) or None))
    elif src == "page_options_unclear":
        # 2026-12-08: 같은 상품 페이지에 같은 상품명·다른 가격 항목 — 상품명의 중량이 어느 가격의 것인지 모른다
        ev.append(Evidence(field="weight_g", value=None, unit="g", method="title_parse", status="conflict",
                           source="같은 상품명으로 가격이 다른 항목이 있어 상품명 중량이 이 가격의 것인지 모름 (100g당 계산 안 함)"))
    elif src == "title_ambiguous":
        # p32: 상품명에 서로 다른 중량이 여러 개(옵션 목록) → 어느 옵션 가격인지 몰라 중량을 쓰지 않는다
        found = card.get("weight_found") or []
        ev.append(Evidence(field="weight_g", value=None, unit="g", method="title_parse", status="conflict",
                           source="상품명에 중량 여러 개 (옵션 목록 — 가격이 어느 옵션인지 모름)",
                           raw_text=", ".join(found) or None))
    if card.get("volume_ml"):
        # 2026-11-12: 액체 용량 — 상품명 표기 (곱하기·'용량, 수량' 표기는 계산식을 원문으로)
        ev.append(Evidence(field="volume_ml", value=_exact(card["volume_ml"]), unit="ml", method="title_parse",
                           source=(f"상품명 표기 {card['volume_formula']} 계산" if card.get("volume_formula")
                                   else "상품명 표기"), raw_text=card.get("volume_formula")))
    if card.get("unit_count"):
        scope = explain.unit_scope(card.get("title") or "")
        if scope["clear"]:
            ev.append(Evidence(field="unit_count", value=str(card["unit_count"]), unit="개", method="title_parse",
                               source="상품명 표기"))
        else:
            # p39: 옵션 목록·소수/여러 번 곱하기·서로 다른 개수 — 가격이 어느 구성의 것인지 몰라 개수를 쓰지 않는다
            ev.append(Evidence(field="unit_count", value=None, unit="개", method="title_parse", status="conflict",
                               source="개수 적용 범위 불명확 (옵션 목록 등 — 가격이 어느 구성인지 모름)",
                               raw_text=", ".join(scope["found"]) or None))
    if card.get("rocket") is not None:
        ev.append(Evidence(field="rocket", value=str(card["rocket"]).lower(), method="api", source=mall))
    if card.get("free_shipping") is not None:
        ev.append(Evidence(field="free_shipping", value=str(card["free_shipping"]).lower(), method="api", source=mall))
    # 출처 미확인. 상위 순서/DB fallback의 간접 소비 여부는 별도이며 이 projection은 차단을 보장하지 않는다.
    item = item or {}
    for name in ("rating", "review_count"):
        if item.get(name) not in (None, "", 0):
            ev.append(Evidence(field=name, value=str(item[name]), method="unknown", source=mall))
    if card.get("partner"):
        ev.append(Evidence(field="price", value=str(card.get("price")), unit="원", method="partner_feed",
                           source=card["partner"], collected_at=card.get("seen_at")))
    u = card.get("ucp") if isinstance(card.get("ucp"), dict) else None
    if u:
        # p47: UCP 판매자 값 — 가격·판매자 단위가격·고지를 출처와 함께 보존 (표시만, 비교·점수 차단)
        host, seen = u.get("host"), u.get("seen_at") or card.get("seen_at")
        ev.append(Evidence(field="price", value=str(card.get("price")), unit="원", method="ucp_catalog",
                           source=host, collected_at=seen, raw_text=u.get("note")))
        sup = card.get("seller_unit_price")
        if isinstance(sup, dict):
            ref = sup.get("reference") or {}
            ev.append(Evidence(field="seller_unit_price", value=str(sup.get("amount")),
                               unit=f"원/{ref.get('value')}{ref.get('unit')}(scale {ref.get('scale', 0)})",
                               method="ucp_catalog", source=host, collected_at=seen, raw_text=sup.get("text")))
        for text in u.get("disclosures") or []:
            ev.append(Evidence(field="disclosure", value=text, method="ucp_catalog", source=host, collected_at=seen))
    if card.get("affiliate_program") == policies.CONNECT_PROGRAM:
        ev.append(Evidence(field="price", value=str(card.get("price")), unit="원", method="registry",
                           source="쇼핑커넥트 등록부"))
    # 2026-11-03 p29: 용도별 판정을 붙인다 (판정 규칙은 policies.decide_usage 한 곳)
    compare_ok = card.get("partner_mode") == "compare"
    out = [policies.with_usage(e, partner_compare_allowed=compare_ok) for e in ev]
    if card.get("partner") and card.get("pid"):
        # p36: 업체 상품은 확인 기록표(data/partners/verified_values.csv)에 적힌 값만 '검증됨'
        from app.services.partners import verification

        records = verification.load()
        if records:
            out = [verification.apply(e, card["partner"], card["pid"], records=records) for e in out]
    return out


UPSTREAM_SCORE_FIELDS = ("score", "final_score", "v8_final_score", "v7_final_score",
                         "final_recommendation_score", "adaptive_score")


def _finite_score(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def to_item(card: dict, section: str, item: dict | None = None,
            recommendation_path: str | None = None) -> ShoppingItem:
    from app.services.chat import explain

    key = card.get("key") or explain.card_key(card)
    merchant = card.get("source")
    if merchant in (None, "", "판매처", card.get("mall")):
        merchant = None
    if card.get("partner"):
        link_type = "partner"
    elif card.get("affiliate"):
        link_type = "affiliate"
    else:
        link_type = "direct"
    item = item or {}
    engine_score = item.get("final_score", item.get("v8_final_score"))
    upstream_scores = {name: number for name in UPSTREAM_SCORE_FIELDS
                       if (number := _finite_score(item.get(name))) is not None}
    fallback_used = ({"canonical_provider": False, "db_fallback": True}.get(recommendation_path)
                     if item else None)
    upstream_rank = item.get("rank")
    if isinstance(upstream_rank, bool) or not isinstance(upstream_rank, int):
        upstream_rank = None
    return ShoppingItem(
        section=section,
        product=Product(product_id=card.get("pid"), key=key, title=card.get("title") or "",
                        image_url=policies.safe_url(card.get("image")), weight_g=card.get("weight_g"),
                        volume_ml=card.get("volume_ml"),
                        unit_count=card.get("unit_count"), seller_claims=list(card.get("seller_claims") or [])),
        offer=Offer(platform=str(card.get("mall") or ""), merchant=merchant,
                    product_url=policies.safe_url(card.get("url")), price_krw=_int(card.get("price")) or 0,
                    shipping_krw=_int(card.get("shipping_fee")), total_krw=_int(card.get("total")),
                    per100g_krw=_int(card.get("per100g")), per100ml_krw=_int(card.get("per100ml")),
                    per_unit_krw=_int(card.get("per_unit")),
                    rocket=card.get("rocket"), free_shipping=card.get("free_shipping"),
                    shipping_status=card.get("shipping_status"), link_type=link_type,
                    affiliate_program=card.get("affiliate_program"), opens_directly=bool(card.get("direct")),
                    seen_at=card.get("seen_at")),
        score=ScoreDetail(rank=int(card.get("rank") or 0), role=card.get("role"), role_label=card.get("role_label"),
                          reasons=_reasons(card), engine=ENGINE if section in ("picks", "others") else section,
                          engine_score=_finite_score(engine_score), upstream_scores=upstream_scores,
                          upstream_rank=upstream_rank, fallback_used=fallback_used),
        evidence=_evidence(card, item),
        price_reference=card.get("market_ref"),
    )


def search_products(req: SearchRequest, *, shopping: Callable, keyword_extractor: Callable | None = None,
                    nlu_parse: Callable | None = None, annotate_prices: bool = True,
                    request_id: str | None = None, allow_preview: bool | None = None,
                    extra_cards: Callable | None = None) -> CommerceResult:
    from app.services.ai import dataset as _dataset
    from app.services.privacy import pii

    # 2026-11-22 (검토 의견 3): MCP·검색 서비스 경로도 입력에서 가린 일이 있으면 이 요청은 학습 데이터에 담지 않는다
    token = _dataset.PII_SEEN.set(_dataset.PII_SEEN.get() or bool(pii.mask(req.text or "")[1]))
    try:
        got = collect(req, shopping=shopping, keyword_extractor=keyword_extractor, nlu_parse=nlu_parse,
                      annotate_prices=annotate_prices, allow_preview=allow_preview, extra_cards=extra_cards)
    finally:
        _dataset.PII_SEEN.reset(token)
    raw, picked = got["raw"], got["picked"]
    items: list[ShoppingItem] = []
    if picked:
        items += [to_item(c, "picks", raw.get(c["key"]), got["recommendation_path"]) for c in picked["picks"]]
        items += [to_item(c, "others", raw.get(c["key"]), got["recommendation_path"]) for c in picked["others"]]
    items += [to_item(c, "partner_list") for c in got["partner_list"]]
    items += [to_item(c, "frozen_list") for c in got["frozen_list"]]
    items += [to_item(c, "connect") for c in got["connect"]]

    items += [to_item(c, "more_list") for c in got.get("more_list") or []]
    items += [to_item(c, "grade_unknown") for c in got.get("grade_unknown") or []]
    warnings = [CHECK_AT_MALL]
    from app.services.chat.explain import amount_miss_note
    from app.services.commerce import asked_for

    if got.get("fresh_miss"):                                               # 2026-11-21: '생 올리브'
        warnings.append(got["fresh_miss"] + ".")
    if got.get("search_note"):                                              # 2026-11-22: '엑스트라버진 올리브유'
        warnings.append(got["search_note"] + ".")
    if picked and (note := amount_miss_note(picked.get("amount_miss"))):   # 2026-11-21: 말씀하신 양이 없으면 없다고
        warnings.append(note + ".")
    if picked and picked["budget_miss"]:
        warnings.append(f"예산 {got['budget']['label']} 안에 드는 후보가 없어 가격이 낮은 순으로 보여 줍니다.")
    if got["preview"]:
        warnings.append(PREVIEW_WARNING)
    if picked and any(c.get("ucp") for c in picked["picks"] + picked["others"]):
        warnings.append("UCP 판매처 가격은 카탈로그 값이에요 — 판매처 결제 화면 가격이 기준이고, 판매자 단위가격은 "
                        "다른 판매처와 견주지 않았어요.")
    if got["picked"] and got["picked"].get("bulk_held"):
        warnings.append(f"대용량 상품 {got['picked']['bulk_held']}개는 업소·대가족용으로 보고 추천에서 뺐어요 (요청하면 함께 견줌).")
    if got["frozen_list"]:
        warnings.append(f"냉동 상품 {len(got['frozen_list'])}개는 보관 방법이 달라 따로 두었어요 (같은 기준으로 견주지 않음).")
    if got["connect"]:
        warnings.append("쇼핑커넥트 등록 상품은 위 후보와 같은 기준으로 견주지 않았고, 가격은 등록 시점 값이에요.")
    warnings += selection_audit(items)

    followup = None
    if picked and not got["budget"]:
        followup = Followup(kind="budget", question="예산이 있으면 알려 주세요. 예: 3만원 이하, 5만원 정도, 10만원대")

    errors = [got["error"]] if got["error"] else []
    if errors and items:
        status = "partial"
    elif errors:
        status = "error"
    elif items:
        status = "ok"
    else:
        status = "empty"
    programs = [i.offer.affiliate_program for i in items if i.offer.link_type == "affiliate"]
    return CommerceResult(
        request_id=request_id or str(uuid.uuid4()), status=status, items=items, followup=followup,
        warnings=warnings if items else ([asked_for.none_note(got["origin"], got["query"]) + "."] if got.get("origin") else
                                         [f"{got['brand_miss']['brand']} 상품은 쿠팡 검색에서 찾지 못했어요. "
                                          "다른 브랜드 상품으로 바꿔 보여 드리지 않았어요."] if got.get("brand_miss") else []),
        disclosure=policies.disclosure_for(programs),
        provenance=Provenance(sources=sorted({i.offer.platform for i in items if i.offer.platform}), engine=ENGINE,
                              recommendation_path=got["recommendation_path"], preview_data=bool(got["preview"]),
                              query=got["query"], terms=got["terms"]),
        errors=errors)


AUDITED_ROLES = {"value": "가성비", "ample": "넉넉한 양"}
COMPARED_SECTIONS = ("picks", "others")


def _weight_not_comparable(item: ShoppingItem) -> bool:
    weight = next((e for e in item.evidence if e.field == "weight_g"), None)
    if weight is None:
        return False
    decision = next((d for d in weight.usage if d.use == "price_compare"), None)
    return decision is None or decision.verdict not in ("allow", "allow_labelled")


def selection_audit(items: list[ShoppingItem]) -> list[str]:
    """기록과 실제 선택의 차이를 드러낸다 (p30, p31 보완) — 선택을 바꾸지는 않는다.

    explain.choose 는 Evidence.usage 를 읽지 않는다.  중량으로 정한 역할(가성비·넉넉한 양)이 있을 때,
    고른 상품뿐 아니라 함께 견준 후보(picks·others) 중 가격 비교 허용 전 중량이 있으면 경고한다
    — 그 후보의 100g당 가격이 비교 기준에 들어갔을 수 있기 때문이다."""
    compared = [i for i in items if i.section in COMPARED_SECTIONS]
    roles = [i for i in compared if i.score.role in AUDITED_ROLES]
    if not roles:
        return []
    bad = [i for i in compared if _weight_not_comparable(i) and i.offer.per100g_krw is not None]
    if not bad:
        return []
    names = ", ".join(i.product.title for i in bad[:3]) + (f" 외 {len(bad) - 3}개" if len(bad) > 3 else "")
    used = ", ".join(f"'{AUDITED_ROLES[i.score.role]}'" for i in roles)
    return [f"{used} 선택에 견준 후보 중 중량 출처가 확인되지 않은 상품이 있어요 ({names}). 선택은 바꾸지 않았어요."]


def audit_cards(cards: list[dict]) -> list[str]:
    """화면용 카드(picks+others)에 같은 감사를 적용 — REST 경고 블록용."""
    return selection_audit([to_item(c, "picks" if c.get("role") else "others") for c in cards])
