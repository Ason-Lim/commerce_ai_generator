"""브랜드커넥트 상품 찾기 (2026-11-17) — 키워드를 넣으면 쇼핑커넥트 링크를 발급할 상품 후보 3~5개.

자료: food_recommend 식품 모니터링의 브랜드커넥트 수집분(shop_monitor.db, 읽기 전용). .env SHOP_MONITOR_DB 로 위치 변경.
순서 (2026-11-18, bc_fields_probe 결과): 브랜드커넥트 응답에 판매량은 없고 리뷰 수·평점(reviewInfo)이 있다 →
'키워드 관련성 → 리뷰 수 → 평점 → 수수료율 → 할인율'. 리뷰는 수집기가 2026-11-18부터 저장하므로 그 전 수집분은 0 → 수수료율 순과 같다.
응답의 shortenUrl 은 이 계정이 이미 발급한 링크 → bc_link 로 넘겨 링크 입력 칸을 채우고, link_owner() 로 '이 링크가 어느 상품 것인지' 확인한다.
가격은 수집 시점 값이라 글에 그대로 쓰지 않는다. 주류·건강기능식품(선택)·식품 아닌 상품·실적 제외 유형은 뺀다.

카테고리 (2026-11-30): 식품 말고도 생활잡화·리빙·주방·가전·디지털·레포츠·전체로 찾는다. '식품 아님' 필터(NON_FOOD)는
식품에서만 쓰고, 다른 카테고리에서는 거꾸로 식품으로 보이는 상품을 '다른 카테고리'로 뺀다 (상품군 판정은 B2B 기념품 키워드 사전).
매일 수집(food_recommend)은 식품 키워드만 읽으므로, 비식품 키워드는 화면의 '키워드 모아 읽기'로 bc_refresh.py 를 키워드마다
차례로 돌려 같은 DB 에 넣는다 (읽기 전용 · 링크 발급 안 함). 키워드 → 카테고리 기록은 data_dir()/brandconnect_categories.json.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import threading
from datetime import date
from pathlib import Path

from app.services.affiliate.naver_shopping_connect import is_alcohol_related, validate_product

DEFAULT_DB = Path("~/food_recommend/shop_monitor/data/shop_monitor.db")
HEALTH = re.compile(r"영양제|비타민|유산균|프로바이오틱스|오메가|루테인|콜라겐|밀크씨슬|멜라토닌|홍삼|건강기능|캡슐|정\s*\d+\s*(?:개|정)|"
                    r"마그네슘|아연|철분|엽산|코엔자임|글루코사민|보스웰리아|다이어트")
# 식품이 아닌 상품 (브랜드커넥트 검색은 분류 없이 상품명으로 걸리므로 '감태 크림'·'빼빼로데이 향수' 같은 것이 섞인다)
NON_FOOD = re.compile(r"크림|화장품|스킨|로션|세럼|앰플|토너|마스크팩|향수|퍼퓸|디퓨저|샴푸|바디|비누|꽃다발|조화|프리저브드|"
                      r"케이스|포장|상자|용기|봉투|리본|스티커|인형|키링|머그|텀블러|의류|양말|장난감|강아지|고양이|애견|반려|펫|"
                      r"브러시|브러쉬|도구|실리콘|몰드|베이킹\s*틀|초코향|향\s*\d+종|드레스퍼퓸|조명|레일|기구")


# ── 카테고리 (2026-11-30) ────────────────────────────────────────
# 키워드 후보는 B2B 기념품 키워드 사전(app/admin/b2b/data/gift_keywords.json)의 상품군에서 가져온다.
CATEGORIES: dict[str, dict] = {
    "식품": {"groups": ("신선식품", "가공식품", "건강식품"), "hint": "예: 사과, 감태"},
    "생활잡화": {"groups": ("생활용품", "기타"), "hint": "예: 수건, 우산, 파우치"},
    "리빙·주방": {"groups": ("주방용품",), "hint": "예: 텀블러, 디퓨저, 식기"},
    "가전·디지털": {"groups": ("가전제품",), "hint": "예: 무선청소기, 가습기"},
    "레포츠": {"groups": ("레포츠용품",), "hint": "예: 캠핑의자, 요가매트"},
    "전체": {"groups": (), "hint": "예: 아무 상품명"},
}
DEFAULT_CATEGORY = "식품"
FOOD_GROUPS = {"신선식품", "가공식품", "건강식품"}
# 사전에서는 생활용품이지만 '리빙'으로 보는 말, 사전에 없는 리빙 말
LIVING_WORDS = ("디퓨저", "캔들", "담요")
LIVING_EXTRA = ("무드등", "쿠션", "수납함", "방향제")
NOT_PRODUCT = ("모바일상품권", "지역 특산품", "웰컴키트")   # 브랜드커넥트 상품 검색어로 쓰기 어려운 말
COLLECT_MAX = 15


def category_of(name: str | None) -> str:
    c = (name or "").strip()
    return c if c in CATEGORIES else DEFAULT_CATEGORY


def _gift_dict() -> dict:
    try:
        from app.admin.b2b.gift_keywords import dictionary
        return dictionary()
    except Exception:                                  # noqa: BLE001 — 사전 모듈을 못 쓰면 시드 파일만 읽는다
        seed = Path(__file__).resolve().parents[2] / "admin" / "b2b" / "data" / "gift_keywords.json"
        try:
            return json.loads(seed.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"groups": {}}


def _group_of(text: str | None) -> str | None:
    try:
        from app.admin.b2b.gift_keywords import group_by_words
        return group_by_words(text)
    except Exception:                                  # noqa: BLE001
        return None


def _looks_food(title: str | None) -> bool:
    """식품 낱말은 있고 비식품 낱말(사전의 생활·주방·가전·레포츠·기타 말, NON_FOOD)은 없을 때만 식품으로 본다
    — '사과 모양 수건'·'꿀 텀블러' 같은 상품을 생활잡화·리빙에서 빼지 않게."""
    t = title or ""
    if NON_FOOD.search(t):
        return False
    try:
        from app.admin.b2b.gift_keywords import _strict_rx, _word_rx
    except Exception:                                  # noqa: BLE001
        return False
    food = False
    for g, items in (_gift_dict().get("groups") or {}).items():
        for it in items:
            if any(re.search(_strict_rx(w) if it.get("strict") else _word_rx(w), t) for w in [it["kw"], *it.get("syn", [])]):
                if g in FOOD_GROUPS:
                    food = True
                else:
                    return False
    return food


def _cat_of_group(group: str | None, word: str = "") -> str | None:
    if not group:
        return None
    if any(w in (word or "") for w in LIVING_WORDS):
        return "리빙·주방"
    for c, meta in CATEGORIES.items():
        if group in meta["groups"]:
            return c
    return None


def seed_keywords(category: str) -> list[str]:
    """카테고리의 키워드 후보 (사전 순서). 전체는 빈 목록."""
    cat = category_of(category)
    groups = _gift_dict().get("groups") or {}
    out: list[str] = []
    for g in CATEGORIES[cat]["groups"]:
        for it in groups.get(g) or []:
            kw = it.get("kw") or ""
            if not kw or kw in NOT_PRODUCT:
                continue
            if (_cat_of_group(g, kw) or cat) == cat:
                out.append(kw)
    if cat == "리빙·주방":
        for g in groups.values():
            out += [it["kw"] for it in g if any(w in it.get("kw", "") for w in LIVING_WORDS)]
        out += list(LIVING_EXTRA)
    return list(dict.fromkeys(out))


def _map_path(env=None) -> Path:
    source = os.environ if env is None else env
    raw = (source.get("BC_CATEGORY_FILE") or "").strip()
    if raw:
        return Path(raw).expanduser()
    from app.admin.shared.config import data_dir
    return data_dir() / "brandconnect_categories.json"


def keyword_categories(env=None) -> dict[str, str]:
    try:
        d = json.loads(_map_path(env).read_text(encoding="utf-8"))
        return {k: category_of(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def remember_category(keyword: str, category: str, env=None) -> None:
    cat = category_of(category)
    kw = (keyword or "").strip()
    if not kw or cat == "전체":
        return
    d = keyword_categories(env)
    if d.get(kw) == cat:
        return
    d[kw] = cat
    p = _map_path(env)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def category_of_keyword(keyword: str, env=None) -> str:
    """기록(모아 읽기 때 고른 카테고리) → 사전 상품군 → 식품 (매일 수집은 식품 키워드)."""
    return (keyword_categories(env).get(keyword) or _cat_of_group(_group_of(keyword), keyword)
            or DEFAULT_CATEGORY)


def keywords(category: str, *, path: Path | None = None, env=None, days: int = 60) -> dict:
    """카테고리의 수집된 키워드 {keyword, rows, last} + 아직 안 모은 후보 키워드."""
    cat = category_of(category)
    p = path or db_path(env)
    collected: list[dict] = []
    if p.is_file():
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT keyword, count(*), max(snap_date) FROM snapshots WHERE source='brandconnect' "
                "AND snap_date >= date((SELECT max(snap_date) FROM snapshots WHERE source='brandconnect'), ?) "
                "GROUP BY keyword ORDER BY count(*) DESC", (f"-{int(days)} day",)).fetchall()
        except sqlite3.Error:
            rows = []
        finally:
            con.close()
        for kw, n, last in rows:
            c = category_of_keyword(kw, env)
            if cat == "전체" or c == cat:
                collected.append({"keyword": kw, "rows": int(n), "last": last, "category": c})
    have = {x["keyword"] for x in collected}
    suggested = [k for k in seed_keywords(cat) if k not in have]
    return {"category": cat, "collected": collected, "suggested": suggested[:40],
            "categories": [{"name": c, "hint": m["hint"]} for c, m in CATEGORIES.items()]}


def bc_products_url(env=None) -> str:
    """브랜드커넥트 '상품 찾기' 화면 주소 (발급하러 가기 창). 채널 번호는 수집기와 같은 BC_CREATOR_ID."""
    source = os.environ if env is None else env
    creator = re.sub(r"\D", "", source.get("BC_CREATOR_ID") or "") or "1002780659135584"
    return f"https://brandconnect.naver.com/{creator}/affiliate/products"


def db_path(env=None) -> Path:
    source = os.environ if env is None else env
    raw = (source.get("SHOP_MONITOR_DB") or "").strip()
    return Path(raw).expanduser() if raw else DEFAULT_DB.expanduser()


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s or "").lower()


def relevance(title: str, keyword: str) -> int:
    """2 = 상품명에 키워드 그대로, 1 = 키워드 낱말이 모두 들어 있음, 0 = 아님."""
    t, k = _flat(title), _flat(keyword)
    if k and k in t:
        return 2
    words = [w for w in re.split(r"\s+", (keyword or "").strip().lower()) if w]
    return 1 if len(words) > 1 and all(w in t for w in words) else 0


def find(keyword: str, n: int = 5, *, exclude_health: bool = True, path: Path | None = None,
         today: date | None = None, category: str = DEFAULT_CATEGORY) -> dict:
    kw = (keyword or "").strip()
    out = {"keyword": kw, "items": [], "snap_date": None, "age_days": None, "basis": "관련성 → 리뷰 수 → 평점 → 수수료율",
           "note": "판매량 자료는 없어 리뷰 수를 인기 대신 써요. 가격은 수집 시점 값이라 글에 그대로 쓰지 마세요.",
           "has_reviews": False,
           "status": "ok", "excluded": {"alcohol": 0, "health": 0, "non_food": 0, "other_category": 0, "not_relevant": 0},
           "bc_url": bc_products_url(), "category": category_of(category)}
    cat = out["category"]
    food = cat == "식품"
    p = path or db_path()
    if not kw:
        return {**out, "status": "empty"}
    if not p.is_file():
        return {**out, "status": "no_data", "note": f"브랜드커넥트 수집 자료를 찾지 못했어요 ({p})."}
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        con.row_factory = sqlite3.Row
        snap = con.execute("SELECT max(snap_date) FROM snapshots WHERE source='brandconnect'").fetchone()[0]
        if not snap:
            return {**out, "status": "no_data", "note": "브랜드커넥트 수집 자료가 비어 있어요."}
        like = "%" + "%".join(_flat(kw)) + "%"           # 띄어쓰기 달라도 넓게 고른 뒤 아래에서 다시 거른다
        rows = con.execute(
            "SELECT snap_date, keyword, title, mall, price, discount_rate, commission, link, product_key, rating, review_count "
            "FROM snapshots WHERE source='brandconnect' AND snap_date >= date(?, '-30 day') "
            "AND (keyword = ? OR replace(title, ' ', '') LIKE ?) ORDER BY snap_date DESC",
            (snap, kw, like)).fetchall()
    finally:
        con.close()
    seen, items = set(), []
    for r in rows:
        key = (r["title"], r["mall"])
        if key in seen:
            continue                                  # 같은 상품은 가장 최근 수집분만
        seen.add(key)
        if is_alcohol_related(r["title"]):
            out["excluded"]["alcohol"] += 1
            continue
        if exclude_health and cat in ("식품", "전체") and HEALTH.search(r["title"] or ""):
            out["excluded"]["health"] += 1
            continue
        if food and NON_FOOD.search(r["title"] or ""):
            out["excluded"]["non_food"] += 1
            continue
        if not food and cat != "전체" and _looks_food(r["title"]):
            out["excluded"]["other_category"] += 1      # 생활잡화로 찾았는데 '수건 케이크' 같은 식품
            continue
        if validate_product(r["title"] or ""):
            continue
        rel = relevance(r["title"], kw)
        if rel == 0:
            out["excluded"]["not_relevant"] += 1      # 수집 키워드는 같지만 상품명이 어긋난 것 ('감태' → 멜라토닌)
            continue
        items.append({"title": r["title"], "mall": r["mall"], "price_at_snapshot": r["price"],
                      "discount_rate": r["discount_rate"], "commission_rate": r["commission"],
                      "snap_date": r["snap_date"], "relevance": rel, "collected_keyword": r["keyword"],
                      "bc_link": r["link"] or None, "review_count": int(r["review_count"] or 0),
                      "rating": r["rating"]})
    items.sort(key=lambda x: (-x["relevance"], -x["review_count"], -(x["rating"] or 0),
                              -(x["commission_rate"] or 0), -(x["discount_rate"] or 0)))
    if not any(x["review_count"] for x in items):
        out["basis"] = "관련성 → 수수료율 (리뷰 자료는 다음 수집부터)"
    today = today or date.today()
    age = (today - date.fromisoformat(snap)).days
    return {**out, "items": items[:max(1, min(int(n or 5), 10))], "snap_date": snap, "age_days": age,
            "stale": age > 3}


def same_product(a: str, b: str) -> bool:
    """상품명 비교 — 띄어쓰기를 무시하고 같거나 한쪽이 다른 쪽을 품으면 같은 상품으로 본다 (잘라 붙인 이름 허용)."""
    fa, fb = _flat(a), _flat(b)
    return bool(fa and fb) and (fa == fb or fa in fb or fb in fa)


def link_owner(link: str, *, path: Path | None = None) -> dict | None:
    """브랜드커넥트 수집분에서 이 발급 링크(shortenUrl)가 붙어 있던 상품 {title, mall, snap_date}. 모르면 None."""
    link = (link or "").strip()
    p = path or db_path()
    if not link or not p.is_file():
        return None
    try:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        r = con.execute("SELECT title, mall, snap_date FROM snapshots WHERE source='brandconnect' AND link = ? "
                        "ORDER BY snap_date DESC LIMIT 1", (link,)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        con.close()
    return {"title": r[0], "mall": r[1], "snap_date": r[2]} if r else None


def issued_links(registered: set[str], keyword: str | None = None, *, path: Path | None = None,
                 days: int = 30) -> dict:
    """브랜드커넥트에서 이미 발급했지만(수집분의 shortenUrl) 등록부에 아직 없는 링크 (2026-11-18 '발급한 링크 불러오기').
    발급은 사람이 브랜드커넥트 화면에서 하고, 여기서는 수집 자료를 읽기만 한다. 같은 링크는 가장 최근 수집분 하나.
    주류는 블로그에도 쓰지 않으므로 뺀다. 가격은 수집 시점 값(할인가)이라 화면에서 확인하도록 메모를 남긴다."""
    p = path or db_path()
    out = {"items": [], "snap_date": None, "status": "ok"}
    if not p.is_file():
        return {**out, "status": "no_data"}
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        con.row_factory = sqlite3.Row
        snap = con.execute("SELECT max(snap_date) FROM snapshots WHERE source='brandconnect'").fetchone()[0]
        if not snap:
            return {**out, "status": "no_data"}
        sql = ("SELECT snap_date, keyword, title, mall, price, discount_rate, commission, link, rating, review_count "
               "FROM snapshots WHERE source='brandconnect' AND link != '' AND snap_date >= date(?, ?)")
        args: list = [snap, f"-{int(days)} day"]
        kw = (keyword or "").strip()
        if kw:
            sql += " AND (keyword = ? OR replace(title, ' ', '') LIKE ?)"
            args += [kw, "%" + "%".join(_flat(kw)) + "%"]
        rows = con.execute(sql + " ORDER BY snap_date DESC", args).fetchall()
    finally:
        con.close()
    seen = set(registered)
    for r in rows:
        link = (r["link"] or "").strip()
        if not link or link in seen or is_alcohol_related(r["title"] or ""):
            continue
        seen.add(link)
        out["items"].append({"keyword": r["keyword"], "title": r["title"], "mall": r["mall"],
                             "price_at_snapshot": r["price"], "discount_rate": r["discount_rate"],
                             "commission_rate": r["commission"], "link": link, "snap_date": r["snap_date"],
                             "review_count": int(r["review_count"] or 0), "rating": r["rating"]})
    return {**out, "snap_date": snap}


# ── 키워드 하나 다시 읽기 (2026-11-18 '발급한 링크 불러오기' 2부) ──────────────────────
# 식품 모니터링의 tools/bc_refresh.py 를 따로 실행한다 (수집기와 같은 로그인 세션·읽기 전용·링크 발급 안 함).
# 화면에서 부르므로 한 번에 하나만, 시간 제한을 둔다. 로그인이 풀려 있으면 스크립트가 바로 실패를 알린다.
_REFRESH_LOCK = threading.Lock()


def shop_dir(env=None) -> Path:
    return db_path(env).parent.parent


def _python(base: Path, env) -> str:
    raw = (env.get("SHOP_MONITOR_PYTHON") or "").strip()
    if raw:
        return str(Path(raw).expanduser())
    venv = base / ".venv" / "bin" / "python"
    return str(venv) if venv.is_file() else "python3"


def refresh_keyword(keyword: str, *, env=None, run=subprocess.run) -> dict:
    """{ok, keyword, rows, snap_date, message}. run 은 테스트에서 바꿔 끼운다."""
    source = os.environ if env is None else env
    kw = (keyword or "").strip()
    if not kw or len(kw) > 40:
        return {"ok": False, "keyword": kw, "rows": 0, "message": "키워드는 1~40자로 넣어 주세요."}
    base = shop_dir(source)
    script = base / "tools" / "bc_refresh.py"
    if not script.is_file():
        return {"ok": False, "keyword": kw, "rows": 0, "message": f"다시 읽기 스크립트를 찾지 못했어요 ({script})."}
    if not _REFRESH_LOCK.acquire(blocking=False):
        return {"ok": False, "keyword": kw, "rows": 0, "message": "다른 키워드를 다시 읽는 중이에요. 잠시 후 다시 눌러 주세요."}
    try:
        timeout = int(source.get("BC_REFRESH_TIMEOUT") or 150)
        try:
            proc = run([_python(base, source), str(script), kw], cwd=str(base), capture_output=True, text=True,
                       timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"ok": False, "keyword": kw, "rows": 0, "message": f"{timeout}초 안에 끝나지 않았어요. 잠시 후 다시 해 주세요."}
        except OSError as e:
            return {"ok": False, "keyword": kw, "rows": 0, "message": f"실행하지 못했어요: {e}"}
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
        try:
            res = json.loads(lines[-1])
        except (IndexError, ValueError):
            tail = (proc.stderr or "").strip().splitlines()[-1:] or ["결과가 없어요"]
            return {"ok": False, "keyword": kw, "rows": 0, "message": f"다시 읽기 실패: {tail[0][:200]}"}
        return {"ok": bool(res.get("ok")), "keyword": kw, "rows": int(res.get("rows") or 0),
                "snap_date": res.get("snap_date"), "message": str(res.get("message") or "")[:300]}
    finally:
        _REFRESH_LOCK.release()


# ── 카테고리 키워드 모아 읽기 (2026-11-30) ───────────────────────────────
# 비식품 키워드는 매일 수집에 없으므로 화면에서 고른 키워드를 bc_refresh.py 로 하나씩 차례로 읽는다 (읽기 전용).
# 한 번에 한 작업만, 키워드 COLLECT_MAX 개까지. 화면은 collect_status() 를 몇 초마다 읽는다.
_JOB: dict = {"running": False, "category": None, "total": 0, "done": [], "current": None, "started": None,
              "finished": None}
_JOB_LOCK = threading.Lock()


def collect_status() -> dict:
    with _JOB_LOCK:
        return json.loads(json.dumps(_JOB))


def _run_collect(kws: list[str], cat: str, env, refresh) -> None:
    from datetime import datetime
    for kw in kws:
        with _JOB_LOCK:
            _JOB["current"] = kw
        try:
            r = refresh(kw, env=env) if env is not None else refresh(kw)
        except Exception as e:                       # noqa: BLE001 — 한 키워드 실패로 나머지를 멈추지 않는다
            r = {"ok": False, "keyword": kw, "rows": 0, "message": str(e)[:200]}
        if r.get("ok"):
            remember_category(kw, cat, env)
        with _JOB_LOCK:
            _JOB["done"].append({"keyword": kw, "ok": bool(r.get("ok")), "rows": int(r.get("rows") or 0),
                                 "message": str(r.get("message") or "")[:200]})
        if not r.get("ok") and "로그인" in str(r.get("message") or ""):
            break                                    # 로그인이 풀렸으면 나머지도 실패하므로 멈춘다
    with _JOB_LOCK:
        _JOB.update(running=False, current=None, finished=datetime.now().strftime("%H:%M:%S"))


def start_collect(keywords_: list[str], category: str, *, env=None, refresh=None, wait: bool = False) -> dict:
    """키워드들을 차례로 다시 읽기 시작한다. wait=True 면 끝날 때까지 기다린다 (테스트)."""
    from datetime import datetime
    cat = category_of(category)
    kws = list(dict.fromkeys(k.strip() for k in keywords_ or [] if k and k.strip() and len(k.strip()) <= 40))
    if not kws:
        return {**collect_status(), "ok": False, "message": "읽을 키워드가 없어요."}
    kws = kws[:COLLECT_MAX]
    with _JOB_LOCK:
        if _JOB["running"]:
            return {**json.loads(json.dumps(_JOB)), "ok": False, "message": "이미 모아 읽는 중이에요."}
        _JOB.update(running=True, category=cat, total=len(kws), done=[], current=None,
                    started=datetime.now().strftime("%H:%M:%S"), finished=None, keywords=kws)
    t = threading.Thread(target=_run_collect, args=(kws, cat, env, refresh or refresh_keyword), daemon=True)
    t.start()
    if wait:
        t.join()
    return {**collect_status(), "ok": True, "message": f"{len(kws)}개 키워드를 차례로 읽어요 (키워드당 10~30초)."}
