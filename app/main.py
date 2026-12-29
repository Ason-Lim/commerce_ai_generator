from contextlib import asynccontextmanager
import os
from sqlalchemy import create_engine, text
from pydantic import BaseModel
from app.services.generator_service import generate_product_strategy
from app.services.naver_shopping_api_collector import collect_naver_products
from fastapi import FastAPI, Query
from app.db.lifecycle import EngineLifecycle
from app.db.engine_provider import bind_engine, unbind_engine
from fastapi.responses import RedirectResponse
from app.services.analytics_logger import log_product_click
from app.services.recommendation_pipeline import (
    present_recommendation_label,
    present_recommendation_reason,
    run_recommendation_pipeline,
)
from app.services.session_context import (
    calculate_session_context_boost,
    get_session_context,
)

DB_URL = os.getenv(
    "FRUIT_DB_URL",
    "postgresql+psycopg2://mom@localhost/dashboard_db",
)

engine_lifecycle = EngineLifecycle()


def _get_canonical_engine():
    engine = engine_lifecycle.engine
    if engine is None:
        raise RuntimeError("canonical engine lifecycle is not initialized")
    return engine


@asynccontextmanager
async def _lifespan(app: FastAPI):
    app.state.engine_lifecycle = engine_lifecycle
    engine_lifecycle.initialize()
    bind_engine(engine_lifecycle.engine)
    if not os.getenv("INSTAGRAM_PUBLISH_OFF"):  # 인스타그램 올리기·예약 (2026-12-29)
        from app.services.instagram import publish

        publish.start()
    try:
        yield
    finally:
        unbind_engine(engine_lifecycle.engine)
        engine_lifecycle.dispose()


app = FastAPI(lifespan=_lifespan)

SHOW_DEBUG_RANKING = os.getenv("SHOW_DEBUG_RANKING", "false").lower() == "true"
SHOW_DEBUG_NOVELTY = os.getenv("SHOW_DEBUG_NOVELTY", "false").lower() == "true"

# /recommendations/nl response contract. The route is selected by the branch
# that produced the items, not inferred from optional response fields.
# canonical_provider: score = truthy v7_final_score, otherwise truthy
# final_recommendation_score, otherwise 0; rank = canonical provider ordering:
# price ascending then calculated final score, quality/trust signal descending
# then calculated final score, or calculated final score descending otherwise.
# db_fallback: score = DB final_recommendation_score (or 0); rank is assigned
# after the DB query and a second sort: price per 100g ascending with DB score
# and adaptive score tie breaks; exploration by exposure/click count;
# discovery by CTR/click count/exposure; otherwise adaptive score descending.
NL_PATH_CANONICAL = "canonical_provider"
NL_PATH_DB_FALLBACK = "db_fallback"
NL_PATH_NOT_CALLED = "not_called"
# 2026-11-16 R3 결정 ④: 주 경로(쿠팡 실시간)가 실패하면 DB 예비 경로(07-16 수집 과거 가격·과일 7종)를 보여 주지 않고
# 빈 결과 + provider_failed 를 돌려준다 — 화면은 "불러오지 못했어요" + 네이버쇼핑 검색 링크.
# db_fallback_recommendations 함수는 관리자 근거 화면·연구 스크립트용으로 남긴다. RECO_DB_FALLBACK=1 이면 예전 동작.
NL_PATH_PROVIDER_FAILED = "provider_failed"
NL_PATH_UNKNOWN = "UNKNOWN"

# 2026-11-10 사용자 결정: 방문·클릭(행동 신호)은 당분간 DB 예비 경로 순위에 넣지 않는다
# (docs/claude/scoring_review_2026-11-10.md). 뷰의 click·ctr·rank_ctr·ctr_feedback 가점, main.py 의
# mode·product 가점, 세션 행동 기반 개인화(personal·user_product·fruit_affinity·revisit·session_context)를
# 순위에서 뺀다 — 값은 item["behavior_reference"]에 참고로 남긴다. RANKING_USE_BEHAVIOR=1 이면 예전 동작.
RANKING_USE_BEHAVIOR = os.getenv("RANKING_USE_BEHAVIOR", "0") == "1"

class RequestModel(BaseModel):
    context: str
    mode: str
    priority: str
    quantity: int | None = None



