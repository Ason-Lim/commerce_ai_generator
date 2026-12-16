"""요리 준비 목록 보관·복원 (2026-12-10 사용자 결정 · GPT 검토 'dialog_review_and_algorithm' 11절).

- 요리를 바꾸면 앞 준비 목록(조건·보유·선택)과 옛 경로 기억(김장 kimchi_ctx · 떡 과일 wrap_dish)을 보관한다.
- 보관 중인 조건은 새 요리에 쓰지 않는다 — 보관하면서 활성 기억(kimchi_ctx·wrap_dish)을 비운다.
- '김장 이어서'·'아까 김장으로 돌아가' → 보관본을 그대로 되돌린다 (다시 찾지 않음). 지금 목록은 다시 보관.
- 보관은 같은 요리당 하나(최신)로 덮고, 개수로 지우지 않는다 — 빠른 접근(칩)만 최근 3개 (GPT 11절: 4번째에 영구 삭제 금지).
- 되돌린 목록의 고른 상품은 '고른 뜻'만 되살린다 — 가격·재고는 담기 전에 다시 확인 (GPT 2절 '복원·번복').
"""

from __future__ import annotations

import re
import time

QUICK = 3                       # 칩으로 보여 주는 최근 보관 수 (보관 자체는 줄이지 않음)
_CTX_KEYS = ("kimchi_ctx", "wrap_dish")
_RESUME = re.compile(r"(?:이어서|이어\s*가|계속|돌아가|돌아갈|되돌려|다시\s*(?:하|보|할|갈|해))")
_LIST_Q = re.compile(r"(?:보관|저장)\S*\s*(?:한|된|해\s*둔|해둔)?\s*(?:준비\s*)?목록|아까\s*(?:준비\s*)?목록\s*(?:뭐|보여)")


def active_dish(state: dict) -> str | None:
    """지금 하고 있는 요리 — 준비 목록 이름, 없으면 옛 경로 기억(김장·떡 과일)."""
    plan = state.get("plan")
    if plan:
        return plan["dish"]["name"]
    if state.get("kimchi_ctx"):
        return "김장"
    wrap = state.get("wrap_dish") or {}
    if wrap.get("food") and wrap.get("use"):
        return f"{wrap['food']} {wrap['use']}"
    return None


def stash(state: dict, turn: int, now: int | None = None) -> dict:
    """지금 요리를 보관함에 넣고 활성 기억을 비운다. 보관할 것이 없으면 그대로."""
    dish = active_dish(state)
    if not dish:
        return state
    entry = {"dish": dish, "saved_turn": turn, "saved_at": now or int(time.time()),
             "plan": state.get("plan"), **{k: state.get(k) for k in _CTX_KEYS}}
    archive = [e for e in state.get("plan_archive") or [] if e.get("dish") != dish] + [entry]
    out = dict(state, plan_archive=archive, plan=None, kimchi_parked=bool(state.get("kimchi_ctx")) or state.get("kimchi_parked"))
    for k in _CTX_KEYS:
        out[k] = None
    return out


def resume_target(text: str, state: dict) -> str | None:
    """'김장 이어서 하자' · '아까 김장으로 돌아가' · '다시 김장' — 보관함에 있는 요리 이름. 없으면 None."""
    if not text or not _RESUME.search(text):
        return None
    flat = re.sub(r"\s+", "", text)
    hits = [e["dish"] for e in state.get("plan_archive") or []
            if re.sub(r"\s+", "", e["dish"]) in flat or (e["dish"] == "김장" and "김장" in flat)]
    return hits[-1] if hits else None


def resume(state: dict, dish: str, turn: int, now: int | None = None) -> tuple[dict, dict]:
    """보관본을 되돌린다 — 지금 요리는 보관. (새 state, 되돌린 보관본)."""
    archive = state.get("plan_archive") or []
    entry = next(e for e in reversed(archive) if e["dish"] == dish)
    cur = stash(state, turn, now) if active_dish(state) and active_dish(state) != dish else state
    rest = [e for e in cur.get("plan_archive") or [] if e is not entry and e.get("dish") != dish]
    out = dict(cur, plan_archive=rest, plan=entry.get("plan"))
    for k in _CTX_KEYS:
        out[k] = entry.get(k)
    if entry.get("kimchi_ctx"):
        out["kimchi_parked"] = False
    return out, entry


def quick(state: dict) -> list[str]:
    """빠른 접근 칩 — 최근 보관 3개 (보관함 자체는 줄이지 않는다)."""
    return [e["dish"] for e in reversed(state.get("plan_archive") or [])][:QUICK]


def list_question(text: str) -> bool:
    return bool(text and _LIST_Q.search(text))


def chosen_items(plan: dict | None) -> list[str]:
    return [it["ingredient"] for it in (plan or {}).get("items") or [] if it.get("chosen")]


def resume_md(entry: dict, others: list[str]) -> str:
    plan = entry.get("plan") or {}
    lines = [f"**{entry['dish']} 준비 목록**으로 돌아왔어요. 보관해 둔 조건·보유·고른 상품을 그대로 되살렸고, 다시 찾지 않았어요."]
    ctx = entry.get("kimchi_ctx") or {}
    if ctx:
        bits = [f"절임배추 {ctx['main_kg']:g}kg" if ctx.get("main_kg") else None,
                f"{ctx['region']}식" if ctx.get("region") else None,
                ("있음: " + "·".join(dict.fromkeys((ctx.get("have") or []) + (ctx.get("have_said") or []))))
                if (ctx.get("have") or ctx.get("have_said")) else None,
                ("빼기: " + "·".join(dict.fromkeys((ctx.get("skip") or []) + (ctx.get("skip_said") or []))))
                if (ctx.get("skip") or ctx.get("skip_said")) else None]
        if any(bits):
            lines.append("지금 조건: " + " · ".join(b for b in bits if b))
    if picked := chosen_items(plan):
        lines.append(f"고른 상품({'·'.join(picked)})은 담기 전에 가격·재고를 다시 확인해 주세요 — 보관하는 사이 바뀌었을 수 있어요.")
    if others:
        lines.append("보관 중: " + " · ".join(others) + " — '○○ 이어서'라고 하시면 돌아가요.")
    return "\n\n".join(lines)


def parked_md(dish_old: str) -> str:
    return f"{dish_old} 준비 목록은 그대로 보관해 뒀어요 — '{dish_old} 이어서'라고 하시면 돌아가요. {dish_old} 조건은 새 요리에 쓰지 않아요."
