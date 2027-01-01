"""Conversation API used by the React ui_ux front end.

    POST /api/chat           {session_id, message | answers | chip} → {session_id, stage, blocks}
    GET  /api/trend-examples → 홈 화면 예시 질문 (최신 trend_examples_*.json)
    GET  /api/recipe/easy    ?recipe_id=&key=  → 쉽게 보기 / AI image when ready (read-only polling)
    GET  /api/recipe/image   ?recipe_id=&v=    → stored AI dish image (read-only)
    GET  /go/{sid}/{rank}    click log + redirect to a product shown in that session
    GET  /go/{sid}/k/{key}   same, by the card's key (cards of earlier questions keep their own product)
    GET  /go/s/{owner}/{key} same, for a product in the 관심 상품 보관함
    GET  /go/q/{sid}/{lid}   쿠팡 검색 결과 링크 (2026-11-22, 상품 아님 — selected_section=search_link)
    GET  /api/chat/saved     ?owner=&session_id= → 관심 상품 + 최근 본 상품
    POST /api/chat/saved     {owner, session_id, key, on} → ♡ 담기/빼기 (서버가 보여 준 후보에서만 복사)
    POST /api/chat/ocr       사진 1장(multipart 'file') → 읽은 값 블록 (2026-12-10 · 저장하지 않음)

No secret is sent to the browser: the DeepSeek key stays in the server
environment and is only read by app.services.nlu.LLMClient.
"""
from __future__ import annotations

import logging
import os
import threading
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from app.services.chat.service import ChatService, engine_db

log = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])

_service: ChatService | None = None
_lock = threading.Lock()


class ChatIn(BaseModel):
    session_id: str | None = Field(None, max_length=64)
    message: str | None = Field(None, max_length=500)
    answers: dict[str, str] | None = None
    chip: str | None = Field(None, max_length=200)
    # 2026-11-01: 관심 상품 보관함 id (브라우저별, '새 대화'를 눌러도 유지)
    owner: str | None = Field(None, max_length=64)
    # 2026-11-12: 첫 화면(지난 메시지가 안 보임)에서 보낸 질문 — 이전 레시피·되묻기 맥락을 닫는다
    fresh: bool = False
    # 2026-12-10: 화면이 보낼 때마다 만드는 요청 번호 — [다시 시도]는 같은 번호 (app/api/request_once.py)
    message_id: str | None = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_-]{8,64}$")
    # 2026-12-12 화면 개편 ③: AI 조리 질문 버튼의 질문 표지 {qid, dish, round} — 서버가 지금 상담과 맞는지 확인
    ask_ref: dict[str, str | None] | None = None
    # 2026-12-17: 상품 카드 [이 상품 질문]으로 고른 상품 key — 서버가 이 대화에서 보여 준 상품인지 확인
    about: str | None = Field(None, max_length=32)
    # 2026-12-21: '지금 뜨는 식품' 화면에서 물었을 때 그 화면에 보이던 식품 수 — '더 알려 줘'가 그 목록에 이어지게
    seen_hot: int | None = Field(None, ge=1, le=20)
    # 2026-12-15 사용자 화면 기록: 재료 행 버튼(있어요·없어요·부족해요·충분해요·양)은 기록만 — 상품을 찾지 않는다.
    #   상품은 모든 재료를 정했을 때 화면이 한 번 '부족한 재료 상품 보여줘'로 부탁한다
    record_only: bool = False
    # 2026-12-28 카드 효과 세기: 첫 화면 카드를 눌러 보낸 질문인지 — 답에는 영향을 주지 않는다 (measure/cards.py)
    card: bool = False
    # 2027-01-01: 동의한 손님의 생활 패턴을 여는 값 (chat/habit.py) — 동의한 브라우저만 보낸다
    habit: str | None = Field(None, max_length=64)


class CardsSeenIn(BaseModel):
    questions: list[Annotated[str, Field(max_length=200)]] = Field(..., max_length=8)


class ClickIn(BaseModel):
    session_id: str = Field(..., max_length=64)
    rank: int = Field(..., ge=1, le=200)
    url: str = Field(..., max_length=2000)


class SavedIn(BaseModel):
    owner: str = Field(..., max_length=64)
    session_id: str | None = Field(None, max_length=64)
    key: str = Field(..., max_length=32)
    on: bool = True


def _deepseek_ready() -> bool:
    return bool((os.getenv("DEEPSEEK_API_KEY") or "").strip() and (os.getenv("DEEPSEEK_MODEL") or "").strip())


