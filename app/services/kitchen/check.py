"""⑦ 최종 검사 — 답이 계획의 금지(부탁 없는 검색·조건 위반·실패한 조치 되풀이·이미 아는 것 묻기)를 어기지 않았는지.

2026-12-14 3단계 시작: 지금은 시험 표와 기록(turn_metrics)에서만 쓴다 — 어긋남을 찾는 도구. 다음에 답을 내보내기 전
걸러 내는 자리로 옮긴다.
"""

from __future__ import annotations

import json
import re

from app.services.kitchen import advice

_ASK_SLOT = {
    "sizzle": "answer:sizzle",
    "center_cause": "answer:center_cause",
    "cook_when": "stage",
    "sogginess_stage": "stage",
}
_ADVICE_RX = {
    "recook": re.compile(r"다시\s*(?:달궈|구워|부쳐)|앞뒤로\s*다시"),
    "dilute": re.compile(r"물이나\s*간하지\s*않은\s*육수"),
    "season": re.compile(r"간을\s*아주\s*조금|국간장\(또는\s*소금\)"),
    "heat_up": re.compile(r"센\s*불(?:로|에서)\s*(?:볶|구워|날려)"),
}


def violations(blocks: list[dict], plan: dict, memory: dict | None = None) -> list[str]:
    """[어긴 것 설명] — 빈 목록이면 통과."""
    out: list[str] = []
    forbid = set(plan.get("forbid") or [])
    if "product_search" in forbid and any(b.get("type") == "product_list" for b in blocks):
        out.append("부탁 없는 상품 검색")
    if "recipe_generate" in forbid and any(b.get("type") == "recipe_card" for b in blocks):
        out.append("부탁 없는 레시피 생성")
    text = " ".join(json.dumps(b.get("data") or {}, ensure_ascii=False) for b in blocks if b.get("type") == "text")
    avoid = advice.avoid_set(list(plan.get("avoid_tries") or []))
    for act, rx in _ADVICE_RX.items():
        if act in avoid and rx.search(text) and "또 권하지는 않을게요" not in text:
            out.append(f"실패한 조치 되풀이: {advice.ACTION.get(act, act)}")
    if "add_ingredient" in forbid and re.search(r"양념장을\s*곁들|재료를\s*더해", text):
        out.append("재료 추가 없음 조건 위반")
    for b in blocks:
        ask = ((b.get("data") or {}).get("ask") or {}) if b.get("type") == "chips" else {}
        if ask.get("qid") and memory is not None:
            from app.services.kitchen import memory as M

            slot = _ASK_SLOT.get(ask["qid"], f"answer:{ask['qid']}")
            if not M.may_ask(memory, slot, ask.get("dish")):
                out.append(f"이미 알거나 모른다고 한 것을 다시 물음: {ask['qid']}")
    return out


_FALLBACK = "말씀하신 조건 안에서 더 권할 만한 방법은 마땅치 않아요."


def _para_bad(para: str, plan: dict) -> list[str]:
    avoid = advice.avoid_set(list(plan.get("avoid_tries") or []))
    out = []
    if "또 권하지는 않을게요" in para or "권하지 않아요" in para:
        return out  # 되풀이하지 않겠다고 밝히는 문장 자체는 통과
    for act, rx in _ADVICE_RX.items():
        if act in avoid and rx.search(para):
            out.append(f"실패한 조치 되풀이: {advice.ACTION.get(act, act)}")
    if "add_ingredient" in set(plan.get("forbid") or []) and re.search(r"양념장을\s*곁들|재료를\s*더해", para):
        out.append("재료 추가 없음 조건 위반")
    return out


_RECOVER = ("앞서 알려 주신 내용은 다시 묻지 않을게요. 지금 상태(어느 단계인지, 어떤 점이 아쉬운지)를 "
            "조금 더 말씀해 주시면 그 조건으로 이어서 안내할게요.")


