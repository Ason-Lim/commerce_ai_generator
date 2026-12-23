"""홈 '함께 보면 좋은 상품' (2026-11-23 사용자 결정 · 2026-12-10 관계별 추천으로 고도화).

2026-12-10 사용자 PDF('양파를 봤는데 우유가 같은 요리/식재료') · GPT 검토 반영 — 설계 claude/together_relations_2026-12-10.md
* **서버에 개인 기록을 새로 만들지 않는다.** 출발점(문맥)은 이 순서로:
  1. 지금 대화의 준비 목록(요리·재료 상태·빼기 조건) — 브라우저가 보낸 대화 번호로 읽기만. 맞춤 추천을 꺼도 쓴다(고객이 직접 한 요청).
  2. 이 브라우저가 최근 누른 품목 낱말 최대 5개(localStorage, 본문으로만) — '맞춤 끄기'면 보내지 않음.
  3. 둘 다 없으면 쿠팡 식품 랭킹 1위 품목(personal=false, 문구로 밝힘).
* 상품 묶음(pool) = 쿠팡 식품 랭킹(메모리 10분) + 승인된 트렌드 글 상품 (+ 이색 요리 대안만 쿠팡 검색, 메모리 10분).
* 추천 관계(kind) — 이유는 실제로 쓴 관계에서만 만든다:
  1. recipe   함께 쓰는 재료 — 준비 중인 요리('준비 중인 해물파전에 쓸 쪽파') · 고른 요리('카레에 함께 쓰는 감자') ·
              재료만 눌렀으면 관계 표의 요리 2개까지 '만든다면'('카레를 만든다면 함께 볼 감자') — 요리를 정했다고 단정하지 않음.
  2. alt_dish 이색 요리 대안 — 같은 조리 방식의 다른 요리 믹스(해물파전 → 반쎄오·오코노미야키). 기본 재료와 분리, 인기 표현 없음.
  3. compare  비교해 볼 상품 — 최근 본 품목과 같은 품목의 다른 상품, 2개까지.
  4. tag      같은 종류 — 넓은 '요리/식재료'를 채소·유제품·면 등으로 나눈 묶음, 6개까지.
  5. explore  새로 둘러보기 — 다른 묶음에서 하나씩, 맞춤이면 4개까지.
* 같은 품목(상품명 마지막 낱말) 상품은 한 번만 · 60개는 상한일 뿐 관련 없는 상품으로 채우지 않는다.
* 소금·마늘·식용유 등 기본 재료도 빼지 않는다(집에 있다고 가정하지 않음) — 순서만 뒤로. 준비 목록에서 '있음·고름·빼기'면 보류.
* 순서 안에서는 쿠팡 순위(트렌드 글 상품은 그 뒤) — 제휴 수수료는 순서에 쓰지 않음. '인기'·'구매' 말을 쓰지 않음.
* 다른 고객 클릭 기반(함께 누른 상품·많이 누른 상품)은 2차 — 클릭이 쌓이고 기준(서로 다른 세션 3·5곳)을 넘을 때만.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
from functools import lru_cache
from pathlib import Path

from app.services.trends import coupang_best as cb, tags as tagmod

MAX_SEEDS = 5
SEED_MAX_LEN = 20
LIMITS = {"home": 60, "full": 60}     # 2026-11-27 사용자 요청으로 30 → 60개 (화면은 6개 + 더보기·접기 그대로)
# 기본 재료 — 2026-12-10부터 빼지 않고 순서만 뒤로 (집에 있다고 가정하지 않음)
TRIVIAL = {"소금", "설탕", "물", "식용유", "참기름", "들기름", "후추", "깨소금", "통깨", "깨", "간장", "식초", "다진마늘",
           "다진파", "마늘", "파", "대파", "청주", "맛술", "올리고당", "물엿", "꿀", "밀가루", "전분", "녹말", "고춧가루"}
DISCLOSURE = ("이 영역의 상품 링크는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다. "
              "수수료는 순서에 영향을 주지 않아요.")
NOTE_PERSONAL = "맞춤 추천 · 이 브라우저에서 최근 누른 품목 기준"   # 개인정보 설명은 처리방침 한 곳(/#/privacy)
NOTE_GENERAL = "일반 추천 · 쿠팡 식품 랭킹 1위 '{seed}' 기준과 여러 카테고리 둘러보기"
NOTE_PLAN = "준비 중인 {dish} 기준"
ALT_NOTE = "제품마다 추가 재료와 조리 방법이 달라요 — 판매처 안내를 확인해 주세요."
REL_PATH = Path(__file__).resolve().parents[3] / "data" / "together_relations.yaml"
CAPS = {"compare": 2, "tag": 6, "alt_dish": 2, "explore_personal": 4, "explore_general": 12,
        "plan_ing": 8, "dish_ing": 6, "maybe_ing": 3, "maybe_dishes": 2}
_SEED_OK = re.compile(r"^[가-힣A-Za-z0-9 ]{1,20}$")
_LOCK = threading.Lock()


def clean_seeds(raw) -> list[str]:
    """브라우저가 보낸 낱말 — 한글·영문·숫자·공백 20자 이하, 최대 5개, 중복 없음. 나머지는 버림."""
    out = []
    for s in (raw or [])[:MAX_SEEDS * 2]:
        s = " ".join(str(s or "").split())[:SEED_MAX_LEN]
        if s and _SEED_OK.match(s) and s not in out:
            out.append(s)
    return out[:MAX_SEEDS]


def _tokens(title: str) -> list[str]:
    return [w for w in re.split(r"[\s,()\[\]/·+]+", title or "") if w]


# 재료 이름 → 상품명에 흔히 쓰는 다른 이름 (2026-12-10: '계란'으로 특란·대란을, '돼지고기'로 앞다리살을)
ING_ALIASES = {"계란": ("달걀", "특란", "대란", "왕란", "구운란"), "돼지고기": ("앞다리살", "뒷다리살", "목살", "삼겹살"),
               "햇반": ("즉석밥",), "견과": ("견과류", "하루견과"), "요거트": ("요구르트",)}
_ING_TAIL = ("살", "채", "슬라이스")          # '새우살' ← 새우 · '당근채' ← 당근


def has_ingredient(title: str, ing: str) -> bool:
    """상품명 낱말이 재료와 같거나 재료로 끝남 ('국내산 무' ← 무, '무항생제' ✗) · 재료+살/채 · 다른 이름."""
    for name in (ing, *ING_ALIASES.get(ing, ())):
        for t in _tokens(title):
            if t == name or (len(name) >= 2 and (t.endswith(name) or t[len(name):] in _ING_TAIL and t.startswith(name))):
                return True
    return False


@lru_cache(maxsize=256)
def _recipe_ingredients(seed: str, day: str) -> tuple[str, tuple[str, ...]]:
    """출발점 → (요리 이름, 재료들). 레시피 서비스(get_recipe — food_get_recipe 와 같은 경로). 하루 단위 기억."""
    from app.domain.commerce.requests import RecipeRequest
    from app.services.commerce.recipes import get_recipe

    resolver = _resolver()
    res = get_recipe(RecipeRequest(dish_name=seed), resolver=resolver)
    ids = []
    if res.status == "ok" and res.items:
        it = res.items[0]
        return it.title, tuple(i.name for i in it.ingredients)
    if res.status == "needs_followup" and res.followup:
        ids = [(o["id"], o["label"]) for o in res.followup.options][:3]
    for rid, label in ids:
        r2 = get_recipe(RecipeRequest(recipe_id=rid), resolver=resolver)
        if r2.status == "ok" and r2.items and len(r2.items[0].ingredients) >= 2:
            return r2.items[0].title, tuple(i.name for i in r2.items[0].ingredients)
    return "", ()


_RESOLVER = None


def _resolver():
    global _RESOLVER
    with _LOCK:
        if _RESOLVER is None:
            from app.api.chat_routes import build_default_service

            _RESOLVER = build_default_service().recipe.resolver
    return _RESOLVER


def pool(today: dt.date, now: dt.datetime, posts=None, snap=None) -> list[dict]:
    """쿠팡 식품 랭킹(메모리 10분) + 승인된 트렌드 글 상품. 같은 상품번호는 한 번."""
    items = cb.ranked(today, now, 100, snap=snap)["items"]
    from app.services.commerce import recalls
    from app.services.cs import blocked as cs_blocked

    out = [{**it, "source": "coupang_best"} for it in items]       # cb.ranked 가 노출 중지 상품을 이미 뺌
    seen = {it["product_id"] for it in out} | set(cs_blocked.blocked_ids())
    try:
        from app.services.trend_posts import policy, render
        from app.services.trend_posts.service import TrendPosts
        from app.services.trends.home_rankings import _image, product_id

        for post in (posts or TrendPosts()).published():
            if post.conclusion == "hold":
                continue
            for n, p in enumerate(post.products, 1):
                pid = product_id(p.url)
                if pid in seen or recalls.find(p.title):
                    continue
                seen.add(pid)
                hidden = p.price_krw is None or policy.is_stale(p.price_checked_at, now)
                out.append({"rank": None, "product_id": pid, "title": p.title, "image": _image(p.image_url),
                            "price_krw": None if hidden else p.price_krw, "price_hidden": hidden,
                            "rocket": bool(p.rocket) and not hidden, "seed": cb.seed_of(p.title),
                            "go_url": f"{render.post_url(post)}/go/{n}", "source": "trend_post"})
    except Exception:  # noqa: BLE001 — 글이 없어도 쿠팡 랭킹만으로
        pass
    return out


def _tags(word: str) -> set[str]:
    return set(tagmod.tags_for(word, events=[])) - {"season"}


def _wa(word: str) -> str:
    """받침 있으면 '과', 없으면 '와' (굴과 · 귤과 · 바나나와)."""
    return "과" if _batchim(word) else "와"


def _eul(word: str) -> str:
    return "을" if _batchim(word) else "를"


def _batchim(word: str) -> bool:
    last = word[-1:] if word else ""
    return "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0


def _label(tag: str) -> str:
    return next((t.label for t in tagmod.load() if t.tag == tag), tag)


@lru_cache(maxsize=1)
def relations() -> dict:
    import yaml

    try:
        return yaml.safe_load(REL_PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


@lru_cache(maxsize=1)
def _group_res() -> tuple:
    return tuple((g["key"], g["label"], re.compile(g["re"])) for g in relations().get("groups") or [])


def group_of(word: str) -> tuple[str, str] | None:
    """'같은 종류' 묶음 (키, 이름). 넓은 '요리/식재료'는 나눈 묶음으로, 나머지는 태그(과일·수산 …). 모르면 None."""
    w = re.sub(r"\s+", "", word or "")
    if not w:
        return None
    for key, label, rx in _group_res():
        if rx.search(w):
            return key, label
    tags = sorted(_tags(word) - {"cook"})          # 'cook' 만 맞으면 너무 넓다 — 묶음 없음
    return (tags[0], _label(tags[0])) if tags else None


def dish_ingredients(dish: str) -> list[str]:
    """요리 → 함께 쓰는 재료. 관계 표 → 대화 준비 목록 표(dish_rules)."""
    rel = (relations().get("dishes") or {}).get(dish)
    if rel:
        return list(rel)
    try:
        from app.services.chat import prep_plan

        d = prep_plan.dishes().get(dish)
    except Exception:  # noqa: BLE001
        d = None
    return [it["ingredient"] for it in (d or {}).get("items") or []]


def is_dish(word: str) -> bool:
    return bool(dish_ingredients(word)) or word in (relations().get("alt_dishes") or {})


def inferred_dishes(word: str) -> list[str]:
    """재료 → '만든다면' 요리 (관계 표). '깐양파'도 양파로."""
    table = relations().get("ingredient_dishes") or {}
    for key in sorted(table, key=len, reverse=True):
        if word == key or word.endswith(key):
            return list(table[key])[:CAPS["maybe_dishes"]]
    return []


def _seed_or_title(it: dict) -> str:
    return it.get("seed") or it.get("title") or ""


def _alt_candidates(entry: dict, search) -> list[dict]:
    """이색 요리 대안 — 쿠팡 검색(메모리 10분)에서 그 요리 믹스로 보이는 식품만. 이동은 /home/hgo (메모리 10분)."""
    from app.services.commerce.nonfood import is_non_food_category, is_non_food_item
    from app.services.trends import highlight as hl

    match, mix = re.compile(entry["match"], re.I), re.compile(entry.get("mix") or ".")
    out = []
    for it in search(entry["query"], 10) or []:
        title = str(it.get("product_name") or it.get("name") or "")
        url = hl._https(it.get("product_url"), hl.LINK_HOSTS)
        if not title or not url or not match.search(title) or not mix.search(title) \
                or is_non_food_item(title, it.get("category_name")) or is_non_food_category(it.get("category_name")):
            continue
        pid, key = str(it.get("product_id") or ""), hl.register(url, entry["query"])
        price = it.get("price")
        out.append({"rank": None, "product_id": pid if pid.isdigit() else f"alt:{key}",
                    "title": title[:120], "image": hl._https(it.get("image_url"), hl.IMAGE_HOSTS),
                    "price_krw": int(price) if isinstance(price, (int, float)) and price > 0 else None,
                    "price_hidden": not (isinstance(price, (int, float)) and price > 0),
                    "rocket": bool(it.get("is_rocket")), "seed": entry["dish"],
                    "go_url": f"/home/hgo/{key}", "source": "coupang_search"})
    return out


def _blocked(title: str, words: set[str]) -> bool:
    return any(has_ingredient(title, w) or (len(w) >= 2 and w in re.sub(r"\s+", "", title)) for w in words)


def build(seeds: list[str], view: str = "home", *, plan: dict | None = None, today: dt.date | None = None,
          now: dt.datetime | None = None, posts=None, snap=None, recipe=None, search=None) -> dict:
    """seeds: 이 브라우저가 최근 누른 품목(맞춤 끄면 빈 목록). plan: 지금 대화 준비 목록 요약(plan_context) — 클릭보다 먼저.
    recipe: 시험용 (seed → (요리, 재료들)). search: 시험용 쿠팡 검색 (이색 요리 대안에만)."""
    now = now or dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    today = today or now.date()
    limit = LIMITS.get(view, LIMITS["home"])
    snap = snap if snap is not None else cb.current()      # 메모리 10분 랭킹 (없으면 1번 받음)
    plan = plan if plan and plan.get("dish") else None
    excludes = set((plan or {}).get("exclude") or [])
    items = [it for it in pool(today, now, posts, snap) if not _blocked(it["title"], excludes)]
    if not items:
        return {"status": "none", "personal": False, "items": [], "disclosure": DISCLOSURE, "note": ""}
    personal = bool(seeds)
    general_seed = None
    if not seeds and not plan:
        top = next((it for it in items if it["source"] == "coupang_best" and it["seed"]), None)
        general_seed = top["seed"] if top else None
    clicked = list(seeds) if personal else ([general_seed] if general_seed else [])
    recipe = recipe or (lambda s: _recipe_ingredients(s, today.isoformat()))
    seed_words = set(clicked)
    picked: list[dict] = []
    used: set[str] = set()
    used_seed: set[str] = set()          # 같은 품목(깐마늘·창녕 깐마늘)은 한 번
    skip = set((plan or {}).get("skip") or [])     # 준비 목록에서 있음·고름·건너뜀 → 이번엔 추가 추천 보류

    def take(it, kind, why, *, extra=None) -> bool:
        if it["product_id"] in used or len(picked) >= limit or _blocked(it["title"], skip):
            return False
        if kind != "compare" and (it["seed"] in seed_words or (it["seed"] and it["seed"] in used_seed)):
            return False
        used.add(it["product_id"])
        if it["seed"]:
            used_seed.add(it["seed"])
        picked.append({k: it[k] for k in ("product_id", "title", "image", "price_krw", "price_hidden", "rocket",
                                          "seed", "source")}
                      | {"kind": kind, "why": why,
                         "go_url": it["go_url"] + ("?from=together" if it["source"] == "coupang_best" else "")}
                      | (extra or {}))
        return True

    # ── 1. 함께 쓰는 재료 ─────────────────────────────────────────────────────────
    anchors: list[tuple[str, list[str], str, str]] = []     # (요리, 재료들, 방식 plan|dish|maybe, 출발 낱말)
    if plan:
        anchors.append((plan["dish"], list(plan.get("ingredients") or dish_ingredients(plan["dish"])), "plan", ""))
    for s in clicked:
        if is_dish(s):
            anchors.append((s, dish_ingredients(s), "dish", s))
        elif dishes := inferred_dishes(s):
            anchors += [(d, dish_ingredients(d), "maybe", s) for d in dishes]
        else:
            try:
                dish, ings = recipe(s)           # 관계 표에 없으면 레시피 서비스 (예전 방식)
            except Exception:  # noqa: BLE001 — 레시피를 못 찾아도 다음 방법으로
                dish, ings = "", ()
            if dish and ings:
                anchors.append((dish, list(ings), "dish", s))
    ing_done: set[str] = set()
    for dish, ings, mode, s in anchors:
        cap = CAPS[{"plan": "plan_ing", "dish": "dish_ing", "maybe": "maybe_ing"}[mode]]
        n = 0
        order = sorted([i for i in ings if i and i != s and i not in skip and i not in excludes],
                       key=lambda i: i in TRIVIAL)                    # 기본 재료는 뒤로 (빼지 않음)
        for ing in order:
            if n >= cap or ing in ing_done:
                continue
            it = next((x for x in items if has_ingredient(x["title"], ing) and x["product_id"] not in used
                       and x["seed"] not in seed_words and x["seed"] not in used_seed), None)
            if not it:
                continue
            why = {"plan": f"준비 중인 {dish}에 쓸 {ing}",
                   "dish": f"{dish}에 함께 쓰는 {ing}",
                   "maybe": f"{dish}{_eul(dish)} 만든다면 함께 볼 {ing}"}[mode]
            if take(it, "recipe", why, extra={"dish": dish, "ingredient": ing, "relation": mode}):
                n += 1
                ing_done.add(ing)

    # ── 2. 이색 요리 대안 (맞춤·준비 목록이 있을 때만) ──────────────────────────────
    if (personal or plan) and anchors:
        if search is None:
            from app.services.coupang_api import search_coupang_products as search
        alt_table = relations().get("alt_dishes") or {}
        seen_alt: set[str] = set()
        n = 0
        for dish, _ings, mode, _s in anchors:
            for entry in alt_table.get(dish) or []:
                if n >= CAPS["alt_dish"] or entry["dish"] in seen_alt or entry["dish"] == dish:
                    continue
                seen_alt.add(entry["dish"])
                try:
                    cands = _alt_candidates(entry, search)
                except Exception:  # noqa: BLE001 — 검색이 안 돼도 나머지 추천은 그대로
                    cands = []
                cands = [c for c in cands if not _blocked(c["title"], excludes)]
                if cands and take(cands[0], "alt_dish", f"{entry['why']} · {entry['dish']}",
                                  extra={"dish": entry["dish"], "from_dish": dish, "relation": "alternative_dish",
                                         "note": ALT_NOTE,
                                         "asks": [{"label": "만드는 법 보기",
                                                   "text": f"{entry['dish']} 만드는 법이랑 필요한 재료 알려줘"},
                                                  {"label": "이 요리로 준비하기",
                                                   "text": f"{entry['dish']} 만들고 싶어"}]}):
                    n += 1

    # ── 3. 비교해 볼 상품 (최근 본 품목과 같은 품목의 다른 상품) ──────────────────────
    if personal:
        n = 0
        for it in items:
            if n >= CAPS["compare"]:
                break
            if it["seed"] in seed_words and take(it, "compare", f"최근 본 {it['seed']}{_wa(it['seed'])} 비교해 볼 다른 상품"):
                n += 1

    # ── 4. 같은 종류 (나눈 묶음) ─────────────────────────────────────────────────────
    seed_groups = {g[0]: (s, g[1]) for s in clicked if (g := group_of(s))}
    tag_cap = CAPS["tag"] if personal else 2
    n = 0
    for it in items:
        if n >= tag_cap or not seed_groups:
            break
        g = group_of(_seed_or_title(it))
        if g and g[0] in seed_groups:
            s, label = seed_groups[g[0]]
            if take(it, "tag", f"{'최근 본' if personal else '랭킹 1위'} {s}{_wa(s)} 같은 {label}"):
                n += 1

    # ── 5. 새로 둘러보기 — 다른 묶음에서 하나씩 ──────────────────────────────────────
    explore_cap = CAPS["explore_personal"] if (personal or plan) else CAPS["explore_general"]
    shown_groups = set(seed_groups) | {g[0] for p in picked if (g := group_of(_seed_or_title(p)))}
    n = 0
    for it in items:
        if n >= explore_cap:
            break
        g = group_of(_seed_or_title(it))
        if g and g[0] not in shown_groups and take(it, "explore", f"새로 둘러보기 · {g[1]}"):
            shown_groups.add(g[0])
            n += 1

    if not picked:
        return {"status": "none", "personal": personal, "items": [], "disclosure": DISCLOSURE, "note": ""}
    note = NOTE_PERSONAL if personal else (NOTE_GENERAL.format(seed=general_seed) if general_seed else "")
    if plan:
        note = NOTE_PLAN.format(dish=plan["dish"]) + (f" · {note}" if note else "")
    return {"status": "ok", "personal": personal, "items": picked, "disclosure": DISCLOSURE, "note": note,
            "plan_dish": plan["dish"] if plan else None, "fetched_at": (snap or {}).get("fetched_at")}