def build_default_service() -> ChatService:
    from app.services.nlu.food_nlu import load_food_nlu
    from app.services.recipe_chat.service import RecipeChat
    from app.services.recipe_session.direct_stock_chat import interpret

    from app.services.recipe_chat import ai_image, easy_view
    from app.services.recipe_chat.catalog_store import CatalogProvider

    from app.services.recipe_chat import servings as servings_mod
    from app.services.recipe_chat import ai_recipe, discover, supplement

    ready = _deepseek_ready()
    db = engine_db()
    recipe = RecipeChat(stock_interpreter=interpret if ready else None,
                        # unclear servings messages only; validated before the state changes
                        servings_interpreter=servings_mod.llm_interpreter() if ready else None,
                        catalog_provider=CatalogProvider.from_env(),
                        easy_views=easy_view.from_env(),
                        ai_images=ai_image.from_env(),
                        # missing core step (원문 아님 · AI) — same key rule, validated before it is shown
                        supplements=supplement.from_env(),
                        # trend / new dish / link: NAVER search (server keys) + DeepSeek reading, validated
                        discovery=discover.from_env(),
                        # 'AI 제안 레시피' for dishes outside the catalogue (labelled, validated, stored once per dish)
                        ai_recipes=ai_recipe.from_env(db=db, statement_factory=db.sql),
                        consultant=None)
    # 2026-11-01: recipe consultation ('참치 샐러드 식감을 살리는 재료') — DeepSeek candidates, catalogue + blog evidence
    from app.services.recipe_chat import consult
    from app.services.recipe_chat.catalog_store import requested_kind

    if ready:
        from app.services.nlu.llm_client import LLMClient

        reader = LLMClient(consult.PROMPT, provider="deepseek", timeout=60.0, cache="recipe_consult", cache_days=30)
        # 2026-11-06: '굴국밥 1인분에 굴 몇 g' — used only when no public recipe gives the amount (labelled AI 추정)
        from app.services.recipe_chat import dish_shopping

        amounts = LLMClient(dish_shopping.AMOUNT_PROMPT, provider="deepseek", timeout=40.0,
                            cache="dish_amounts", cache_days=90)
        recipe.amount_estimator = lambda text: amounts.chat_json(text, temperature=0)
        # 2026-11-12: '생새우로 4인분 저녁 메뉴' — 한 끼 요리 조합 (검증 못 넘으면 규칙 표 · AI 메뉴 제안으로 표시)
        from app.services.recipe_chat import menu_plan

        menus = LLMClient(menu_plan.MENU_PROMPT, provider="deepseek", timeout=40.0, cache="menu_plan", cache_days=90)
        recipe.menu_picker = lambda text: menus.chat_json(text, temperature=0.2)
        # 2026-12-28: 메뉴만 물은 말 — 널리 해 먹는 요리 후보를 받고, 네이버 블로그 글 수로 드문 것을 거른다 (menu_check.py)
        from app.services.recipe_chat import menu_check as menu_common

        ideas = LLMClient(menu_common.IDEAS_PROMPT, provider="deepseek", timeout=40.0, cache="menu_ideas", cache_days=90,
                          task="menu_plan")
        recipe.menu_ideas = lambda text: ideas.chat_json(text, temperature=0.2)
        recipe.menu_store = menu_common.Store()      # 2026-12-29: 확인까지 끝난 목록을 저장 — 첫 답이 8~10초 걸렸다 (scripts/warm_menu_ideas.py)
        recipe.menu_count = menu_common.counter(getattr(recipe.discovery, "provider", None))
        # 2026-11-12: 문장 뜻 읽기 — 요리 이름·레시피/상품 원함·상품 검색어 (DeepSeek, 같은 문장은 저장된 답)
        from app.services.recipe_chat import intent as recipe_intent

        intents = LLMClient(recipe_intent.INTENT_PROMPT, provider="deepseek", timeout=15.0, cache="chat_intent",
                            cache_days=30, task="chat_intent", thinking=False)   # 빠르게 — 생각 모드 끔
        recipe.intent_reader = lambda text: intents.chat_json(text, temperature=0)
        shop_words = LLMClient(recipe_intent.SHOP_TERMS_PROMPT, provider="deepseek", timeout=15.0, cache="shop_terms",
                               cache_days=60, task="shop_terms", thinking=False)
        recipe.shop_terms = lambda text: shop_words.chat_json(text, temperature=0)
        # 교차 확인: DeepSeek 가 짠 조합을 Claude 가 검토 (ANTHROPIC_API_KEY · AI_CROSS_CHECK, 없으면 '교차 확인 안 됨')
        from app.services.ai import cross_check as menu_check

        if menu_check.enabled():
            recipe.menu_reviewer = lambda context, items: menu_check.review(
                "menu_plan", context, items, instruction=menu_plan.REVIEW_INSTRUCTION)
        recipe.consultant = consult.Consultant(lambda text: reader.chat_json(text, temperature=0.2),
                                               recipe.resolver.catalog, search=getattr(recipe.discovery, "provider", None),
                                               kind_of=requested_kind)
    keyword_extractor = None
    if ready:      # long shopping sentences → their product word (validated: it must be in the sentence)
        from app.services.chat.service import SHOP_KEYWORD_PROMPT
        from app.services.nlu.llm_client import LLMClient

        client = LLMClient(SHOP_KEYWORD_PROMPT, provider="deepseek", cache="shop_keyword", cache_days=90)
        keyword_extractor = lambda text: client.chat_json(text, temperature=0)  # noqa: E731
    food_tips = None
    if ready:      # 2026-11-04: 보관·손질·먹는 법 질문 — 일반 정보 짧게 (AI 정리로 표시, 서비스에서 검증)
        from app.services.chat import food_tips as food_tips_mod
        from app.services.nlu.llm_client import LLMClient

        tips_client = LLMClient(food_tips_mod.PROMPT, provider="deepseek", task="food_knowledge")   # 저장은 food_knowledge 가
        food_tips = lambda text: tips_client.chat_json(text, temperature=0.2)  # noqa: E731
    # 2026-11-11: 고급 작업 교차 확인 — 식품 지식(저장해 다시 쓰는 답)은 Claude 가 한 번 더 검토 (ANTHROPIC_API_KEY · AI_CROSS_CHECK)
    from app.services.ai import cross_check

    food_review = cross_check.reviewer("food_knowledge") if food_tips is not None else None
    domain_reader = None
    if ready:      # 2026-11-23 창 4 ②: 분야 판단 — 규칙이 모르고 상품 0건일 때만 (고객 작업 → OpenAI)
        from app.services.chat import domain as domain_mod
        from app.services.nlu.llm_client import LLMClient

        domain_client = LLMClient(domain_mod.AI_PROMPT, provider="deepseek", timeout=15.0, cache="cs_domain", cache_days=30,
                                  task="cs_domain", thinking=False)
        domain_reader = lambda text: domain_client.chat_json(text, temperature=0)  # noqa: E731
    follow_reader = trend_reader = guess_reader = meaning_reader = recipe_reader = with_reader = talk_reader = list_reader = None
    if ready:      # 2026-12-17: 규칙이 못 알아들은 이어지는 말만 — 정해진 일 중 하나 고르기 (고객 작업 → OpenAI)
        from app.services.chat import follow_ai
        from app.services.nlu.llm_client import LLMClient

        follow_client = LLMClient(follow_ai.PROMPT, provider="deepseek", timeout=follow_ai.TIMEOUT, cache="follow_read", cache_days=30,
                                  task="follow_read", thinking=False)
        follow_reader = lambda text: follow_client.chat_json(text, temperature=0)  # noqa: E731
        from app.services.chat import trend_read

        trend_client = LLMClient(trend_read.PROMPT, provider="deepseek", timeout=4.0, cache="trend_read", cache_days=30,
                                 task="trend_read", thinking=False)
        trend_reader = lambda text: trend_client.chat_json(text, temperature=0)  # noqa: E731
        from app.services.chat import guess_talk

        guess_client = LLMClient(guess_talk.PROMPT, provider="deepseek", timeout=guess_talk.TIMEOUT, cache="guess_read", cache_days=30,
                                 task="guess_read", thinking=False)
        guess_reader = lambda text: guess_client.chat_json(text, temperature=0)  # noqa: E731
        # 2026-12-20 사용자 결정: 규칙이 못 읽은 말의 뜻 — 정해진 일 하나 고르기, 규칙이 대조 (chat/meaning.py)
        from app.services.chat import meaning

        meaning_client = LLMClient(meaning.PROMPT, provider="deepseek", timeout=meaning.TIMEOUT, cache="meaning_read",
                                   cache_days=30, task="meaning_read", thinking=False)
        meaning_reader = lambda text: meaning_client.chat_json(text, temperature=0)  # noqa: E731
        from app.services.chat import recipe_talk      # 2026-12-24: 레시피를 보면서 이어 묻는 말

        if recipe_talk.enabled():
            recipe_client = LLMClient(recipe_talk.PROMPT, provider="deepseek", timeout=recipe_talk.TIMEOUT, cache="recipe_talk",
                                      cache_days=30, task=recipe_talk.TASK, thinking=False)
            recipe_reader = lambda text: recipe_client.chat_json(text, temperature=0)  # noqa: E731
        from app.services.chat import with_food        # 2026-12-26: 'A 와 같이 먹을 B' — 식품 이름과 쓰임만 보낸다

        with_client = LLMClient(with_food.PROMPT, provider="deepseek", timeout=with_food.TIMEOUT, cache="with_food", cache_days=30,
                                task=with_food.TASK, thinking=False)
        with_reader = lambda text: with_client.chat_json(text, temperature=0)  # noqa: E731
        from app.services.chat import food_talk        # 2026-12-29: 식품에 대해 묻는 말에 알차게 답하기

        talk_client = LLMClient(food_talk.PROMPT, provider="deepseek", timeout=food_talk.TIMEOUT, cache="food_talk", cache_days=30,
                                task=food_talk.TASK, thinking=False)
        talk_reader = lambda text: talk_client.chat_json(text, temperature=0)  # noqa: E731
        from app.services.chat import shop_list        # 2026-12-30: 장보기 체크리스트 — 표에 없는 요리의 재료 (요리 이름과 인원만)

        list_client = LLMClient(shop_list.PROMPT, provider="deepseek", timeout=shop_list.TIMEOUT, cache="shop_list", cache_days=90,
                                task=shop_list.TASK, thinking=False)
        list_reader = lambda text: list_client.chat_json(text, temperature=0)  # noqa: E731
    from app.services.chat import first_read      # 2026-12-24 시험판: 첫 문장부터 말뜻 읽기 (CHAT_FIRST_READ=on 일 때만)

    first_reader = None
    if first_read.enabled():
        first_client = first_read.client()
        first_reader = lambda text: first_client.chat_json(text, temperature=0)  # noqa: E731
    kimchi_reader = None
    if ready:      # 2026-11-28: 김치 담그기 분량 — 가족 수 기준 주재료·양념 양 (AI 정리로 표시, 서비스에서 검증)
        from app.services.chat import kimchi_plan
        from app.services.nlu.llm_client import LLMClient

        kimchi_client = LLMClient(kimchi_plan.PROMPT, provider="deepseek", timeout=40.0, cache="kimchi_plan", cache_days=90)
        kimchi_reader = lambda text: kimchi_client.chat_json(text, temperature=0)  # noqa: E731
    return ChatService(db, nlu_loader=load_food_nlu, recipe_chat=recipe, keyword_extractor=keyword_extractor,
                       food_tips=food_tips, food_review=food_review, domain_reader=domain_reader,
                       follow_reader=follow_reader, trend_reader=trend_reader, guess_reader=guess_reader, kimchi_reader=kimchi_reader, recipe_research=_recipe_research(ready),
                       product_research=_product_research(), meaning_reader=meaning_reader, first_reader=first_reader,
                       recipe_reader=recipe_reader, with_reader=with_reader, talk_reader=talk_reader, media_search=_media_search(),
                       list_reader=list_reader)