def _only_questions(blocks: list[dict]) -> bool:
    """남은 글이 묻는 문장뿐인가 (빼고 나니 설명 없이 질문만 남은 경우)."""
    paras = [p.strip() for b in blocks if b.get("type") == "text"
             for p in str((b.get("data") or {}).get("md") or "").split("\n\n") if p.strip()]
    return bool(paras) and all(re.search(r"[?？]\s*\**\s*$", p) for p in paras)


def filter_blocks(blocks: list[dict], plan: dict, memory: dict | None = None) -> tuple[list[dict], list[str]]:
    """⑦ 답을 내보내기 직전 — 계획의 금지를 어긴 **문단**만 뺀다 (상품·버튼·카드는 그대로). (새 블록, 뺀 이유).
    2026-12-15 GPT 검토: 이미 알거나 모른다고 한 것을 다시 묻는 질문 버튼도 빼고, 빼고 나서 답이 비거나 질문만 남으면
    지어내지 않는 대체 문장으로 이어 준다."""
    removed: list[str] = []
    out: list[dict] = []
    had_text = False
    for b in blocks:
        ask = ((b.get("data") or {}).get("ask") or {}) if b.get("type") == "chips" else {}
        if ask.get("qid") and memory is not None:
            from app.services.kitchen import memory as M

            if not M.may_ask(memory, _ASK_SLOT.get(ask["qid"], f"answer:{ask['qid']}"), ask.get("dish")):
                removed.append(f"이미 알거나 모른다고 한 것을 다시 물음: {ask['qid']}")
                continue
        if b.get("type") != "text" or not isinstance((b.get("data") or {}).get("md"), str):
            out.append(b)
            continue
        had_text = True
        keep = []
        for para in b["data"]["md"].split("\n\n"):
            bad = _para_bad(para, plan)
            if bad:
                removed += bad
            else:
                keep.append(para)
        if keep:
            out.append(dict(b, data=dict(b["data"], md="\n\n".join(keep))))
    if any(r.startswith("실패한 조치") for r in removed):
        # 뺀 자리에 이유와 아직 해 보지 않은 다른 방법을 — 지어내지 않고 advice 표에서만
        acts = sorted(advice.avoid_set(list(plan.get("avoid_tries") or [])) & set(advice.ACTION))
        lines = [f"앞서 해 보셨는데 안 된 방법({', '.join(advice.ACTION[a] for a in acts)})은 빼고 말씀드릴게요."]
        if plan.get("family") == "pan":
            pool = advice._DONE_OPTIONS if plan.get("stage") in (None, "done") else advice._COOKING_OPTIONS
            no_add = "add_ingredient" in set(plan.get("forbid") or [])
            opts = [
                line
                for key, line, adds in pool
                if key not in advice.avoid_set(list(plan.get("avoid_tries") or [])) and not (no_add and adds)
            ][:2]
            if opts:
                lines.append("\n".join(f"- {o}" for o in opts))
        idx = max((i for i, b in enumerate(out) if b.get("type") == "text"), default=-1) + 1
        out.insert(idx, {"type": "text", "data": {"md": "\n\n".join(lines)}})
    elif removed and had_text and not any(b.get("type") == "text" for b in out):
        out.insert(0, {"type": "text", "data": {"md": _FALLBACK}})
    if any(r.startswith("이미 알거나") for r in removed):
        # 질문 버튼을 뺐으면 그 질문 문장도 버튼 없이 홀로 남지 않게 뺀다
        trimmed = []
        for b in out:
            if b.get("type") == "text" and isinstance((b.get("data") or {}).get("md"), str):
                paras = [p for p in b["data"]["md"].split("\n\n") if not _only_questions([{"type": "text", "data": {"md": p}}])]
                if paras:
                    trimmed.append(dict(b, data=dict(b["data"], md="\n\n".join(paras))))
                continue
            trimmed.append(b)
        out = trimmed
    if removed and (not any(b.get("type") == "text" for b in out) or _only_questions(out)):
        # 빼고 나니 설명이 없거나 질문만 남았다 — 지어내지 않는 대체 문장으로 이어 준다
        idx = max((i for i, b in enumerate(out) if b.get("type") == "text"), default=-1) + 1
        out.insert(idx, {"type": "text", "data": {"md": _RECOVER}})
    return out, removed