def calculate_context_boost(query: str, product_name: str) -> int:
    query = query or ""
    product_name = product_name or ""

    boost = 0

    # 선물 의도
    if any(word in query for word in ["선물", "부모님", "명절", "어버이날"]):
        if any(word in product_name for word in ["선물", "세트", "프리미엄", "특품"]):
            boost += 5

    # 고당도 의도
    if any(word in query for word in ["고당도", "달콤", "당도"]):
        if any(word in product_name for word in ["고당도", "꿀", "당도", "brix", "Brix"]):
            boost += 3

    # 가성비 의도
    if any(word in query for word in ["가성비", "저렴", "싼", "할인"]):
        if any(word in product_name for word in ["못난이", "가정용", "특가", "할인"]):
            boost += 3

    return boost

def safe_int(value, default: int = 0) -> int:
    """None/문자열 숫자를 안전하게 int로 변환합니다."""
    try:
        if value is None:
            return default
        return int(float(value))
    except Exception:
        return default


def safe_float(value, default: float = 0.0) -> float:
    """None/문자열 숫자를 안전하게 float로 변환합니다."""
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default


def estimate_weight_grams(product_name: str) -> float:
    """상품명에서 중량(g)을 읽는다 — 채팅과 같은 규칙 (app/services/chat/explain.parse_weight, 2026-11-11).

    중량이 여러 개(옵션 목록 '2kg 5kg 10kg')이거나 증정분('3kg+1kg', '1+1')이면 어느 구성의 가격인지 몰라 0.
    (2026-11-11 전: 같은 이름의 함수가 두 번 정의돼 있었고 실제로는 '여러 중량 중 마지막 값'을 썼다.)"""
    from app.services.chat.explain import parse_weight

    weight = parse_weight(product_name or "")["weight"]
    return float(weight) if weight and 50 <= weight <= 50000 else 0


def weight_note(product_name: str) -> dict | None:
    """중량 옵션·증정분 안내 — {'kind','label','detail'} (채팅 카드와 같은 문구, 2026-11-11)."""
    from app.services.chat.explain import weight_note as _note

    return _note(product_name or "")


def calculate_price_per_100g(item: dict) -> float:
    """상품 가격과 중량을 기준으로 100g당 가격을 계산합니다. 계산할 수 없으면 0."""
    price = (
        item.get("effective_price")
        or item.get("final_price")
        or item.get("sale_price")
        or item.get("price")
    )

    try:
        price = float(price or 0)
    except Exception:
        return 0

    if price <= 0:
        return 0

    unit_price_per_kg = item.get("unit_price_per_kg")

    try:
        if unit_price_per_kg:
            return float(unit_price_per_kg) / 10
    except Exception:
        pass

    weight_g = estimate_weight_grams(item.get("product_name") or "")

    if weight_g <= 0:
        return 0

    return price / (weight_g / 100)


@app.post("/generate")
def generate(request: RequestModel):
    # 🔥 1️⃣ 네이버 API 실시간 수집
    try:
        collect_naver_products(request.context)
    except Exception as e:
        print("네이버 API 실패:", e)

    # 🔥 2️⃣ 기존 추천 엔진 실행
    result = generate_product_strategy(request)

    return result

@app.get("/track-click")
def track_click(
    session_id: str = Query(...),
    query: str = Query(""),
    product_name: str = Query(""),
    seller_name: str = Query(""),
    product_url: str = Query(...),
    selected_priority: str = Query("trust"),
    selected_section: str = Query("main"),
    recommendation_mode: str = Query("ranking"),
    fruit_name: str = Query(""),
):
    product = {
        "product_name": product_name,
        "seller_name": seller_name,
        "product_url": product_url,
        "selected_priority": selected_priority,
        "selected_section": selected_section,
        "recommendation_mode": recommendation_mode,
        "fruit_name": fruit_name,
    }

    log_product_click(
        session_id=session_id,
        query=query,
        product=product,
    )

    if not product_url.startswith("http"):
        return {"error": "invalid product_url"}

    return RedirectResponse(url=product_url)


@app.get("/recommendations/v2")
def recommendations_v2(
    q: str,
    priority: str = "ranking",
    session_id: str | None = None,
):
    return run_recommendation_pipeline(
        q=q,
        priority=priority,
        session_id=session_id,
        limit=10,
    )