def _media_search():
    """2026-12-29 사용자('블로그나 유튜브 영상을 찾아 주세요'): (블로그 검색, 영상 검색) — 키가 없는 쪽은 None. MEDIA_SEARCH=0 으로 끔."""
    import os

    from app.services.recipe_chat import discover

    if (os.environ.get("MEDIA_SEARCH") or "1").strip() == "0":
        return None, None
    cid, secret = (os.environ.get("NAVER_CLIENT_ID") or "").strip(), (os.environ.get("NAVER_CLIENT_SECRET") or "").strip()
    yt = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    return (discover.NaverSearch(cid, secret, ttl=6 * 3600.0) if cid and secret else None,
            discover.YouTubeSearch(yt) if yt else None)


def _product_research():
    """2026-12-09 사용자: 블로그·유튜브에서 자주 언급된 제품 (검색 API 요약·영상 설명란, 브랜드 표 이름만 셈).
    키가 없으면 None. PRODUCT_RESEARCH=0 으로 끔."""
    import os

    if (os.environ.get("PRODUCT_RESEARCH") or "1").strip() == "0":
        return None
    from app.services.chat import product_research
    from app.services.recipe_chat import discover

    cid, secret = (os.environ.get("NAVER_CLIENT_ID") or "").strip(), (os.environ.get("NAVER_CLIENT_SECRET") or "").strip()
    blog = discover.NaverSearch(cid, secret, ttl=6 * 3600.0) if cid and secret else None
    yt = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    return product_research.make(blog, discover.YouTubeSearch(yt) if yt else None)


