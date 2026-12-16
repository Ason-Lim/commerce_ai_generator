"""요리 준비 목록 1단계 (2026-12-09 설계 claude/prep_plan_design_2026-12-09.md · 사용자 결정 '작게 시작' · GPT 검토 반영).

대화 상태 `plan` 하나에 요리·기준량·재료별 조건·보여 준 목록을 둔다. 1단계는 알리오 올리오·올리브유만.
  - 요리 규칙(data/dish_rules.yaml)의 권장은 prefer(먼저 보여 주되 빼지 않음), 고객이 말한 제한만 must.
  - 재료 역할(main·optional)과 준비 상태(to_buy·have_unknown·enough·chosen·skipped)는 따로.
  - 보여 준 목록은 차례·목록 번호·당시 순서·상품 키·가격·확인 시각까지 남긴다 ('아까 두 번째' 복원용).
  - 인분은 레시피·구매량 계산에 필요할 때만 묻는다 (기준량은 인분 말고 개수·무게도 — basis).
기존 김장·떡 과일·용도 규칙(convo_ctx·purpose)은 그 요리를 옮길 때까지 그대로 — 같은 조건을 두 경로가 고치지 않게
이 모듈은 dish_rules 표에 있는 요리만 다룬다.
"""

from __future__ import annotations

import re
import time
from functools import lru_cache
from pathlib import Path

RULES_PATH = Path(__file__).resolve().parents[3] / "data" / "dish_rules.yaml"
MAX_SHOWN = 4            # 재료마다 기억하는 목록 수 (오래된 것부터 버림)

_MAKE = re.compile(r"만들(?:고|어|래|려|거|게|ㄹ)|만들어\s*(?:볼|먹)|해\s*먹|할\s*(?:거|래|게)|하려(?:고)?|요리할|준비할|준비하려")
_NOT_MAKE = re.compile(r"레시피|만드는\s*(?:법|방법)|어떻게|방법|뭐야|뭔가요|무엇|뜻|칼로리|열량")
_SERVINGS = re.compile(r"^\s*(?P<n>\d{1,2})\s*인분\s*(?:이에요|이요|요|이야|입니다|만들|할|으로|해)?\S*\s*[.!~]*$")
_USE_Q = re.compile(r"(?P<use>샐러드|드레싱|빵|볶음|구이|튀김|파스타)\S{0,3}?\s*(?:에도|에|으로도|로도|용으로도|용으로)?\s*"
                    r"(?:써도|쓸\s*수|사용해도|사용할\s*수|넣어도|넣을\s*수|괜찮|돼|되나|될까)")
_THIS = re.compile(r"^(?:이거|이건|이걸|그거|그건|그걸|이\s*상품|이\s*제품|이\s*올리브유|그\s*올리브유)")


@lru_cache(maxsize=1)
def rules() -> dict:
    import yaml

    try:
        return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def dishes() -> dict:
    return {k: v for k, v in rules().items() if not k.startswith("_")}


def find_dish(text: str) -> str | None:
    """문장에 표에 있는 요리 이름(또는 별칭)이 있으면 그 요리."""
    flat = re.sub(r"\s+", "", (text or "").lower())
    for name, d in dishes().items():
        for alias in [name] + list(d.get("aliases") or []):
            if re.sub(r"\s+", "", alias.lower()) in flat:
                return name
    return None


def groups_of(name: str) -> set[str]:
    """요리(또는 묶음 이름)가 속한 묶음 — '봉골레' → {오일_베이스_파스타}, '오일 파스타' → {오일_베이스_파스타}."""
    d = dishes().get(name)
    if d:
        return set(d.get("purpose_groups") or [])
    flat = re.sub(r"\s+", "", name or "")
    return {g for g, v in (rules().get("_groups") or {}).items()
            if any(re.sub(r"\s+", "", a) == flat for a in [v.get("label", "")] + list(v.get("aliases") or []))}