@app.get("/recommendations/nl")
def natural_language_recommendations(
    q: str,
    priority: str = "ranking",
    session_id: str | None = None,
):
    try:
        result = run_recommendation_pipeline(
            q=q,
            priority=priority,
            session_id=session_id,
            limit=10,
        )
        return {**result, "recommendation_path": NL_PATH_CANONICAL}
    except Exception as e:
        print("[Recommendation Pipeline V8 Error]", e)

    if db_fallback_enabled():
        return db_fallback_recommendations(q=q, priority=priority, session_id=session_id)
    return {
        "summary": "지금 상품을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.",
        "items": [],
        "recommendation_path": NL_PATH_PROVIDER_FAILED,
        "error": "provider_unavailable",
    }


def db_fallback_enabled() -> bool:
    """2026-11-16 R3 ④: 고객 경로의 DB 예비 경로는 기본으로 끔 (RECO_DB_FALLBACK=1 일 때만 예전 동작)."""
    return os.getenv("RECO_DB_FALLBACK", "0") == "1"


def db_fallback_recommendations(
    q: str,
    priority: str = "ranking",
    session_id: str | None = None,
):
    """DB 예비 경로 (vw_ai_recommendation_final). 2026-11-10: 관리자 근거 화면이 주 경로 없이 부를 수 있게
    natural_language_recommendations 에서 떼어 냄 — 내용은 그대로."""
    cleaned_query = (
        q.replace("신뢰도 높은", "")
        .replace("가성비 좋은", "")
        .replace("고당도 품질 좋은", "")
        .replace("추천해줘", "")
        .replace("추천", "")
        .replace("부모님", "")
        .replace("선물용", "")
        .replace("선물", "")
        .replace("명절", "")
        .replace("어버이날", "")
        .strip()
    )

    keyword = f"%{cleaned_query}%"
    
    priority_to_mode = {
        "value": "price",
        "price": "price",
        "quality": "quality",
        "trust": "trust",
        "ranking": "ranking",
        "exploration": "exploration",
        "revisit": "revisit",
        "balanced": "balanced",
        "discovery": "discovery",
    }
    
    use_adaptive_sort = priority.endswith("_adaptive")

    base_priority = priority.replace("_adaptive", "")

    recommendation_mode = priority_to_mode.get(base_priority, "ranking")
    
    
    user_pref = None

    if session_id:
        with _get_canonical_engine().connect() as conn:
            user_pref = conn.execute(
                text("""
                    SELECT
                        price_affinity,
                        quality_affinity,
                        trust_affinity,
                        exploration_affinity
                    FROM user_preference_profile
                    WHERE session_id = :session_id
                """),
                {"session_id": session_id},
            ).mappings().first()
            
    fruit_pref = None

    if session_id:
        with _get_canonical_engine().connect() as conn:
            fruit_pref = conn.execute(
                text("""
                    SELECT
                        fruit_name,
                        preference_score,
                        click_count
                    FROM user_fruit_preference
                    WHERE session_id = :session_id
                    ORDER BY preference_score DESC
                    LIMIT 1
                """),
                {"session_id": session_id},
            ).mappings().first()

    session_context = None

    if session_id:
        with _get_canonical_engine().connect() as conn:
            session_context = get_session_context(
                conn,
                session_id,
            )


    # 2026-11-10: 모든 정렬 끝에 r.product_url을 둔다. 동점이 많아(상위 10 결과 63개 중 55개)
    # DB가 정한 임의 순서로 LIMIT 10에 드는 상품이 바뀌었다. 아래 Python 정렬은 안정 정렬이라
    # 이 순서를 그대로 이어받는다.
    if use_adaptive_sort:
        order_by_clause = """
            ORDER BY
                (
                    r.final_recommendation_score
                    + COALESCE(mb.mode_boost, 0)
                    + COALESCE(pb.product_boost, 0)
                ) DESC,
                r.product_url
        """

    elif base_priority == "discovery":
        order_by_clause = """
            ORDER BY
                CASE
                    WHEN COALESCE(r.impression_count, 0) BETWEEN 10 AND 150
                         AND COALESCE(r.click_count, 0) >= 1
                         AND COALESCE(r.ctr_pct, 0) >= 5
                    THEN 0
                    ELSE 1
                END,
                COALESCE(r.ctr_pct, 0) DESC,
                COALESCE(r.click_count, 0) DESC,
                r.final_recommendation_score DESC,
                r.product_url
        """

    elif base_priority == "exploration":
        order_by_clause = """
            ORDER BY
                CASE
                    WHEN COALESCE(r.impression_count, 0) BETWEEN 1 AND 30 THEN 0
                    WHEN COALESCE(r.impression_count, 0) = 0 THEN 1
                    ELSE 2
                END,
                COALESCE(r.ctr_pct, 0) DESC,
                r.final_recommendation_score DESC,
                r.product_url
        """

    else:
        order_by_clause = """
            ORDER BY r.final_recommendation_score DESC, r.product_url
        """

    use_behavior = RANKING_USE_BEHAVIOR
    discovery_filter = """
            AND (
                :recommendation_mode != 'discovery'
                OR (
                    COALESCE(r.click_count, 0) >= 1
                    AND COALESCE(r.ctr_pct, 0) >= 5
                )
            )""" if use_behavior else ""
    if not use_behavior:
        # 행동 가점 없는 점수: 고당도 기본 점수(trust_first) + 가격 하락. 동점은 product_url 순.
        order_by_clause = """
            ORDER BY ranking_base_score DESC, r.product_url
        """

    sql = text(f"""
        SELECT
            r.fruit_name,
            r.product_name,
            r.seller_name,
            r.platform_name,
            r.price,
            s.price AS db_sale_price,
            s.original_price AS db_original_price,
            s.discount_rate AS db_discount_rate,
            s.member_price AS db_member_price,
            s.benefit_price AS db_benefit_price,
            s.max_benefit_price AS db_max_benefit_price,
            s.price_per_100g AS db_price_per_100g,
            s.weight_g AS db_weight_g,
            r.unit_price_per_kg,
            r.sale_price,
            r.coupon_name,
            r.coupon_amount,
            r.coupon_rate,
            r.final_price,
            r.effective_price,
            r.final_discount_rate,
            r.discount_freshness_status,
            r.discount_rate,
            r.is_high_brix,
            r.review_count,
            r.rating,
            r.final_recommendation_score,
            r.final_recommendation_label,
            r.recommendation_reason,
            r.recommendation_label,
            r.product_url,
            r.price_drop_boost,
            r.price_drop_label,
            r.price_change_pct,
            r.trust_first_score AS view_trust_first_score,
            ROUND(LEAST(100, COALESCE(r.trust_first_score, 0) + COALESCE(r.price_drop_boost, 0))::numeric, 1)
                AS ranking_base_score,
            r.adaptive_score AS view_adaptive_score,
            r.adaptive_score_v3 AS view_adaptive_score_v3,
            r.ctr_boost AS view_ctr_boost,
            r.rank_ctr_boost AS view_rank_ctr_boost,
            s.collected_at AS db_price_collected_at,
            COALESCE(r.impression_count, 0) AS impression_count,
            COALESCE(r.click_count, 0) AS click_count,
            COALESCE(r.ctr_pct, 0) AS ctr_pct,
            COALESCE(r.ctr_feedback_boost, 0) AS ctr_feedback_boost,
            COALESCE(mb.mode_boost, 0) AS mode_boost,
            COALESCE(pb.product_boost, 0) AS product_boost,
            COALESCE(upp.preference_score, 0) AS user_product_boost,
            COALESCE(ufp.preference_score, 0) AS fruit_affinity_boost
        FROM vw_ai_recommendation_final r

        LEFT JOIN LATERAL (
            SELECT
                s.price,
                s.original_price,
                s.discount_rate,
                s.member_price,
                s.benefit_price,
                s.max_benefit_price,
                s.price_per_100g,
                s.weight_g,
                s.collected_at
            FROM online_food_price_snapshot s
            -- 2026-11-10: URL이 같은 스냅샷만 붙인다. 이전에는 상품명만 같아도 붙어
            -- 다른 판매처 가격이 결합됐다(294건 중 12건). 없으면 뷰 가격·계산값을 쓴다.
            WHERE s.product_url = r.product_url
            ORDER BY s.collected_at DESC NULLS LAST, s.id DESC
            LIMIT 1
        ) s ON TRUE

        LEFT JOIN vw_recommendation_mode_boost mb
            ON mb.recommendation_mode = :recommendation_mode

        LEFT JOIN vw_product_boost pb
            ON pb.product_name = r.product_name
            
        LEFT JOIN user_product_preference upp
            ON upp.session_id = :session_id
           AND upp.product_name = r.product_name    
           
        LEFT JOIN user_fruit_preference ufp
            ON ufp.session_id = :session_id
           AND ufp.fruit_name = r.fruit_name
            
        WHERE
            (
                r.product_name ILIKE :keyword
                OR r.fruit_name ILIKE :keyword
            )
            {discovery_filter}
        {order_by_clause}
        LIMIT 10
        """)


    with _get_canonical_engine().connect() as conn:
        rows = conn.execute(
            sql,
            {
                "keyword": keyword,
                "recommendation_mode": recommendation_mode,
                "session_id": session_id or "",
            },
        ).mappings().all()
        
    items = []

    for idx, row in enumerate(rows, start=1):
        item = dict(row)
        item["recommendation_reason"] = present_recommendation_reason(
            item.get("recommendation_reason"), item
        )
        item["final_recommendation_label"] = present_recommendation_label(
            item.get("final_recommendation_label")
        )

        # ----------------------------------------------------------
        # Price Intelligence passthrough
        # vw_ai_recommendation_final에 없는 정상가/멤버십가를
        # online_food_price_snapshot 최신 row에서 보강해 API 응답에 포함합니다.
        # ----------------------------------------------------------
        db_sale_price = item.get("db_sale_price")
        db_original_price = item.get("db_original_price")
        db_discount_rate = item.get("db_discount_rate")
        db_member_price = item.get("db_member_price")
        db_benefit_price = item.get("db_benefit_price")
        db_max_benefit_price = item.get("db_max_benefit_price")
        db_price_per_100g = item.get("db_price_per_100g")
        db_weight_g = item.get("db_weight_g")

        if db_sale_price is not None:
            item["price"] = db_sale_price
            item["sale_price"] = db_sale_price
        else:
            item["sale_price"] = item.get("sale_price") or item.get("price")

        if db_original_price is not None:
            item["original_price"] = db_original_price

        if db_discount_rate is not None:
            item["discount_rate"] = db_discount_rate
        elif item.get("discount_rate") is None:
            item["discount_rate"] = item.get("final_discount_rate")

        item["member_price"] = db_member_price
        item["benefit_price"] = db_benefit_price
        item["max_benefit_price"] = db_max_benefit_price

        item["ai_estimated_price"] = (
            db_member_price
            or db_benefit_price
            or db_max_benefit_price
            or item.get("effective_price")
            or item.get("final_price")
            or item.get("sale_price")
            or item.get("price")
        )

        if db_weight_g is not None:
            item["weight_g"] = db_weight_g

        item["rank"] = idx

        base_score = float(
            (item.get("final_recommendation_score") if use_behavior else item.get("ranking_base_score")) or 0
        )

        mode_boost = float(
            item.get("mode_boost") or 0
        )

        product_boost = float(
            item.get("product_boost") or 0
        )
        
        user_product_boost = float(
            item.get("user_product_boost") or 0
        )
        user_product_boost = min(user_product_boost, 10)
        
        fruit_affinity_boost = float(
            item.get("fruit_affinity_boost") or 0
        )
        fruit_affinity_boost = min(fruit_affinity_boost, 5)
        
        revisit_boost = 0

        if user_product_boost >= 3:
            revisit_boost = 5

        context_boost = float(
            calculate_context_boost(q, item.get("product_name") or "")
        )

        personal_boost = 0

        if user_pref:
            if base_priority == "price":
                personal_boost = float(user_pref.get("price_affinity") or 0)
            elif base_priority == "quality":
                personal_boost = float(user_pref.get("quality_affinity") or 0)
            elif base_priority == "trust":
                personal_boost = float(user_pref.get("trust_affinity") or 0)
            elif base_priority == "exploration":
                personal_boost = float(user_pref.get("exploration_affinity") or 0)
                
            elif base_priority == "balanced":
                price_score = float(user_pref.get("price_affinity") or 0)
                quality_score = float(user_pref.get("quality_affinity") or 0)
                trust_score = float(user_pref.get("trust_affinity") or 0)
                exploration_score = float(user_pref.get("exploration_affinity") or 0)

                personal_boost = (
                    price_score
                    + quality_score
                    + trust_score
                    + exploration_score
                ) / 4

            personal_boost = min(personal_boost, 10)
            
        session_context_boost = calculate_session_context_boost(
            session_context,
            item,
            base_priority,
        )

        if not use_behavior:
            item["behavior_reference"] = {
                "mode_boost": mode_boost, "product_boost": product_boost, "personal_boost": personal_boost,
                "user_product_boost": user_product_boost, "fruit_affinity_boost": fruit_affinity_boost,
                "revisit_boost": revisit_boost, "session_context_boost": session_context_boost,
                "final_recommendation_score": item.get("final_recommendation_score"),
            }
            mode_boost = product_boost = personal_boost = 0
            user_product_boost = fruit_affinity_boost = revisit_boost = session_context_boost = 0

        item["ranking_score"] = base_score
        item["context_boost"] = context_boost

        # score 는 예전과 같은 뜻(뷰 최종 점수, 행동 가점 포함 — 참고값). 순위에 쓰는 값은 ranking_score.
        item["score"] = float(item.get("final_recommendation_score") or 0)
        
        if db_price_per_100g is not None:
            price_per_100g = db_price_per_100g
        else:
            price_per_100g = calculate_price_per_100g(item)
        item["price_per_100g"] = price_per_100g
        # 2026-11-11: 상품명에 중량 옵션·증정분이 있으면 안내 (DB 100g당이 있어도 고객에게는 알린다)
        item["weight_note"] = weight_note(item.get("product_name") or "")
        
        item["personal_boost"] = personal_boost
        
        item["user_product_boost"] = user_product_boost
        
        item["revisit_boost"] = revisit_boost
        
        item["fruit_affinity_boost"] = fruit_affinity_boost
        
        item["session_context_boost"] = session_context_boost

        item["adaptive_score"] = (
            base_score
            + mode_boost
            + product_boost
            + context_boost
            + personal_boost
            + fruit_affinity_boost
            + user_product_boost
            + revisit_boost
            + session_context_boost
        )

        item["recommendation_mode"] = recommendation_mode
        item["selected_priority"] = base_priority
        item["sort_mode"] = "adaptive" if use_adaptive_sort else "default"

        if SHOW_DEBUG_RANKING and base_priority in ["exploration", "discovery"]:
            print(
                "[RECOMMEND_SORT]",
                item.get("rank"),
                item.get("product_name"),
                "mode=", base_priority,
                "impression=", item.get("impression_count"),
                "click=", item.get("click_count"),
                "ctr=", item.get("ctr_pct"),
                "adaptive=", item.get("adaptive_score"),
            )

        items.append(item)

    if base_priority == "price":
        items = sorted(
            items,
            key=lambda x: (
                x.get("price_per_100g") or 999999,
                -(x.get("ranking_score") or 0),
                -(x.get("adaptive_score") or 0),
            ),
        )

    elif base_priority == "exploration" and use_behavior:
        # 탐색 추천은 아직 덜 노출된 상품과 실험 가치가 있는 상품을 우선합니다.
        items = sorted(
            items,
            key=lambda x: (
                safe_int(x.get("impression_count")),
                safe_int(x.get("click_count")),
                -(x.get("adaptive_score") or 0),
            ),
        )

    elif base_priority == "discovery" and use_behavior:
        # 발견 추천은 클릭 반응률과 클릭 수가 있는 숨은 상품을 우선합니다.
        items = sorted(
            items,
            key=lambda x: (
                -safe_float(x.get("ctr_pct")),
                -safe_int(x.get("click_count")),
                safe_int(x.get("impression_count")),
                -(x.get("adaptive_score") or 0),
            ),
        )

    else:
        items = sorted(
            items,
            key=lambda x: x.get("adaptive_score") or 0,
            reverse=True,
        )

    for idx, item in enumerate(items, start=1):
        item["rank"] = idx
        

    return {
        "summary": f"'{q}' 기준으로 추천 후보 {len(items)}개를 찾았습니다.",
        "items": items,
        "recommendation_path": NL_PATH_DB_FALLBACK,
    }