def _recipe_research(ready: bool):
    """2026-12-08 사용자 결정: 전통음식 레시피 조사 — 블로그(네이버 검색 API)·유튜브(Data API) 후보 정리는 작성 AI,
    공공데이터 레시피 검토는 Claude(없으면 작성 AI). 키가 하나도 없으면 None (예전 답). RECIPE_RESEARCH=0 으로 끔."""
    import os

    if (os.environ.get("RECIPE_RESEARCH") or "1").strip() == "0":
        return None
    from app.services.recipe_chat import discover, recipe_research as rr

    cid, secret = (os.environ.get("NAVER_CLIENT_ID") or "").strip(), (os.environ.get("NAVER_CLIENT_SECRET") or "").strip()
    blog = discover.NaverSearch(cid, secret, ttl=6 * 3600.0) if cid and secret else None
    yt = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
    video = discover.YouTubeSearch(yt) if yt else None
    writer = reviewer = None
    if ready:
        from app.services.nlu.llm_client import LLMClient

        w = LLMClient(rr.ANSWER_PROMPT, provider="deepseek", timeout=40.0, cache="trad_recipe_answer", cache_days=7,
                      task="trad_recipe_answer", thinking=False)
        writer = lambda t: w.chat_json(t, temperature=0)  # noqa: E731
        rprov = "anthropic" if (os.environ.get("ANTHROPIC_API_KEY") or "").strip() else "deepseek"
        r = LLMClient(rr.REVIEW_PROMPT, provider=rprov, timeout=40.0, cache="trad_recipe_review", cache_days=180,
                      task="trad_recipe_review", thinking=False)
        reviewer = lambda t: r.chat_json(t, temperature=0)  # noqa: E731
    if blog is None and video is None and reviewer is None:
        return None

    def run(dish: str, region: str, amount: str | None):
        return rr.research(dish, region, blog=blog, video=video, writer=writer, reviewer=reviewer, amount=amount)

    return run


def get_chat_service() -> ChatService:
    global _service
    with _lock:
        if _service is None:
            _service = build_default_service()
        return _service


_DEV = {"mtime": None, "on": None}