def same_group(name: str, others: list[str]) -> bool:
    """준비 중인 요리와 새로 말한 요리들이 모두 같은 묶음인지 (봉골레·알리오 올리오 → 오일 베이스 파스타)."""
    mine = set().union(*(groups_of(n) for n in name.split("·")))
    return bool(others) and all(mine & groups_of(o) for o in others)


def switch_dish(plan: dict, names: list[str]) -> dict:
    """같은 묶음 요리로 바꿀 때 — 요리 이름만 바꾸고, 기존 재료 상태(must·보여 준 목록)는 그대로,
    새 요리에만 있는 재료(봉골레의 바지락 등)를 덧붙인다."""
    have = {i["ingredient"] for i in plan["items"]}
    extra = []
    for n in names:
        for it in (dishes().get(n) or {}).get("items") or []:
            if it["ingredient"] not in have:
                have.add(it["ingredient"])
                extra.append({"ingredient": it["ingredient"], "role": it.get("role", "main"), "must": [],
                              "prefer": [dict(p, source="dish_rule") for p in it.get("prefer") or []],
                              "status": "to_buy" if it.get("role", "main") == "main" else "optional",
                              "shown": [], "chosen": None})
    return {**plan, "dish": dict(plan["dish"], name="·".join(names)), "items": plan["items"] + extra}


def wants_to_make(text: str) -> str | None:
    """'알리오 올리오 만들고 싶어' — 만들 생각을 말한 요리 (레시피·설명 질문은 아님)."""
    dish = find_dish(text)
    if dish and dishes()[dish].get("mirror_only"):
        return None                     # 3단계 이전 중 — 옛 경로가 처리
    if dish and _MAKE.search(text or "") and not _NOT_MAKE.search(text or ""):
        return dish
    return None


def new_plan(dish: str, turn: int) -> dict:
    d = dishes()[dish]
    items = []
    for it in d.get("items") or []:
        items.append({"ingredient": it["ingredient"], "role": it.get("role", "main"), "per": it.get("per"),
                      "must": [], "prefer": [dict(p, source="dish_rule") for p in it.get("prefer") or []],
                      "status": "to_buy" if it.get("role", "main") == "main" else "optional",
                      "shown": [], "chosen": None})
    return {"dish": {"name": dish, "source": "user"}, "basis": {"kind": d.get("basis", "servings"), "value": None,
                                                                  "source": None},
            "items": items, "scope_turn": turn}


def item(plan: dict | None, name: str | None) -> dict | None:
    """준비 목록에서 이 재료 (검색어·상품 이름에 재료 이름이 들어 있으면)."""
    if not plan or not name:
        return None
    flat = re.sub(r"\s+", "", name)
    for it in plan.get("items") or []:
        if re.sub(r"\s+", "", it["ingredient"]) in flat:
            return it
    return None


def start_md(plan: dict) -> tuple[str, list[str]]:
    """준비 시작 답 — 재료(필수·선택), 요리 권장(일반 정보), 필요할 때만 인분 질문."""
    dish = plan["dish"]["name"]
    main = [i["ingredient"] for i in plan["items"] if i["role"] == "main"]
    opt = [i["ingredient"] for i in plan["items"] if i["role"] == "optional"]
    bullets = [f"- {it['ingredient']}: {p['why']} (일반 정보 — 다른 종류도 빼지 않고 함께 보여 드려요)"
               for it in plan["items"] for p in it.get("prefer") or []]
    md = (f"**{dish} 준비**를 시작할게요.\n\n**재료** " + " · ".join(main) + (f" (선택: {' · '.join(opt)})" if opt else "")
          + ("\n" + "\n".join(bullets) if bullets else "")
          + "\n\n몇 인분 만드시나요? 재료 양을 계산할 때 써요 — 바로 재료 상품을 보셔도 돼요.")
    first_buy = next((i["ingredient"] for i in plan["items"] if i.get("prefer")), main[0] if main else dish)
    return md, ["2인분", f"{first_buy} 추천해 줘", f"{dish} 레시피"]