@app.get("/recommendations/revisit")
def revisit_recommendations(
    session_id: str,
    limit: int = 4,
):
    with _get_canonical_engine().connect() as conn:
        top_fruit = conn.execute(
            text("""
                SELECT fruit_name
                FROM vw_user_top_fruit
                WHERE session_id = :session_id
                ORDER BY fruit_rank
                LIMIT 1
            """),
            {"session_id": session_id},
        ).mappings().first()

    if not top_fruit:
        return {
            "summary": "아직 재방문 추천을 만들 만큼의 관심 데이터가 없습니다.",
            "items": [],
            "recommendation_path": NL_PATH_NOT_CALLED,
        }

    fruit_name = top_fruit["fruit_name"]

    result = natural_language_recommendations(
        q=fruit_name,
        priority="balanced_adaptive",
        session_id=session_id,
    )

    return {
        "summary": f"최근 관심이 많았던 '{fruit_name}' 기준으로 다시 볼 만한 상품을 추천했어요.",
        "fruit_name": fruit_name,
        "items": result.get("items", [])[:limit],
        # Slicing preserves the /nl order and the existing item ranks.
        "recommendation_path": result.get("recommendation_path", NL_PATH_UNKNOWN),
    }

# B2B evidence routes — 관리자 로그인 필요 (2026-10-29: 클라우드 공개 전 보호, 화면은 /admin/b2b/evidence)
from fastapi import Depends as _Depends