def dev_trace_on() -> bool:
    """CHAT_DEV_TRACE read from the repository .env again whenever the file changes (load_dotenv copied the start-up
    value into the environment, so the file wins) — switching development mode off needs no restart (2026-10-30).
    Without the key in .env, the process environment decides."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / ".env"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = None
    if mtime is not None and mtime != _DEV["mtime"]:
        from dotenv import dotenv_values

        _DEV.update(mtime=mtime, on=dotenv_values(path).get("CHAT_DEV_TRACE"))
    value = _DEV["on"] if mtime is not None and _DEV["on"] is not None else os.environ.get("CHAT_DEV_TRACE")
    return (value or "").strip() == "1"


def public(response: dict) -> dict:
    """Verification details (search terms, API addresses, call log) leave the server only in development mode
    (CHAT_DEV_TRACE=1).  Customer responses never carry them."""
    if dev_trace_on():
        return response
    blocks = [dict(b, data={k: v for k, v in b["data"].items() if k != "trace"})
              if isinstance(b.get("data"), dict) else b for b in response.get("blocks") or []]
    # 2026-11-22: 쿠팡 호출 수(meta)도 확인용 — 고객 응답에는 싣지 않는다 (scripts/followup_scenario.py 는 서버 안에서 읽음)
    return {**{k: v for k, v in response.items() if k != "meta"}, "blocks": blocks}


@router.post("/api/chat")
def chat(body: ChatIn, request: Request, service: ChatService = Depends(get_chat_service)):
    # 2026-11-23 (3-D ②): 관리자로 로그인한 브라우저(운영자 시험)의 차례는 지표 분모에서 뺄 수 있게 표시
    from app.services.chat import turn_metrics

    from app.services import measure as _measure

    # 2026-12-28: 시험 표시(/test-mode/on) 브라우저도 손님 차례로 세지 않는다 (전에는 관리자만 뺐다)
    token = turn_metrics.INTERNAL.set(_measure.channel(request) != "site")
    try:
        from app.api import request_once

        response, repeated = request_once.run(
            f"{body.session_id or '-'}:{body.message_id}" if body.message_id else None,
            lambda: service.handle(body.session_id, message=body.message, answers=body.answers, chip=body.chip,
                                   owner=body.owner, fresh=body.fresh, ask_ref=body.ask_ref,
                                   record_only=body.record_only, **({"about": body.about} if body.about else {}),
                                   **({"seen_hot": body.seen_hot} if body.seen_hot else {}),
                                   **({"habit": body.habit} if body.habit else {})))
        response = {"session_id": body.session_id, **response}
    finally:
        turn_metrics.INTERNAL.reset(token)
    if repeated:          # 같은 요청의 답을 다시 돌려줄 때는 노출 기록을 두 번 남기지 않는다
        return public(response)
    try:  # 2026-11-24 클릭·구매 연결: 노출 기록(상품 번호·자리·채널 — 상품명·가격 없음, 순위에 안 씀)
        from app.services import measure

        measure.record_impressions(response, measure.channel(request))
    except Exception:  # noqa: BLE001
        log.warning("impression record failed")
    if not body.record_only:
        from app.services.measure import cards

        cards.turn(response.get("session_id"), measure.channel(request), response,
                   card_question=body.message if body.card else None, fresh=body.fresh)
    return public(response)


@router.post("/api/chat/ocr")
async def chat_ocr(file: UploadFile = File(...)):
    """고객이 올린 상품 사진(라벨·상세 캡처)의 글자를 이 서버 Tesseract 로 읽어 화면 블록으로만 돌려준다 (2026-12-10 결정).
    사진·읽은 글·추출값은 어디에도 저장하지 않는다 — 메모리에서 읽고 버림, 기록은 글자 수만. 외부 AI·외부 OCR 전송 없음."""
    from app.services.chat import detail_read

    if (file.content_type or "").split(";")[0] not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(415, "JPG·PNG·WEBP 사진만 읽어요.")
    raw = await file.read(detail_read.detail_ocr.MAX_BYTES + 1)
    try:
        got = detail_read.read_upload(raw)
    except detail_read.ReadError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        raw = b""
    return {"stage": "detail_read", "blocks": detail_read.render(got, "upload")}


@router.get("/api/chat/saved")
def saved_view(owner: str | None = Query(None, max_length=64), session_id: str | None = Query(None, max_length=64),
               service: ChatService = Depends(get_chat_service)):
    return service.saved_view(owner, session_id)


@router.post("/api/chat/saved")
def saved_set(body: SavedIn, service: ChatService = Depends(get_chat_service)):
    return service.set_saved(body.owner, body.session_id, body.key, body.on)


class ShelfIn(BaseModel):
    """2026-11-22 '내 보관함' 기록 지우기 — 보관함 주인 값과 이 브라우저의 대화 세션만 (설정 값은 받지 않음)."""
    model_config = ConfigDict(extra="forbid")
    owner: str | None = Field(None, max_length=64)
    sessions: list[str] = Field(default_factory=list, max_length=100)
    habit: str | None = Field(None, max_length=64)


@router.get("/api/me")
def shelf_view(owner: str | None = Query(None, max_length=64), sessions: str = Query("", max_length=800),
               service: ChatService = Depends(get_chat_service)):
    return service.shelf_view(owner, [s for s in sessions.split(",") if s][:5])


@router.post("/api/me/forget")
def shelf_forget(body: ShelfIn, service: ChatService = Depends(get_chat_service)):
    return service.forget(body.owner, body.sessions, body.habit)


class HabitIn(BaseModel):
    """2027-01-01 생활 패턴 기억 (chat/habit.py) — 여는 값은 주소가 아니라 본문으로만 받는다."""
    model_config = ConfigDict(extra="forbid")
    key: str | None = Field(None, max_length=64)
    action: Literal["view", "agree", "drop", "clear", "stop"] = "view"
    kinds: list[Literal["meal", "body"]] = Field(default_factory=list, max_length=2)
    version: str = Field("", max_length=20)
    adult: bool = False
    axis: str = Field("", max_length=10)
    value: str = Field("", max_length=20)


@router.post("/api/me/habit")
def shelf_habit(body: HabitIn, service: ChatService = Depends(get_chat_service)):
    from app.services.chat import habit

    try:
        return habit.change(service.db, body.key, body.action, body.kinds, body.axis, body.value, body.version, body.adult)
    except Exception:  # noqa: BLE001 — 본문을 로그에 남기지 않는다
        log.warning("habit change failed")
        return {"ok": False, "error": "storage", **habit.view(None)}


class TransferIssueIn(BaseModel):
    """2026-11-24 보관함 옮기기 코드 — 이 기기 보관함 id 와 장보기 목록(화면이 가진 것, 10분만 메모리에)."""
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(..., max_length=64)
    basket: list[dict] = Field(default_factory=list, max_length=20)


class TransferClaimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(..., max_length=64)
    code: str = Field(..., max_length=20)


@router.post("/api/me/transfer")
def shelf_transfer_issue(body: TransferIssueIn, service: ChatService = Depends(get_chat_service)):
    import json as _json

    if len(_json.dumps(body.basket, ensure_ascii=False)) > 200_000:
        return {"ok": False, "error": "too_big"}
    return service.transfer_issue(body.owner, body.basket)


def _client(request: Request) -> str:
    # 운영은 cloudflared 뒤 — 접속 주소는 Cloudflare 가 붙인 값을 먼저 (횟수 세기에만 씀, 저장 안 함)
    return (request.headers.get("cf-connecting-ip") or (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
            or (request.client.host if request.client else "") or "-")


@router.post("/api/me/transfer/claim")
def shelf_transfer_claim(body: TransferClaimIn, request: Request, service: ChatService = Depends(get_chat_service)):
    return service.transfer_claim(body.owner, body.code, _client(request))


class InquiryIn(BaseModel):
    """2026-12-29 문의하기 — 종류와 글만 (이름·연락처 칸 없음, 그 밖의 키 거부)."""
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(..., max_length=64)
    kind: str = Field(..., max_length=16)
    text: str = Field(..., max_length=2000)


class InquiryIdIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(..., max_length=64)
    id: str = Field(..., max_length=20)


def _help_reader():
    """문의 뜻 읽기 AI — 열쇠가 없으면 None (규칙과 정해 둔 답으로만)."""
    import os

    from app.services.cs import auto_answer

    return auto_answer.reader() if (os.environ.get("OPENAI_API_KEY") or "").strip() else None


@router.post("/api/me/inquiry/more")
def shelf_inquiry_more(body: InquiryIdIn):
    from app.services.cs import inquiry

    return inquiry.more(body.owner, body.id)


@router.post("/api/me/inquiry/forget")
def shelf_inquiry_forget(body: InquiryIdIn):
    from app.services.cs import tickets

    return {"ok": tickets.forget_one(body.owner, body.id)}


@router.post("/api/me/inquiry")
def shelf_inquiry(body: InquiryIn, request: Request):
    from app.services.cs import inquiry

    try:
        return inquiry.submit(body.owner, body.kind, body.text, _client(request), ask=_help_reader())
    except Exception:  # noqa: BLE001 — 접수가 안 되면 접수했다고 말하지 않는다
        log.exception("inquiry failed")
        return {"ok": False, "error": "server"}


class AnswerSignalIn(BaseModel):
    """2026-11-21 대화 답 피드백 — 화면이 판매처 이동·♡ 저장 뒤 보낸다 (그 밖의 키 거부)."""
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(..., max_length=64)
    signal: str = Field(..., max_length=8)


class AnswerFeedbackIn(BaseModel):
    """평가·칩 코드·닫기만 — 자유 입력 칸 없음."""
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(..., max_length=64)
    rating: str | None = Field(None, max_length=8)
    reasons: list[str] = Field(default_factory=list, max_length=4)
    close: bool = False


@router.post("/api/chat/answer-feedback/signal")
def answer_feedback_signal(body: AnswerSignalIn, service: ChatService = Depends(get_chat_service)):
    return service.answer_feedback_signal(body.session_id, body.signal)


@router.post("/api/chat/answer-feedback")
def answer_feedback(body: AnswerFeedbackIn, request: Request, service: ChatService = Depends(get_chat_service)):
    """저장은 세션 값·평가·칩·신호·직전 조건 요약만 (대화 원문·IP 없음). 집계는 돌려주지 않는다."""
    from app.services.chat import answer_feedback as afb
    from app.services.trend_posts.feedback import _Limiter

    global _ANSWER_LIMITER
    if _ANSWER_LIMITER is None:
        _ANSWER_LIMITER = _Limiter()
    if not _ANSWER_LIMITER.hit(body.session_id):
        raise HTTPException(429, "잠시 뒤에 다시 눌러 주세요.")
    try:
        from app.admin.auth import request_ok

        operator = request_ok(request)
    except Exception:  # noqa: BLE001
        operator = False
    try:
        return service.answer_feedback(body.session_id, body.rating, body.reasons, body.close, operator=operator)
    except afb.AnswerFeedbackError as exc:
        raise HTTPException(400, str(exc)) from exc


_ANSWER_LIMITER = None


@router.get("/api/trends/surge")
def trends_surge():
    """'지금 뜨는 식품' (customer tab): today's surge report in short — no search terms, API names or call logs."""
    from app.services.trends import surge

    view = surge.public_view(surge.load())
    try:                                   # 2026-12-04 승인된 키워드 → 트렌드 글 연결 (data/keyword_links.csv)
        from app.services.trend_posts import keyword_links
        from app.services.trend_posts.service import TrendPosts

        posts = TrendPosts()
        for it in view.get("items") or []:
            link = keyword_links.active_for(it["keyword"], posts.public)
            if link:
                it["link"] = link
    except Exception:  # noqa: BLE001 — 연결은 덤: 실패해도 목록은 그대로
        log.warning("keyword links failed", exc_info=True)
    view["items"] = [surge.customer_item(it) for it in view.get("items") or []]      # 2026-12-16 비교 신호는 응답에도 넣지 않는다
    view.pop("sources", None)
    return view