def servings(text: str) -> int | None:
    m = _SERVINGS.match(text or "")
    return int(m.group("n")) if m and 0 < int(m.group("n")) <= 20 else None


def prefer_lead(plan: dict, it: dict, asked_must: bool) -> str | None:
    """재료 검색 답 맨 앞 — 요리 목적은 유지하고, 요리 권장(prefer)인지 고객 제한(must)인지 밝힌다."""
    dish = plan["dish"]["name"]
    pref = (it.get("prefer") or [None])[0]
    if asked_must:
        return f"**{dish}용 {it['ingredient']}** — 말씀하신 조건으로 제한하고, {dish}용이라는 목적은 그대로 둘게요."
    if pref:
        tips = "".join(f"\n- {t}" for t in pref.get("tips") or [])
        return (f"**{dish}용 {it['ingredient']}**로 찾아볼게요. {pref['why']} — 권장일 뿐이라 다른 종류도 빼지 않고 "
                f"등급별 칸으로 보여 드려요(권하는 칸이 먼저).{tips}")
    return f"**{dish}용 {it['ingredient']}**로 찾아볼게요."


def record_shown(plan: dict, it: dict, turn: int, items: list[dict], cards_by_key: dict) -> None:
    """보여 준 목록을 차례·목록 번호·당시 순서·상품·가격·확인 시각과 함께 남긴다."""
    from app.services.chat import must_check

    rows = []
    musts = it.get("must") or []
    for order, x in enumerate(items, 1):
        c = cards_by_key.get(x.get("key")) or {}
        row = {"no": order, "key": x.get("key"), "title": x.get("title"), "price": c.get("price"),
               "option": c.get("option"), "seen_at": c.get("seen_at") or c.get("price_checked_at"),
               # 4단계: 포장 용량(상품명 표기) — 인분이 바뀌면 다시 찾지 않고 이 값으로 다시 계산
               "size": ({"value": c["volume_ml"], "unit": "mL"} if c.get("volume_ml") else
                        {"value": c["weight_g"], "unit": "g"} if c.get("weight_g") else None),
               # 2026-12-09 [선택한 상품 담기]: 바구니 카드에 쓸 사진·판매처
               "image": c.get("image") or c.get("image_url"), "mall": c.get("source") or c.get("mall")}
        if musts:       # 2026-12-09 2단계: 필수 조건 판정 3상태 + 근거·시각
            row["check"] = must_check.check({"key": x.get("key"), "title": x.get("title")}, musts)
        rows.append(row)
    it["shown"] = (it.get("shown") or [])[-(MAX_SHOWN - 1):] + [
        {"turn": turn, "list_id": f"t{turn}", "at": int(time.time()), "rows": rows}]


_RELAX = re.compile(r"아무거나|상관\s*없|무관|괜찮아(?:요)?$|다른\s*(?:등급|것|거)도|조건\s*(?:풀|빼)|등급\s*안\s*따")
_NO_PREFER = re.compile(r"권장\s*(?:없이|빼|말고)|추천\s*기준\s*없이")


def relax_kind(text: str) -> str | None:
    """2단계 '아무 올리브유나 괜찮아' — 'must'(고객 제한만 풀기) · 'all'(요리 권장도 끄기) · None."""
    t = (text or "").strip()
    if len(t) > 30:
        return None
    if _NO_PREFER.search(t):
        return "all"
    return "must" if _RELAX.search(t) else None


def relax(plan: dict, ingredient: str, kind: str) -> dict:
    """고객 must 를 지우고(요리 권장 prefer 는 남김) · 'all' 이면 prefer 도 끔. 새 plan 을 돌려준다."""
    items = []
    for x in plan["items"]:
        if x["ingredient"] == ingredient:
            x = dict(x, must=[], relaxed=True)
            if kind == "all":
                x["prefer"] = []
        items.append(x)
    return {**plan, "items": items}


