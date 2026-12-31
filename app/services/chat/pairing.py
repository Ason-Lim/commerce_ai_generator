"""어울리는 조합 묻기 — '무엇에 대해(주제 재료)'와 '무엇을 알고 싶은가(답할 대상)'를 나눈다 (2026-12-10 사용자 PDF · GPT 검토).

문제(PDF): 냉동블루베리(2만원 안) 추천 → '블루베리는 어떻게 먹어요' → '샐러드에 넣어서 먹을때 블루베리와 어울리는 소스는?'
→ 소스 설명 없이 '샐러드용 블루베리'를 새로 검색(냉동·2만원 조건도 빠져 22,800·29,900원 상품).
→ 이 말의 주제 재료는 블루베리(앞서 본 형태: 냉동), 쓰임은 샐러드, **답할 대상은 소스**. 구매 요청이 아니면 검색하지 않는다.

- 조합은 data/pairings.yaml 의 일반 조합 제안(분량 숫자 없음). 표에 없는 조합은 식품 상담(AI 정리 · 새 검색 없음)으로.
- 소스를 고르는 질문을 하면 답 받을 틀(pending kind=pair_q)을 두고 다음 말('부드러운 걸로')을 먼저 그 답으로 읽는다.
- 대화 기억(pair_ctx)은 주제·형태·쓰임·고른 소스·없는 재료·뺀 재료만. 블루베리 예산은 드레싱에 저절로 옮기지 않는다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from app.services.chat import blocks as B

PATH = Path(__file__).resolve().parents[3] / "data" / "pairings.yaml"
TARGET_WORDS = r"소스|드레싱|양념|곁들임"
_ASK = re.compile(
    rf"(?:어울리는|어울릴|잘\s*맞는|곁들일|곁들이면\s*좋은|뿌릴|뿌려\s*먹을)\s*(?P<t1>{TARGET_WORDS})"
    rf"|(?P<t2>{TARGET_WORDS})\s*(?:는|은|로|으로)?\s*(?:뭐가|뭘|무엇|어떤\s*(?:게|거|걸)|어떤건|뭐)\s*(?:좋|어울|맞|넣|있)"
    rf"|(?P<t3>{TARGET_WORDS})\s*(?:추천|알려|소개)"
)
_BUY = re.compile(r"파는|완제품|시판|제품\s*(?:으로|을|좀)?\s*(?:찾|추천|보여)|사고\s*싶|살\s*(?:래|게|거)|구매")
_USAGE = re.compile(r"샐러드|요거트|빵|고기|구이|스테이크|생선")
_FORM = re.compile(r"냉동|생물|생과|건조|말린")
_STYLE = [
    ("lemon_oil", re.compile(r"산뜻|가벼|상큼|레몬|오일|올리브|첫\s*번째|1\s*번")),
    ("yogurt", re.compile(r"부드러|요거트|요구르트|크리미|고소|두\s*번째|2\s*번")),
    ("balsamic", re.compile(r"새콤|발사믹|식초|세\s*번째|3\s*번")),
]
# '스파게티 소스 추천해줘' — 소스 이름을 다 말한 것이라 어디에 쓸지 되묻지 않고 상품을 찾는다 (2026-12-31 사이트에서 물어봄)
_NAMED = re.compile(
    r"^(?:그럼\s*)?(?P<w>[가-힣]{2,8})\s*(?:소스|드레싱|양념)\s*(?:좀|하나|를|을)?\s*추천\s*(?:좀\s*)?(?:해\s*)?(?:줘|주세요|줄래|부탁\S*)?\s*[.?!~]*$"
)
_NOT_NAME = re.compile(
    r"(?:[는은운한를을]|에|에서|랑|하고|[와과의])$|^(?:다른|어떤|무슨|이런|그런|요즘|인기|추천|간단|여기|거기|완제품|시판)"
)
_NEW = re.compile(r"됐고|그만|레시피|만드는\s*(?:법|방법)")
_NO_HAVE = re.compile(r"^(?P<w>[가-힣]{1,8}?)\s*(?:은|는|이|가)?\s*(?:없어|없는데|없어요|없음|안\s*팔|못\s*구)")
_OMIT_Q = re.compile(
    r"(?P<w>[가-힣]{1,6}?)\s*(?:은|는|을|를)?\s*(?:안\s*넣어도|빼도|없어도|안\s*써도)\s*(?:돼|될까|되나|괜찮)"
)
_OMIT = re.compile(r"^(?P<w>[가-힣]{1,6}?)\s*(?:은|는|을|를)?\s*(?:빼\s*(?:줘|주세요)|빼줘|안\s*넣을\S*|넣지\s*마)")
_SWITCH = re.compile(
    r"(?:그럼|그러면|대신)?\s*(?P<w>\S+?)\s*(?:소스|드레싱)?\s*(?:로|으로)\s*(?:할래|할게|바꿔|갈게|해\s*줘)"
)
_SUMMARY = re.compile(r"(?:소스|드레싱)\s*만\s*(?:다시\s*)?(?:정리|요약|알려)")
_BUDGET_AGAIN = re.compile(r"아까\s*(?:처럼|대로)|같은\s*예산")
_TOTAL = re.compile(r"합쳐서|합해서|모두\s*합|전체\s*(?:로|예산)|다\s*합쳐")


@lru_cache(maxsize=1)
def table() -> dict:
    import yaml

    try:
        return yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def _topic_from(text: str, seen_query: str | None) -> tuple[str | None, str | None]:
    """(주제 재료, 앞서 본 형태). 문장의 '○○와/랑/에' 앞 낱말 → 없으면 앞서 본 상품 검색어."""
    m = re.search(r"([가-힣]{2,8}?)\s*(?:와|과|랑|이랑|하고|에)\s*(?:잘\s*)?(?:어울|곁들|맞|뿌)", text or "")
    topic = m.group(1) if m else None
    q = re.sub(r"\s+", "", seen_query or "")
    form = (_FORM.search(q) or [None])[0] if q else None
    if topic and q and topic in q:
        return topic, form
    if not topic and q:
        return re.sub(r"^(?:냉동|생물|생|국산|수입|유기농)", "", q) or q, form
    return topic, (form if topic and q and topic in q else None)


def detect(text: str | None, seen_query: str | None = None) -> dict | None:
    t = (text or "").strip()
    m = _ASK.search(t)
    if not m or len(t) > 60:
        return None
    target = next(g for g in m.groups() if g)
    topic, form = _topic_from(t, seen_query)
    usage = (_USAGE.search(t) or [None])[0]
    found = {"target": target, "topic": topic, "form": form, "usage": usage, "buy": bool(_BUY.search(t))}
    if (n := _NAMED.match(t)) and not _NOT_NAME.search(n["w"]) and entry(found) is None:
        return None
    return found


def entry(found: dict) -> dict | None:
    for e in table().values():
        if found["target"] in e.get("target", []) and (not e.get("usage") or found.get("usage") in e["usage"]):
            return e
    return None


def _opt(e: dict, key: str | None) -> dict | None:
    return next((o for o in e["options"] if o["key"] == key), None)


def answer(found: dict, e: dict, ctx: dict | None = None) -> tuple[list[dict], dict]:
    """(블록, pair_ctx). 소스 2~3가지 + 고르기 질문(칩)."""
    ctx = dict(
        ctx or {},
        topic=found.get("topic"),
        form=found.get("form"),
        usage=found.get("usage"),
        target=found["target"],
        kind="salad_sauce",
    )
    subj = (
        f"{found['topic']} {found['usage']}"
        if found.get("topic") and found.get("usage")
        else (found.get("topic") or found.get("usage") or "")
    )
    rows = "\n".join(f"| {o['name']} | {'·'.join(o['base'])} | {o['taste']} |" for o in e["options"])
    md = (
        f"**{subj}**에는 "
        + ", ".join(o["name"] for o in e["options"])
        + "를 제안할 수 있어요 (일반 조합 제안 · 분량은 취향껏).\n\n"
        "| 소스 | 바탕 | 맛의 방향 |\n|---|---|---|\n" + rows + "\n\n" + e.get("fruit_note", "")
    )
    out = [B.text(md)]
    if found.get("form") == "냉동":
        out.append(
            B.notice(
                f"앞서 보신 **냉동{found.get('topic') or ''}**는 제품의 섭취·해동·가열 안내를 먼저 확인해 주세요 — "
                "해동하면 물이 나와 샐러드에는 먹기 직전에 넣는 편이 좋아요."
            )
        )
    out.append(B.text("**어떤 쪽이 좋으세요?**"))
    out.append(
        B.chips(
            [f"{o['style']}한 소스" if not o["style"].endswith("운") else f"{o['style']} 소스" for o in e["options"]]
            + ["완제품 드레싱 찾기"]
        )
    )
    return out, ctx


def pending(ctx: dict) -> dict:
    return {"kind": "pair_q", "id": "sauce_style", "topic": ctx.get("topic")}


def match(text: str | None, ctx: dict, pq: dict | None) -> tuple[str, object]:
    """이어지는 말 → (종류, 값). choose · buy · no_have · omit_q · omit · summary · budget_ask · total · none."""
    t = " ".join((text or "").split())
    if not t or _NEW.search(t):
        return "none", None
    if _SUMMARY.search(t):
        return "summary", None
    if _TOTAL.search(t) and re.search(r"\d+\s*만\s*원|\d{4,}\s*원", t):
        return "total", None
    if _BUDGET_AGAIN.search(t):
        return "budget_ask", None
    if _BUY.search(t) and re.search(r"드레싱|소스|제품|파는|완제품", t):
        return "buy", None
    if m := _OMIT_Q.search(t):
        return "omit_q", m["w"]
    if m := _OMIT.search(t):
        return "omit", m["w"]
    if m := _NO_HAVE.search(t):
        return "no_have", m["w"]
    if (m := _SWITCH.search(t)) or pq:
        for key, rx in _STYLE:
            if rx.search(t):
                return "choose", key
    return "none", None


def _name_of(key: str | None) -> str:
    e = table().get("salad_sauce") or {}
    o = _opt(e, key) if e else None
    return o["name"] if o else "소스"


def reply(kind: str, val, ctx: dict) -> tuple[list[dict], dict, dict | None, str | None]:
    """(블록, 새 ctx, 다음 pending, 상품 검색어 또는 None)."""
    e = table().get("salad_sauce") or {}
    sweet = e.get("sweet", "꿀")
    tail = B.notice("조합 설명만 했어요 — 상품을 새로 찾지 않았어요.")
    if kind == "choose":
        o = _opt(e, val)
        ctx = dict(ctx, choice=val)
        missing = [b for b in o["base"] if any(n in b for n in (ctx.get("no_have") or []))]
        ex = ctx.get("exclude") or []
        md = (
            f"**{o['name']}**로 할게요 — {o['taste']}이에요. 바탕은 "
            + "·".join(o["base"])
            + (f", 단맛은 {sweet}로 조절해요" if sweet not in ex else f" ({sweet}는 빼기로 하셨어요)")
            + "."
        )
        if missing:
            md += f"\n\n없다고 하신 재료(**{'·'.join(missing)}**)가 바탕에 들어가요 — 다른 소스로 바꿀지, 살지는 정해 주세요."
        chips = ["완제품 드레싱 찾기", "소스만 다시 정리해 줘"] + ([f"{missing[0]} 추천해 줘"] if missing else [])
        return [B.text(md), B.chips(chips), tail], ctx, None, None
    if kind == "no_have":
        ctx = dict(ctx, no_have=list(dict.fromkeys((ctx.get("no_have") or []) + [val])))
        hit = [o for o in e["options"] if val in "".join(o["base"]) or val in o["name"]]
        md = f"**{val}**는 없다고 기록했어요. 사러 가거나 다른 소스로 바꾸지는 않았어요 — 원하시는 쪽을 골라 주세요."
        others = [o for o in e["options"] if o not in hit]
        chips = [f"그럼 {o['style']} 소스로 할래" for o in others] + [f"{val} 추천해 줘"]
        return [B.text(md), B.chips(chips)], ctx, None, None
    if kind == "omit_q":
        md = (
            f"네, **{val}**는 빼도 돼요 — 단맛이나 풍미를 더하는 선택 재료예요. 과일이 충분히 달면 없이도 괜찮아요. "
            "(아직 뺀 것으로 기록하지는 않았어요 — 빼려면 '꿀은 빼 줘'라고 말씀해 주세요.)"
        )
        return [B.text(md), B.chips([f"{val}은 빼 줘"]), tail], ctx, None, None
    if kind == "omit":
        ctx = dict(ctx, exclude=list(dict.fromkeys((ctx.get("exclude") or []) + [val])))
        md = f"**{val}**는 빼기로 했어요" + (f" ({_name_of(ctx.get('choice'))} 기준)." if ctx.get("choice") else ".")
        return [B.text(md), B.chips(["소스만 다시 정리해 줘", "완제품 드레싱 찾기"])], ctx, None, None
    if kind == "summary":
        return [B.text(summary_md(ctx)), B.chips(["완제품 드레싱 찾기"])], ctx, None, None
    if kind == "budget_ask":
        b = ctx.get("topic_budget")
        md = (
            "앞서 말씀하신 예산"
            + (f"({b})" if b else "")
            + "은 블루베리를 찾을 때의 조건이었어요. 이번 드레싱에도 같은 예산을 쓸까요, "
            "블루베리까지 합친 전체 예산인가요?"
        )
        chips = ["드레싱만 " + (b or "2만원") + " 안으로", "블루베리까지 합쳐서 " + (b or "2만원")]
        return [B.text(md), B.chips(chips)], ctx, None, None
    if kind == "total":
        md = (
            "두 상품을 합친 전체 예산은 아직 묶어서 계산하지 못해요 — 블루베리 상품을 몇 번으로 할지 알려 주시면 남은 금액 안에서 "
            "드레싱을 찾아 드릴게요. 예산을 삭제하거나 다른 품목에 그대로 옮기지는 않았어요."
        )
        return [B.text(md), B.chips(["1번 블루베리로 할게"])], ctx, None, None
    if kind == "buy":
        o = _opt(e, ctx.get("choice"))
        q = o["buy"] if o else "샐러드드레싱"
        return [], ctx, None, q
    return [], ctx, None, None


def summary_md(ctx: dict) -> str:
    e = table().get("salad_sauce") or {}
    o = _opt(e, ctx.get("choice"))
    lines = [f"**{(ctx.get('topic') or '') + ' ' + (ctx.get('usage') or '')}** 소스 정리".strip()]
    if o:
        lines.append(f"- 고른 소스: {o['name']} ({'·'.join(o['base'])})")
    else:
        lines.append("- 후보: " + " · ".join(x["name"] for x in e.get("options", [])))
    if ctx.get("no_have"):
        lines.append("- 없는 재료: " + "·".join(ctx["no_have"]))
    if ctx.get("exclude"):
        lines.append("- 뺀 재료: " + "·".join(ctx["exclude"]))
    if ctx.get("form") == "냉동":
        lines.append("- 냉동 블루베리는 제품의 섭취·해동 안내 확인")
    return "\n".join(lines)