@router.get("/api/trend-examples")
def trend_examples():
    """홈 화면 예시 질문 4개 — 매일 10시 scripts/update_trend_examples.py 가 만든 최신 파일 (2026-11-04).
    화면이 빌드 때 넣은 파일에 머물지 않게 한다.  {date, items:[{category, icon, keyword, question}], part, next}
    2026-12-31: 저녁 6시~새벽 2시에는 야식 카드 (part='night', trends/night.py)."""
    from app.services.trends import examples

    return examples.current()


@router.get("/api/trends/night")
def trends_night():
    """'지금 뜨는 식품'의 야식 묶음 (2026-12-31) — 최근 7일 검색이 앞선 4주보다 늘어난 야식. 없으면 빈 목록."""
    from app.services.trends import night

    got = night.rising() or {"until": None, "rows": []}
    return {"until": got["until"], "items": [{k: r[k] for k in ("name", "ratio", "yearly")} | {
        "ask": f"{r['name']} 추천해 줘" if r["find"] else f"{r['name']} 레시피 알려줘"} for r in got["rows"]]}


@router.get("/api/recipe/easy")
def recipe_easy(recipe_id: str = Query(..., max_length=64), key: str | None = Query(None, max_length=64),
                service: ChatService = Depends(get_chat_service)):
    return service.recipe_easy(recipe_id, key)