def from_wrap(state: dict) -> dict:
    """3단계: 떡에 감싸는 과일 대화(wrap_dish)를 준비 목록에 비춘다 — 표에 있는 요리일 때만, 옛 경로는 그대로.
    wrap['no'] → 과일 재료 must exclude, wrap['taste'] → 고객 선호(prefer, source user)."""
    wrap = state.get("wrap_dish") or {}
    food, use = wrap.get("food"), wrap.get("use")
    if not (food and use):
        return state
    dish = find_dish(f"{food} {use}")
    if not dish:
        return state
    plan = state.get("plan")
    if plan and not plan.get("mirror") and plan["dish"]["name"] != dish:
        return state                    # 손님이 시작한 다른 준비 목록이 있으면 덮어쓰지 않는다
    if not plan or plan["dish"]["name"] != dish:
        plan = dict(new_plan(dish, len(state.get("turns") or []) + 1), mirror=True)
    items = []
    for x in plan["items"]:
        if x["ingredient"] == food:
            must = [m for m in x.get("must") or [] if m.get("kind") != "exclude"] + [
                {"kind": "exclude", "value": w, "source": "user"} for w in wrap.get("no") or []]
            prefer = [p for p in x.get("prefer") or [] if p.get("source") != "user"] + (
                [{"kind": "taste", "value": wrap["taste"], "source": "user"}] if wrap.get("taste") else [])
            x = dict(x, must=must, prefer=prefer)
        items.append(x)
    return dict(state, plan={**plan, "items": items})


def from_kimchi(state: dict) -> dict:
    """3단계: 김장 대화(kimchi_ctx)를 준비 목록에 비춘다 — 기준량(절임배추 kg)·방식(지역·완성 양념)·있음/빼기/산 것.
    옛 경로가 답을 만들고, 준비 목록은 기록만 (plan.mirror)."""
    ctx = state.get("kimchi_ctx") or {}
    if not ctx or ctx.get("derived") and not ctx.get("main_kg"):
        return state
    if "김장" not in dishes():
        return state
    plan = state.get("plan")
    if not plan or plan["dish"]["name"] != "김장":
        plan = dict(new_plan("김장", len(state.get("turns") or []) + 1), mirror=True)
    plan = {**plan, "basis": {"kind": "weight", "value": ctx.get("main_kg"), "unit": "kg",
                              "source": "user" if ctx.get("main_kg") else None},
            "style": {"region": ctx.get("region"), "ready_made": bool(ctx.get("ready_made"))}}
    have = set(ctx.get("have") or []) | set(ctx.get("have_said") or [])
    skip = set(ctx.get("skip") or []) | set(ctx.get("skip_said") or [])
    main = ctx.get("main") or "절임배추"
    items = []
    for x in plan["items"]:
        name = x["ingredient"]
        status = ("chosen" if name == main and ctx.get("main_bought") else
                  "skipped" if any(w in name or name in w for w in skip) else
                  "have_unknown" if any(w in name or name in w for w in have) else
                  "to_buy" if x["role"] == "main" else "optional")
        items.append(dict(x, status=status))
    return dict(state, plan={**plan, "items": items})


def mirror(state: dict) -> dict:
    """저장 직전 — 이전 중인 요리(옛 경로)의 조건을 준비 목록에 맞춘다. 사용자가 시작한 준비 목록(mirror 아님)은 건드리지 않는다."""
    plan = state.get("plan")
    if plan and not plan.get("mirror"):
        return state
    if state.get("kimchi_ctx"):
        return from_kimchi(state)
    if (state.get("wrap_dish") or {}).get("use"):
        return from_wrap(state)
    return state