from app.admin.auth import require_admin as _require_admin
from app.api.b2b_routes import router as b2b_router
app.include_router(b2b_router, dependencies=[_Depends(_require_admin)])

# 관리자 백엔드 (/admin: 운영 탭 · B2B 탭) — integrated_system 소비자 백엔드 · B2B 콘솔을 옮김
from app.admin.routes import router as admin_router
app.include_router(admin_router)

# 공개 트렌드 글 (2단계, 2026-11-16) — 서버가 그리는 /trends 페이지, 승인된 글만
from app.api.trend_routes import router as trend_router
app.include_router(trend_router)

# B2B 입찰 폐쇄몰 직원 화면 (2026-11-24) — /corp/{발주처}, 1인 1코드 입장, 검색 노출 막음
from app.api.corpmall_routes import router as corpmall_router
app.include_router(corpmall_router)
# B2B 문의 창구 (2026-11-24) — /biz/inquiry, 문의 접수만 (보내기 기능 없음, 검색 노출 막음)
from app.api.b2b_inquiry_routes import router as b2b_inquiry_router
app.include_router(b2b_inquiry_router)
# 셀러 센터 ① (창 5, 2026-11-25) — /seller, 초대 코드 입장, 셀러 간 격리, 검색 노출 막음
from app.api.seller_routes import router as seller_router
app.include_router(seller_router)
# 인스타그램 작업실 (2026-12-29) — /admin/instagram(trendguide) · /seller/instagram(미니숍 셀러), 올리기 기능 없음
from app.api.instagram_routes import router as instagram_router
app.include_router(instagram_router)
# 입점 신청 (창 5, 2026-11-25) — /join, 서류 제출 → AI 1차 분석 → 체험 코드 자동, 입점 승인은 운영자
from app.api.join_routes import router as join_router
app.include_router(join_router)
# 미니숍 고객 공개 · UCP 공개 (창 5, 2026-11-25) — SHOP_PUBLIC=test|1 일 때만, 아니면 404
from app.api.shop_routes import router as shop_router
app.include_router(shop_router)

# 해외 직구 (2026-11-26) — Shopify Global Catalog, 한국 배송 상품만, 저장·캐시 없음, 결제는 판매처
from app.api.direct_routes import router as direct_router
app.include_router(direct_router)

# Conversation API (shopping + recipe) for the React front end
from app.api.chat_routes import router as chat_router
app.include_router(chat_router)

# 인터넷 공개 보호 (2026-11-05 p43) — PUBLIC_MODE=1 일 때 Cloudflare 를 거친 요청만: 예전 API·문서 차단, 대화 요청 수 제한
from app.public_guard import install as install_public_guard
install_public_guard(app)

# 고객 화면 (React 빌드 결과, frontend/dist) — 2026-11-02: 화면과 API를 같은 주소(:8001)에서. 반드시 마지막에 등록
from app.web_frontend import mount_frontend
mount_frontend(app)