@router.get("/api/recipe/image")
def recipe_image(recipe_id: str = Query(..., max_length=64), v: str = Query(..., max_length=64),
                 service: ChatService = Depends(get_chat_service)):
    found = service.recipe_image(recipe_id, v)
    if found is None:
        return Response(status_code=404)
    mime, data = found
    # the URL carries the source version, so the bytes never change for it
    return Response(content=data, media_type=mime, headers={"Cache-Control": "public, max-age=31536000, immutable"})


def _click_query(request: Request | None) -> str:
    """클릭 기록의 query 값. 관리자로 로그인한 브라우저(운영자 본인 시험)는 'chat_internal' 로 따로 남긴다
    (2026-11-10 R0 — 행동 신호 재도입 조건 2: 우리 테스트 세션을 걸러 낸다)."""
    try:
        from app.admin.auth import request_ok

        return "chat_internal" if request is not None and request_ok(request) else "chat"
    except Exception:  # noqa: BLE001
        return "chat"


@router.post("/api/cards-seen", status_code=204)
def cards_seen(body: CardsSeenIn, request: Request):
    """첫 화면 카드가 보인 수 (2026-12-28). 우리가 만든 카드 문장일 때만 세고, 누가 봤는지는 받지도 남기지도 않는다."""
    from app.services import measure
    from app.services.measure import cards

    cards.shown(body.questions, measure.channel(request))
    return Response(status_code=204)


@router.post("/api/click", status_code=204)
def click(body: ClickIn, request: Request, service: ChatService = Depends(get_chat_service)):
    """바로 이동 링크(네이버 쇼핑커넥트)의 클릭 기록 (2026-11-02).

    링크는 브라우저가 발급 주소 그대로 연다 — 이 호출은 이동과 무관한 기록용(sendBeacon)이다.
    직전에 보여 준 상품의 링크와 같을 때만 기록하고, 응답은 항상 204 (기록 여부를 알려 주지 않음)."""
    item = service.shown_item(body.session_id, body.rank)
    if item and item.get("url") == body.url:
        try:
            from app.services.analytics_logger import log_product_click

            log_product_click(session_id=body.session_id, query=_click_query(request), product={
                "product_url": item["url"], "product_name": item.get("title"), "mall_name": item.get("mall"),
                "rank": body.rank, "selected_section": "chat_direct", "recommendation_mode": "ranking"})
        except Exception:  # noqa: BLE001 — 기록 실패가 화면에 영향을 주지 않는다
            log.warning("direct click log failed")
        from app.services import measure

        measure.record_click(body.session_id, measure.channel(request), "chat_direct", card=item, url=item["url"],
                             rank=body.rank)
        from app.services.measure import cards

        cards.clicked(body.session_id, measure.channel(request))
    return Response(status_code=204)


@router.get("/test-mode/{state}")
def test_mode(state: str):
    """2026-11-24 시험 세션 표시 — 가족·지인 시험 브라우저에서 /test-mode/on 을 한 번 열면 그 브라우저의 노출·클릭은
    'test' 채널로 따로 센다(손님 지표에서 빠짐). /test-mode/off 로 끔. 화면에는 아무것도 바뀌지 않는다."""
    from app.services import measure

    resp = RedirectResponse("/", status_code=303)
    if state == "on":
        resp.set_cookie(measure.TEST_COOKIE, "1", max_age=180 * 86400, httponly=True, samesite="lax")
    else:
        resp.delete_cookie(measure.TEST_COOKIE)
    return resp