# ── 4단계: 구매량 — 포장 단위까지 (설계 6절) ─────────────────────────────────────────
def per_of(plan: dict, it: dict) -> dict | None:
    """1인분 기준 일반 분량 — 상태에 없으면(1단계에 만든 준비 목록) 표에서 찾는다."""
    if it.get("per"):
        return it["per"]
    for x in (dishes().get(plan["dish"]["name"].split("·")[0]) or {}).get("items") or []:
        if x["ingredient"] == it["ingredient"]:
            return x.get("per")
    return None


def need(plan: dict, it: dict) -> dict | None:
    """{'amount','unit','note','servings'} — 인분(기준량)과 1인분 분량을 알 때만."""
    n = (plan.get("basis") or {}).get("value")
    per = per_of(plan, it)
    if not (n and per and (plan.get("basis") or {}).get("kind", "servings") == "servings"):
        return None
    note = (f"약 {per['count'] * n:g}{per.get('count_unit') or ''}" if per.get("count") else per.get("note"))
    return {"amount": per["amount"] * n, "unit": per["unit"], "note": note, "servings": n}


def packs(need_: dict, size: dict | None) -> dict | None:
    """포장 수 = 올림(필요량 ÷ 포장 용량) · 남는 양. 단위가 다르면(g ↔ mL) 계산하지 않는다(임의 환산 금지)."""
    if not (need_ and size and size.get("value") and size.get("unit") == need_["unit"]):
        return None
    import math

    k = max(1, math.ceil(need_["amount"] / size["value"]))
    return {"packs": k, "left": round(k * size["value"] - need_["amount"]), "unit": need_["unit"]}


def need_md(plan: dict, it: dict, rows: list[dict], limit: int = 3) -> str | None:
    """'알리오 올리오 2인분 기준 올리브유 약 90mL (일반 분량)' + 보여 준 상품별 포장 수·남는 양."""
    nd = need(plan, it)
    if not nd:
        return None
    unit = nd["unit"]
    lines = [f"**{plan['dish']['name']} {nd['servings']}인분 기준 {it['ingredient']} 약 {nd['amount']:g}{unit}**"
             + (f" ({nd['note']})" if nd.get("note") else "")
             + " — 일반 분량(예시)이라 레시피·입맛에 따라 달라요."]
    for r in rows[:limit]:
        pk = packs(nd, r.get("size"))
        name = (r.get("title") or "")[:28]
        if pk:
            lines.append(f"- {r['no']}번 {name}: {pk['packs']}개면 돼요"
                         + (f" (약 {pk['left']:g}{unit} 남아요)" if pk["left"] else ""))
        elif r.get("size"):
            lines.append(f"- {r['no']}번 {name}: 용량 단위({r['size']['unit']})가 달라 계산하지 않았어요")
        else:
            lines.append(f"- {r['no']}번 {name}: 상품명에 용량이 없어 몇 개가 필요한지 판매처에서 확인해 주세요")
    return "\n".join(lines)


# ── 5단계: 화면 — 준비 카드 · 상품 고르기 (설계 7절) ─────────────────────────────────
STATUS_LABEL = {"to_buy": "살 것", "have_unknown": "있음(양 미확인)", "enough": "충분", "chosen": "고름",
                "skipped": "빼기", "optional": "선택 재료"}