@router.get("/go/q/{sid}/{lid}")
def go_search_link(sid: str, lid: int, request: Request):
    """2026-11-22 쿠팡 검색 결과 링크 (대화 '쿠팡에서 직접 찾아보기') — 클릭 기록 후 파트너스 링크로."""
    from app.services.commerce import coupang_gaps

    link = coupang_gaps.GapStore().link_by_id(lid)
    if not link:
        return RedirectResponse("/")
    return _redirect(sid, link["url"], section="search_link", request=request,
                     shown={"url": link["url"], "title": f"쿠팡 검색: {link['query']}", "mall": "쿠팡"})


@router.get("/go/s/{owner}/{key}/o/{idx}")
def go_saved_option(owner: str, key: str, idx: int, request: Request, service: ChatService = Depends(get_chat_service)):
    """2026-12-08 관심 상품 카드의 '같은 상품 페이지 판매 항목' 링크."""
    card, url = service.saved_option(owner, key, idx)
    return _redirect(owner, url, section="saved_option", request=request,
                     shown=dict(card, url=url) if card and url else None)


@router.get("/go/{sid}/k/{key}/o/{idx}")
def go_key_option(sid: str, key: str, idx: int, request: Request, service: ChatService = Depends(get_chat_service)):
    """2026-12-08 대화 카드 안 접힌 목록 '같은 상품 페이지 판매 항목' — 항목마다 제 링크로 (클릭 기록 후)."""
    card, url = service.seen_option(sid, key, idx)
    return _redirect(sid, url, section="chat_option", request=request,
                     shown=dict(card, url=url) if card and url else None)


@router.get("/go/{sid}/k/{key}")
def go_key(sid: str, key: str, request: Request, service: ChatService = Depends(get_chat_service)):
    shown = service.seen_card(sid, key)
    # 2026-11-23 (3-D ②): 판매처 이동 세 갈래 — 일반 카드(chat) · 추가 후보 칸(chat_extra) · 검색 결과 링크(search_link)
    section = "chat_extra" if (shown or {}).get("more_as") else "chat"
    if section == "chat_extra":     # 2026-12-01: 바꿔 쓸 말 학습 — 추가 후보 칸 클릭을 (검색어, 바꾼 말)에 붙인다
        from app.services.commerce import synonym_learn

        synonym_learn.clicked(shown)
    url = service.resolve_go_key(sid, key)
    if url is None:                 # 2026-12-09: 최근 본 상품에서 눌렀는데 대화가 이미 잊은 상품 → 홈 대신 파트너스 상세 링크(번호 없으면 검색)
        fallback = _recent_fallback(request)
        if fallback:
            return RedirectResponse(fallback, status_code=302)
    return _redirect(sid, url, section=section, shown=shown, request=request)


def _recent_fallback(request: Request) -> str | None:
    from app.services.commerce import recent_fallback

    return recent_fallback.target(request.query_params.get("t"), request.query_params.get("p"))


@router.get("/go/s/{owner}/{key}")
def go_saved(owner: str, key: str, request: Request, service: ChatService = Depends(get_chat_service)):
    return _redirect(owner, service.resolve_saved_go(owner, key), section="saved", request=request)


@router.get("/go/{sid}/{rank}")
def go(sid: str, rank: int, request: Request, service: ChatService = Depends(get_chat_service)):
    return _redirect(sid, service.resolve_go(sid, rank), shown=service.shown_item(sid, rank), request=request)


def _redirect(sid: str, url: str | None, section: str = "chat", shown: dict | None = None,
              request: Request | None = None):
    if url is None:
        return RedirectResponse("/")
    try:
        from app.services.analytics_logger import log_product_click

        # 2026-11-10 (R0): 상품명이 없으면 같은 트랜잭션의 user_product_preference(상품명 NOT NULL)가 실패해
        # 클릭 기록까지 되돌려졌다 — 채팅 /go 클릭이 하나도 남지 않은 원인. 보여 준 상품의 이름·판매처를 넘기고,
        # 모르면 URL 을 이름 자리에 둔다.
        # 2026-11-23 쿠팡 약관 제5조 ③: 클릭 기록에 상품명·가격을 남기지 않는다 — 이름 자리에는 링크(상품번호가 들어 있음)
        shown = shown if shown and shown.get("url") == url else {}
        log_product_click(session_id=sid, query=_click_query(request), product={
            "product_url": url, "product_name": url, "mall_name": shown.get("mall"),
            "rank": shown.get("rank"), "selected_section": section, "recommendation_mode": "ranking"})
    except Exception:  # noqa: BLE001 — logging must not block the redirect
        log.warning("click log failed")
    from app.services import measure  # 2026-11-24 클릭·구매 연결 — 상품 번호(쿠팡 리포트 ctag 와 맞출 열쇠)·채널

    measure.record_click(sid, measure.channel(request), section, card=shown or None, url=url)
    from app.services.measure import cards

    cards.clicked(sid, measure.channel(request))
    return RedirectResponse(url)