CHECK_LABEL = {"충족": "조건 충족", "미확인": "확인 필요", "불일치": "조건과 다름"}
_ORD = {"첫": 1, "한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8}
# 2026-12-09 '2번으로 할게' · '두 번째 상품으로 바꿔줘' · '3번 걸로 바꿀게' — 카드 [이 상품으로]도 같은 말을 보낸다
_PICK = re.compile(r"^\s*(?:(?P<n>\d{1,2})\s*번(?!\s*째)|(?P<ord>첫|한|두|세|네|다섯|여섯|일곱|여덟)\s*번\s*째)\s*"
                   r"(?:상품|거|걸|것)?\s*(?:으로|로)?\s*"
                   r"(?:할게요?|정할게요?|고를게요?|선택(?:할게요?)?|살게요?|바꿔\s*(?:줘|주세요|줄래)?|바꿀게요?|변경(?:해\s*줘|할게요?)?)"
                   r"(?:\s*\((?P<ing>[^)]{1,12})\))?\s*[.!~]*\s*$")
# '올리브유 선택 취소' · '선택 취소' · '올리브유는 고른 거 취소해줘'
_CANCEL = re.compile(r"^\s*(?:(?P<ing>[가-힣A-Za-z]{1,10}(?:\s[가-힣A-Za-z]{1,8})?)\s*(?:은|는|의)?\s+)?"
                     r"(?:선택|고른\s*(?:거|것|상품))\s*(?:을|를)?\s*(?:취소|해제|안\s*할래|빼)"
                     r"(?:\s*(?:해\s*줘|해\s*주세요|할게요?|줘))?\s*[.!~]*\s*$")


def _cond_label(c: dict) -> str:
    v = str(c.get("value") or "")
    return {"grade": v, "exclude": f"{v} 빼기", "include": f"{v} 포함", "size": v, "state": v,
            "taste": "맛 선호"}.get(c.get("kind"), v)


def card_data(plan: dict, sid: str | None = None) -> dict:
    """준비 카드 데이터 — 화면은 읽기만 (바꾸려면 말로)."""
    basis = plan.get("basis") or {}
    if basis.get("value"):
        b = (f"{basis['value']:g}{basis.get('unit') or 'kg'}" if basis.get("kind") == "weight" else
             f"{basis['value']}인분" if basis.get("kind", "servings") == "servings" else f"{basis['value']}개")
    else:
        b = None
    rows = []
    for it in plan.get("items") or []:
        nd = need(plan, it)
        ch = it.get("chosen") or {}
        rows.append({"name": it["ingredient"], "role": it.get("role"), "status": STATUS_LABEL.get(it.get("status"), ""),
                     "must": [_cond_label(m) for m in it.get("must") or []],
                     "prefer": [_cond_label(p) for p in it.get("prefer") or [] if p.get("source") == "dish_rule"],
                     "need": (f"약 {nd['amount']:g}{nd['unit']}" + (f" ({nd['note']})" if nd.get("note") else "")) if nd else None,
                     "chosen": (f"{ch.get('no')}번 {ch.get('title')}"[:40] if ch else None),
                     # 2026-12-09 [선택한 상품 담기]: 고른 상품을 바구니 카드로 (화면이 기존 바구니에 덧붙임, 덮어쓰지 않음)
                     "chosen_key": ch.get("key") if ch else None,
                     "chosen_card": _chosen_card(ch, sid) if ch and ch.get("key") else None})
    return {"dish": plan["dish"]["name"], "basis": b, "items": rows,
            "hint": "바꾸려면 말씀해 주세요 — 예: '4인분으로'·'마늘은 집에 있어'·'엑스트라 버진으로'"}


def _chosen_card(ch: dict, sid: str | None) -> dict:
    """바구니 카드 — 판매처 이동은 /go 로만 (sid 가 없으면 링크 없이)."""
    out = {"rank": ch.get("no") or 1, "key": ch["key"], "title": ch.get("title") or "", "price": ch.get("price") or 0,
           "image": ch.get("image"), "mall": ch.get("mall"), "source": ch.get("mall")}
    if sid:
        out["go"] = f"/go/{sid}/k/{ch['key']}"
    return out


def plan_pick_marks(it: dict) -> dict:
    """상품 카드 안 [이 상품으로] — key → {ingredient, no, send, cancel, check, reason, selected} (마지막 보여 준 목록)."""
    last = (it.get("shown") or [{}])[-1]
    chosen_key = (it.get("chosen") or {}).get("key")
    out = {}
    for r in last.get("rows") or []:
        if not r.get("key"):
            continue
        chk = r.get("check") or {}
        out[r["key"]] = {"ingredient": it["ingredient"], "no": r["no"],
                         "send": f"{r['no']}번으로 할게 ({it['ingredient']})",
                         "cancel": f"{it['ingredient']} 선택 취소",
                         "check": CHECK_LABEL.get(chk.get("result")) if chk else None,
                         "reason": "; ".join(c.get("reason", "") for c in chk.get("conds") or []) or None,
                         "selected": bool(chosen_key) and r["key"] == chosen_key}
    return out


def lead_key(it: dict) -> str | None:
    """재료당 기본 노출 1개 — 조건과 다르지 않은 첫 상품 (없으면 첫 상품)."""
    rows = [r for r in ((it.get("shown") or [{}])[-1].get("rows") or []) if r.get("key")]
    ok = next((r for r in rows if (r.get("check") or {}).get("result") != "불일치"), None)
    return (ok or (rows[0] if rows else {})).get("key")


def pick_rows(it: dict, limit: int = 4) -> list[dict]:
    last = (it.get("shown") or [{}])[-1]
    out = []
    for r in (last.get("rows") or [])[:limit]:
        chk = r.get("check") or {}
        out.append({"no": r["no"], "title": (r.get("title") or "")[:40],
                    "check": CHECK_LABEL.get(chk.get("result")) if chk else None,
                    "reason": "; ".join(c.get("reason", "") for c in chk.get("conds") or []) or None,
                    "send": f"{r['no']}번으로 할게 ({it['ingredient']})"})
    return out


def pick_intent(text: str) -> tuple[int, str | None] | None:
    m = _PICK.match(text or "")
    if not m:
        return None
    n = int(m.group("n")) if m.group("n") else _ORD[m.group("ord")]
    return n, m.group("ing")


def cancel_intent(text: str) -> tuple[str | None] | None:
    """('올리브유',) · (None,) — 선택 취소 말. 아니면 None."""
    m = _CANCEL.match(text or "")
    if not m:
        return None
    ing = re.sub(r"(?:은|는|의)$", "", m.group("ing") or "") or None
    return (ing,)


def unchoose(plan: dict, ingredient: str) -> tuple[dict, dict] | None:
    """고른 상품 표시를 지운다 (status → to_buy). (새 plan, 지운 줄) 또는 None(고른 게 없음)."""
    items, was = [], None
    for x in plan["items"]:
        if x["ingredient"] == ingredient and x.get("chosen"):
            was = x["chosen"]
            x = dict(x, chosen=None, status="to_buy")
        items.append(x)
    return ({**plan, "items": items}, was) if was else None


def choose(plan: dict, ingredient: str, no: int, turn: int) -> tuple[dict, dict] | None:
    """보여 준 마지막 목록의 no 번을 그 재료의 '고른 상품'으로 (주문 아님). (새 plan, 고른 줄) 또는 None."""
    items, picked = [], None
    for x in plan["items"]:
        if x["ingredient"] == ingredient:
            row = next((r for r in ((x.get("shown") or [{}])[-1].get("rows") or []) if r.get("no") == no), None)
            if row is None:
                return None
            picked = {"no": no, "key": row.get("key"), "title": row.get("title"), "price": row.get("price"),
                      "option": row.get("option"), "seen_at": row.get("seen_at"), "turn": turn,
                      "check": (row.get("check") or {}).get("result"), "image": row.get("image"),
                      "mall": row.get("mall")}
            x = dict(x, chosen=picked, status="chosen")
        items.append(x)
    return ({**plan, "items": items}, picked) if picked else None


def use_question(text: str) -> str | None:
    """'이건 샐러드에도 쓸 수 있어?' — 앞 상품의 다른 쓰임 (쓰임 말)."""
    t = (text or "").strip()
    m = _USE_Q.search(t)
    if not m or not (_THIS.search(t) or len(t) <= 22):
        return None
    return m.group("use")


def use_answer(ingredient: str, use: str) -> str | None:
    return ((rules().get("_uses") or {}).get(ingredient) or {}).get(use)
