"""조리 상담의 대화 흐름 — 대상 확인 · 정정과 새 관찰 구분 · 되풀이 줄이기 · 복귀 (2026-12-16 사용자 PDF · GPT 검토).

답을 만들기 전에 네 가지를 정한다: ① 무엇에 대한 말인가(요리·몇 번째 장) ② 무슨 일인가(관찰·정정·질문·복귀)
③ 무엇이 불확실한가 ④ 이번 답에서 무엇을 보여 줄 것인가. 불확실하면 **기록을 바꾸지 않고** 하나만 묻는다.

- 전·부침개처럼 한 장씩 부치는 요리만 맡는다. 첫 상담(증상 → 지금 상태 → 팬 반응)은 cooking_tip 이 그대로 받는다.
- 조리 내용은 cooking_tip 에 이미 정리된 범위 안에서만 쓴다 (새 온도·시간·비율을 만들지 않는다). 외부 호출 0회.
- 순수 함수: step(text, state) → Out 또는 None(여기서 받지 않음). 저장·응답은 ChatService 가 한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.chat import blocks as B, cooking_tip as C

KIND = "cook_flow"
_NTH = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
_PIECE = re.compile(r"(첫|두|세|네|다섯)\s*(?:번째|째)|([1-5])\s*번째")
_NEW = re.compile(r"새로\s*(?:부친|부쳤|구운|구웠|올린|한)|새\s*장|방금\s*(?:부친|부쳤|구운|올린)|이번\s*(?:장|에|엔|거|건)|한\s*장\s*더")
_FIX = re.compile(r"잘못|고칠|고쳐|고친|정정|틀리게|다시\s*말하면|아까\s*(?:답|말|그)|사실은")
_YES = re.compile(r"^\s*(?:응|어|네|넵|예|맞아|맞아요|그래|ㅇㅇ|웅)(?:[\s,.!~]|$)")
_NO = re.compile(r"^\s*(?:아니|아뇨|ㄴㄴ|노)")
_NOW_ONLY = re.compile(r"상태만|상태\s*(?:좀\s*)?(?:간단|짧)|(?:간단히|짧게)\s*상태")
_DETAIL = re.compile(r"(?:자세(?:히|하게)|더\s*길게|풀어서)\s*(?:좀\s*)?(?:설명|알려|말해)|더\s*설명")
_VAGUE = re.compile(r"눅눅|축축|질척|바삭하지\s*않|안\s*바삭")
_GOOD = re.compile(r"바삭(?:해|하게|했|하네|하다)|잘\s*(?:됐|되었|구워졌|부쳐졌)|성공")
_BAD = re.compile(r"않|안\s|못|눅눅|축축|려면|싶|방법|어떻게|팁|나요|까요|\?")
_OTHER_REQ = re.compile(r"추천|찾아|사고\s*싶|살래|주문|가격|최저가|레시피|재료|준비할|그만")
_STAGE_OF = {"soggy_start": "from_start", "soggy_after": "after_plating", "soggy_center": "wet_center"}

# 기록을 문장으로 — '두 번째 장은 {…}으로 적어 둘게요'
SAY = {
    "sizzled": "반죽을 넣자마자 소리가 난 것", "quiet": "반죽을 넣고 한동안 소리가 없었던 것",
    "much_filling": "해물을 많이 넣은 것", "thin_batter": "반죽이 묽었던 것",
    "thick": "가운데가 두꺼웠던 것", "wet": "가운데에 물기가 모인 것", "thick_wet": "가운데가 두껍고 물기가 모인 것",
    "neither": "가운데는 괜찮았던 것", "good": "바삭하게 된 것",
    "from_start": "처음부터 눅눅했던 것", "after_plating": "접시에 놓은 뒤 눅눅해진 것", "wet_center": "가운데가 축축한 것",
    "soggy": "눅눅했던 것", "undercooked": "속이 덜 익은 것",
}
# 지금 상태 한 줄 — '{두 번째 장}의 {가운데가 축축}하다고 하셨어요'
NOW = {
    "from_start": "처음부터 눅눅하다", "after_plating": "접시에 놓으면 눅눅해진다", "wet_center": "가운데가 축축하다",
    "soggy": "눅눅하다", "undercooked": "속이 덜 익었다", "quiet": "반죽을 넣고 한동안 조용했다", "sizzled": "반죽을 넣자마자 소리가 났다",
    "thick": "가운데가 두껍다", "wet": "가운데에 물기가 모였다", "thick_wet": "가운데가 두껍고 물기가 모였다",
    "much_filling": "해물을 많이 넣었다", "thin_batter": "반죽이 묽었다", "neither": "가운데는 괜찮다", "good": "바삭하게 됐다",
}
# 화면 상태 표시줄의 짧은 말
TAG = {
    "from_start": "처음부터 눅눅함", "after_plating": "접시에서 눅눅해짐", "wet_center": "가운데가 축축함", "soggy": "눅눅함",
    "undercooked": "속이 덜 익음",
    "quiet": "넣고 한동안 조용", "sizzled": "넣자마자 소리 남", "thick": "가운데가 두꺼움", "wet": "가운데에 물기",
    "thick_wet": "가운데가 두껍고 물기", "much_filling": "해물 많이", "thin_batter": "묽은 반죽", "good": "바삭하게 됨",
}


@dataclass
class Out:
    blocks: list[dict]
    tip: dict
    pending: dict | None = None
    focus: bool = True          # 이 조리 상담을 지금 이야기로 둔다
    keep_memory: bool = False   # 아직 확인 전 — 이번 말로 바뀐 기억을 되돌린다
    forget_now: bool = False    # 지난 '굽는 중·다 구움'을 지금으로 이어 쓰지 않는다
    answers: dict = field(default_factory=dict)   # 확정된 첫 장 관찰 (kitchen 기억과 맞춤)


def nth(n: int) -> str:
    return {1: "첫 번째", 2: "두 번째", 3: "세 번째", 4: "네 번째", 5: "다섯 번째"}.get(n, f"{n}번째")


def piece_no(text: str) -> int | None:
    m = _PIECE.search(text or "")
    return (_NTH.get(m.group(1) or "") or int(m.group(2) or 1)) if m else None


def said(n: int, val: str) -> str:
    """'두 번째 장의 **가운데가 축축하다**고' · '첫 번째 장은 **처음부터 눅눅하다**고' (주어가 겹치지 않게)."""
    return f"{nth(n)} 장{'의' if NOW[val].startswith(('가운데', '속')) else '은'} **{NOW[val]}**고"


def _chips(items: list[str]) -> dict:
    """이 답에만 맞는 버튼 — 다음 말이 오면 화면에서 거둔다 (지난 버튼이 남아 다른 질문의 답으로 읽히지 않게)."""
    b = B.chips(items)
    b["data"]["once"] = True
    return b


# ── 장별 기록 ─────────────────────────────────────────────────────────────────────────────────────────────


def pieces(tip: dict) -> list[dict]:
    """장별 기록 사본. 첫 장은 옛 자리(tip.answers)와 같은 기록이다."""
    got = [dict(p, answers=dict(p.get("answers") or {})) for p in tip.get("pieces") or []]
    if not got:
        return [{"n": 1, "answers": dict(tip.get("answers") or {})}]
    got[0]["answers"].update(tip.get("answers") or {})
    return got


def current(tip: dict) -> dict:
    ps = pieces(tip)
    n = tip.get("piece") or ps[-1]["n"]
    return next((p for p in ps if p["n"] == n), ps[-1])


def record(tip: dict, n: int, qid: str, val: str, *, fix: bool = False) -> dict:
    """n번째 장에 관찰 하나를 적는다 (없는 장이면 만든다). 다른 장의 기록은 건드리지 않는다."""
    ps = pieces(tip)
    p = next((x for x in ps if x["n"] == n), None)
    if p is None:
        p = {"n": n, "answers": {}}
        ps.append(p)
    before = p["answers"].get(qid)
    if qid == "stages":
        before = None
        had = [s for s in p["answers"].get("stages") or [] if s != "soggy"]      # 뭉뚱그린 '눅눅'은 자세한 말이 오면 바꾼다
        p["answers"]["stages"] = [val] if fix else list(dict.fromkeys([*had, val]))
    else:
        p["answers"][qid] = val
    out = dict(tip, piece=n)
    if len(ps) > 1:
        out["pieces"] = sorted(ps, key=lambda x: x["n"])
    if n == 1:
        out["answers"] = dict(p["answers"])
    if fix and before and before != val:
        out["corrected"] = [*(tip.get("corrected") or []), {"n": n, "qid": qid, "from": before, "to": val}]
    out.pop("next_asked", None)
    out.pop("continuing", None)
    return out


def latest(p: dict) -> str | None:
    """그 장의 상태를 가장 잘 말해 주는 값 하나 — 결과 > 증상 > 팬 반응."""
    a = p.get("answers") or {}
    if a.get("result"):
        return a["result"]
    if a.get("stages"):
        return a["stages"][-1]
    return next((a[k] for k in ("center_state", "center_cause", "sizzle") if a.get(k) in NOW), None)


def tags(p: dict) -> list[str]:
    a = p.get("answers") or {}
    vals = [*(a.get("stages") or []), *(a.get(k) for k in ("sizzle", "center_state", "center_cause", "result"))]
    return list(dict.fromkeys(TAG[v] for v in vals if v in TAG))


def status(tip: dict) -> dict:
    """지금 상태 표시줄 + 접어 둔 이전 기록. 손님이 고친 답은 최신 값만 적는다."""
    cur = current(tip)
    rows = [{"label": f"{nth(p['n'])} 장", "tags": tags(p)} for p in pieces(tip) if tags(p)]
    return B.cook_status(tip["dish"], f"{nth(cur['n'])} 장", tags(cur), rows if len(rows) > 1 else [])


# ── 다음 장·지금 장에 할 일 (cooking_tip 에 있는 요령만, 상황에 맞는 것부터) ───────────────────────────────


def _next_lines(p: dict) -> list[tuple[str, str]]:
    a = p.get("answers") or {}
    stages, cs, cc = set(a.get("stages") or []), a.get("center_state"), a.get("center_cause")
    wet = bool({"wet_center", "undercooked"} & stages)
    out = []
    if a.get("sizzle") == "quiet":
        out.append(("preheat", "다음 장은 **팬을 더 달군 뒤** 부쳐 보세요. 반죽을 조금 떨어뜨려 **바로 지글거릴 때** 올리면 돼요."))
    if cc == "much_filling":
        out.append(("spread", "다음 장은 해물을 **한곳에 몰지 말고 나눠** 올려 주세요. 물기도 닦아 주세요."))
    if cs == "thick":
        out.append(("thin", "다음 장은 반죽을 **더 작고 얇게** 펴 보세요. 큰 한 장보다 작은 여러 장이 다루기 쉬워요."))
    if cs in ("wet", "thick_wet") or a.get("sizzle") == "sizzled" or wet:
        why = " 처음에 소리는 났으니 팬 온도만 원인으로 보지는 않을게요." if a.get("sizzle") == "sizzled" else ""
        out.append(("dry_thin", "다음 장은 **재료의 물기를 닦고, 반죽을 작고 얇게** 펴는 것부터 바꿔 보세요." + why))
    if cs in ("wet", "thick_wet") or wet:
        out.append(("spread", "다음 장은 해물 같은 재료를 **한곳에 몰지 말고 나눠** 올려 보세요. 겹친 곳에서 물이 나와요."))
    if "after_plating" in stages:
        out.append(("steam", "다음 장은 꺼낸 뒤 **포개지 말고** 철망이나 키친타월 위에 잠깐 올려 김을 빼 주세요."))
    if not out:
        out.append(("thin_heat", "다음 장은 **작고 얇게** 펴고, 팬을 충분히 **예열**한 뒤 부쳐 보세요."))
    if not any(k in ("thin", "dry_thin", "thin_heat") for k, _ in out):
        out.append(("thin", "다음 장은 반죽을 **작고 얇게** 펴 보세요. 큰 한 장보다 작은 여러 장이 다루기 쉬워요."))
    out += [("oil", "이번에는 **기름이 전 아래까지** 고르게 닿는지 봐 주세요. 팬을 살짝 기울이면 가장자리까지 잘 들어가요."),
            ("steam", "부친 뒤에는 **포개지 말고** 철망이나 키친타월 위에 잠깐 올려 김을 빼 주세요.")]
    return out


def next_advice(tip: dict) -> tuple[str, dict]:
    """이 상담에서 아직 말하지 않은 것 하나. 이미 다 말했으면 되풀이하지 않고 해 본 결과를 묻는다."""
    p = current(tip)
    told = list(tip.get("told") or [])
    line = next(((k, md) for k, md in _next_lines(p) if k not in told), None)
    if line is None:
        return "다음 장에 바꿀 점은 앞서 말씀드린 그대로예요. 부쳐 보시고 **어땠는지** 알려 주세요.", tip
    return line[1], dict(tip, told=[*told, line[0]])


def _next(tip: dict, *, going: bool = False) -> Out:
    """going: 손님이 '이어서 부칠 거야'라고 했다 — 이다음 말은 새로 부치는 장 이야기다 (어느 장인지 묻지 않는다)."""
    md, new = next_advice(tip)
    new = dict(new, next_asked=True)
    if going:
        new = dict({k: v for k, v in new.items() if k not in ("when", "state", "done_note")}, continuing=True)
    return Out([B.text(md), _chips(RESULT_CHIPS)], new, forget_now=going)


_LAST = re.compile(r"마지막\s*(?:장|거|이야|이에요|이었)|다\s*부쳤|반죽\S*\s*(?:다\s*)?(?:없|떨어|끝)")


def _end(tip: dict) -> Out:
    tip = {k: v for k, v in tip.items() if k not in ("when", "state", "done_note", "next_asked", "continuing")}
    return Out([B.text("네, 맛있게 드세요! 적어 둔 장별 기록은 그대로 남겨 둘게요.")], tip, forget_now=True)


STATE_CHIPS = ["가운데가 축축해", "처음부터 눅눅해", "바삭하게 됐어"]
_TALK = re.compile(r"나아|그대로|여전|똑같|별로|좋아졌|괜찮|익었|노릇|얇아")


def _small_talk(t: str, tip: dict, top: int, when: str | None) -> Out | None:
    """기다리는 질문이 없어도 조리 상담 중의 짧은 말은 상담이 받는다 — 상품 검색으로 보내지 않는다 (2026-12-16)."""
    if len(t) > 20 or "?" in t:
        return None
    if when == "cooking" or re.search(r"굽고\s*있|굽는\s*중", t):
        return _in_pan(tip, current(tip)["n"], "cooking")
    if ((n := piece_no(t)) and "장" in t) or _NEW.search(t):
        n = min(n or top + 1, top + 1)
        tip = dict(tip, next_asked=True, continuing=True) if n > top else \
            {k: v for k, v in dict(tip, piece=n).items() if k not in ("next_asked", "continuing")}
        return Out([B.text(f"{nth(n)} 장 이야기군요. **지금 어떤 상태인가요?**"), _chips(STATE_CHIPS)], tip)
    if _TALK.search(t):
        return _progress_answer(t, {}, tip)
    if C._UNSURE.search(t) or re.fullmatch(r"(?:응|네|넵|예|어|맞아|그래|아니|아니야|아니요|아뇨|둘\s*다\s*아니야|둘\s*다)[\s.,!~]*", t):
        return _leave(tip)
    return None


def _leave(tip: dict) -> Out:
    """'둘 다 아니야' — 어느 쪽도 아니면 기록을 건드리지 않고 지금 이야기를 다시 듣는다."""
    return Out([B.text("알겠어요, 적어 둔 기록은 그대로 둘게요.\n\n**지금은 전이 어떤 상태인가요?**"),
                _chips(STATE_CHIPS)], dict(tip, next_asked=True), keep_memory=True)


def now_advice(tip: dict, when: str) -> str:
    p = current(tip)
    a = p.get("answers") or {}
    cs = a.get("center_state")
    wet = bool({"wet_center", "undercooked"} & set(a.get("stages") or [])) or cs == "thick_wet"
    if _under(tip):
        head = "**가운데를 눌러 펴고**" if when == "cooking" else "팬을 다시 달궈"
        return f"{head} **속까지 익을 때까지** 더 익혀 주세요. 속이 익기 전에는 드시지 마세요."
    if when == "cooking":
        if cs == "neither":
            return "그러면 **기름**을 볼게요. 팬을 살짝 기울여 기름이 전 아래까지 고르게 닿게 해 주세요."
        if cs == "wet" and not wet:
            return "지금은 **뚜껑 없이** 중불에서 조금 더 익혀 수분을 날려 주세요."
        if cs == "thick" and not wet:
            return "지금은 **가운데를 뒤집개로 눌러 펴고** 조금 더 익혀 주세요."
        md = ("**가운데를 뒤집개로 살짝 눌러 펴고**, 뚜껑 없이 중불에서 조금 더 익혀 주세요." if wet else
              "중불에서 **뒤집개로 살짝 눌러 펴고**, 뚜껑 없이 조금 더 익혀 주세요.")
        return md + (" 해물이 속까지 익었는지도 봐 주세요." if "해물" in tip["dish"] else "")
    return ("팬을 다시 달궈 기름을 조금 두르고, **앞뒤로 다시 구워** 수분을 날려 주세요. "
            "꺼낸 뒤에는 포개지 말고 철망이나 키친타월 위에 두세요.")


def told(tip: dict, *keys: str) -> dict:
    return dict(tip, told=list(dict.fromkeys([*(tip.get("told") or []), *keys])))


PROGRESS_CHIPS = ["나아졌어", "그대로야", "다 구워서 꺼냈어"]


def _progress(tip: dict, md: str, *, tries: int = 0, more: str | None = None) -> Out:
    """지금 할 일을 말한 뒤 — 해 본 결과를 묻고 이어 간다 (2026-12-16 사용자 화면: 요령만 말하고 대화가 끊겼다).
    다음 장 이야기는 지금 장이 끝난 뒤에. 궁금하면 펼쳐 볼 수 있게 접어 둔다."""
    done = tip.get("state") == "done"
    q = "**다시 구워 보시니 나아졌나요?**" if done else "**해 보시니 좀 나아졌나요?**"
    body = B.text(md, more=more, more_label="다음 장 요령 미리 보기" if more else None)
    return Out([body, B.text(q), _chips(PROGRESS_CHIPS[:2] if done else PROGRESS_CHIPS)], tip,
               {"kind": KIND, "id": "progress", "dish": tip["dish"], "n": current(tip)["n"], "tries": tries})


def _ask_more(tip: dict, md: str) -> Out:
    return Out([B.text(md + "\n\n**다음 장도 이어서 부치시나요?**"), _chips(["응, 이어서 부칠 거야", "아니, 마지막 장이야"])], tip,
               {"kind": KIND, "id": "more", "dish": tip["dish"], "n": current(tip)["n"]})


def _under(tip: dict) -> bool:
    return "undercooked" in ((current(tip).get("answers") or {}).get("stages") or [])


def _progress_answer(t: str, pq: dict, tip: dict) -> Out | None:
    done, tries = tip.get("state") == "done", pq.get("tries") or 0
    hit = C.free_answer(t, tip)
    if hit and hit[0] == "sizzle":
        return None            # 팬 반응 이야기 — '안 나던데'의 '안'을 나아지지 않았다는 말로 읽지 않는다
    if re.search(r"이어서\s*부|더\s*부칠", t):
        return _next(tip, going=True)
    if _symptom(t) == "undercooked" and not _under(tip):
        tip = record(tip, current(tip)["n"], "stages", "undercooked")
        return _progress(tip, now_advice(tip, "done" if done else "cooking"))
    good = re.search(r"나아|좋아|괜찮|익었|바삭|노릇|됐|얇아", t) and not re.search(r"않|안\s|못|덜|아직", t)
    if _under(tip) and not good and not _YES.search(t):
        # 속이 덜 익은 전은 식히거나 그만 굽게 하지 않는다 — 익힐 때까지
        if tries == 0:
            return _progress(tip, "속이 익기 전에는 드시지 마세요. 한입 크기로 잘라 **단면을 팬에 대고 속까지** 익혀 주세요.", tries=1)
        return Out([B.text("잘라서 익혀도 속이 그대로면 **드시지 않는 편이** 안전해요. 다음 장은 더 작고 얇게 부쳐 보세요."),
                    _chips(["다음 장은 어떻게 해?"])], tip)
    if not done and C.now_stage(t) == "done" or re.search(r"꺼냈|꺼내\s*놨", t):
        if done:
            return None
        return _ask_more(dict(tip, state="done", when="done"),
                         "꺼내 놓으셨군요. **포개지 말고** 철망이나 키친타월 위에 두세요.")
    worse = re.search(r"그대로|여전|똑같|아직|아니|않|안\s|못|덜|(?<!장)별로|두꺼|두껍|눅눅|축축|물기|모르", t)
    if worse:
        if done:
            return _ask_more(tip, "그러면 같은 방법은 그만하고, 한입 크기로 잘라 **단면이 위로 오게** 철망이나 키친타월 위에 "
                                  "잠시 두세요. 속 김이 빠져 덜 축축해져요.")
        if tries == 0:
            return _progress(tip, "그러면 **한 번 더 뒤집어**, 뚜껑 없이 중불에서 수분을 날려 주세요.", tries=1)
        return _ask_more(tip, "가운데가 두꺼운 전은 **먹기 좋게 잘라** 단면을 팬에 잠깐 대 주면 속까지 덜 축축해져요.")
    if _YES.search(t) or re.search(r"나아|좋아|괜찮|익었|바삭|노릇|됐|얇아", t):
        if _under(tip):
            return _ask_more(tip, "다행이에요. 가운데를 잘라 **속까지 익었는지** 한 번 확인하고 드세요.")
        return _ask_more(tip, "다행이에요. " + ("" if done else "앞뒤가 노릇해지면 꺼내서, ") + "**포개지 말고** 철망이나 키친타월 위에 두세요.")
    return None


def center_answer(val: str | None, tip: dict) -> Out:
    """'가운데가 두껍거나 물기가 모여 있나요?'의 답 — 지금 할 일 하나와 이어지는 질문 하나."""
    lead = f"{C.NATURAL[val]}. " if val in C.NATURAL else ""
    when = "done" if tip.get("state") == "done" else tip.get("when")
    if when not in ("cooking", "done", "next"):
        return Out([B.text(lead + "**지금도 팬에서 굽고 있나요?**"), _chips([*NOW_CHIPS, "다음 장을 부칠 거야"])], tip, _ask_now(tip))
    nxt, keys = {
        "thick": ("다음 장은 반죽을 **더 작고 얇게** 펴 보세요.", ("thin", "dry_thin")),
        "wet": ("다음 장은 재료의 **물기를 닦고** 넣어 보세요.", ("dry_thin",)),
        "thick_wet": ("다음 장은 재료의 **물기를 닦고, 더 얇게** 펴 보세요.", ("thin", "dry_thin")),
    }.get(val or "", ("다음 장은 팬을 살짝 기울여 **기름이 전 아래까지** 고르게 닿게 해 보세요.", ("oil",)))
    if when == "next":
        return Out([B.text(f"{lead}{nxt}\n\n부쳐 보시고 **어땠는지** 알려 주세요."), _chips(RESULT_CHIPS)],
                   dict(told(tip, *keys), next_asked=True))
    # 접어 둔 요령은 아직 말한 것으로 치지 않는다 — '다음 장은 어떻게 해?'라고 하면 그때 본문으로
    return _progress(tip, lead + now_advice(tip, when), more=nxt)


def after_quiet(tip: dict) -> Out | None:
    """첫 장이 조용했다는 답 — 원인은 짧게, 지금 장을 이어서 묻는다 (굽는 중일 때만)."""
    if tip.get("when") != "cooking" or tip.get("state") == "done":
        return None
    md = "팬이 덜 달궈졌던 것 같아요. 이 장은 조금 더 익히면서 볼게요."
    a = current(tip)["answers"]
    if "center_state" in a or {"wet_center", "undercooked"} & set(a.get("stages") or []):
        return _progress(tip, md + " " + now_advice(tip, "cooking"), more=C.AFTER_QUIET)
    q = C.QUESTIONS["center_state"]
    return Out([B.text(md, more=C.AFTER_QUIET, more_label="다음 장 요령 미리 보기"), B.text(f"**{q['ask']}**"), B.chips(q["chips"])], tip,
               C.pending("center_state", tip["dish"]))


def _cause(val: str) -> str:
    """관찰을 확정한 뒤 붙이는 한 문단 — 원인은 가능성으로만."""
    return {
        "quiet": "팬이 덜 달궈졌을 수 있어요. 다음에는 반죽을 조금 떨어뜨려 **바로 지글거릴 때** 올려 보세요.",
        "sizzled": "팬은 어느 정도 달궈졌던 것 같아요. **반죽 두께와 재료의 물기**를 이어서 볼게요.",
        "much_filling": "해물이 겹치면 물이 나와 축축해지기 쉬워요. 다음에는 **나눠서** 올려 주세요.",
        "thin_batter": "반죽이 묽으면 가운데가 늦게 익어요. 가루 **포장에 적힌 물 양**을 확인해 보세요.",
    }.get(val, "")


# ── 묻기 ─────────────────────────────────────────────────────────────────────────────────────────────────

NOW_CHIPS = ["아직 굽고 있어", "다 구워서 꺼냈어"]
RESULT_CHIPS = ["이번 장은 바삭해", "이번 장도 눅눅해"]


def _ask_now(tip: dict) -> dict:
    return {"kind": KIND, "id": "now", "dish": tip["dish"], "n": current(tip)["n"]}


def _obs_question(tip: dict, qid: str, val: str) -> Out:
    n = current(tip)["n"]
    word = {"quiet": "조용했다는", "sizzled": "바로 지글거렸다는"}.get(val, "그랬다는")
    return Out([B.text(f"**방금 새로 부친 장이 {word} 뜻인가요, 아까 답을 고치신 건가요?**"),
                _chips(["새로 부친 장이야", "아까 답을 고칠게"])],
               tip, {"kind": KIND, "id": "obs", "dish": tip["dish"], "qid": qid, "val": val, "n": n}, keep_memory=True)


def _piece_question(tip: dict, stage: str, lead: str = "", when: str | None = None) -> Out:
    what = {"wet_center": "가운데가 축축한 건", "from_start": "처음부터 눅눅했던 건",
            "after_plating": "접시에서 눅눅해진 건",
            "undercooked": "속이 덜 익은 건"}.get(stage, "눅눅한 건")
    ns = [p["n"] for p in pieces(tip)]
    if len(ns) == 1:
        q, chips = f"**{what} 첫 번째 장인가요, 새로 부친 장인가요?**", ["첫 번째 장이야", "새로 부친 장이야"]
    else:
        chips = [f"{nth(n)} 장이야" for n in ns[-2:]] + ["새로 부친 장이야"]
        q = f"**{what} 몇 번째 장인가요?**"
    return Out([B.text((lead + " " if lead else "") + q), _chips(chips)], tip,
               {"kind": KIND, "id": "piece", "dish": tip["dish"], "stage": stage, "when": when}, keep_memory=True)


def _in_pan(tip: dict, n: int, when: str) -> Out:
    """손님이 '굽는 중'·'다 구웠다'까지 말했다 — 다시 묻지 않고 그 장에 지금 할 일과 다음 질문으로."""
    tip = {k: v for k, v in tip.items() if k not in ("when", "state", "done_note")}
    tip = dict(tip, when=when, **({"state": "done"} if when == "done" else {}))
    lead = f"{nth(n)} 장 이야기군요. "
    if when == "done" or "sizzle" in current(tip)["answers"]:
        return _progress(tip, lead + now_advice(tip, when))
    return Out([B.text(lead + now_advice(tip, when)), B.text(f"**{C.QUESTIONS['sizzle']['ask']}**"),
                _chips(C.QUESTIONS["sizzle"]["chips"])], tip, {"kind": KIND, "id": "sizzle", "dish": tip["dish"], "n": n})


def _later_sizzle(tip: dict, n: int, val: str) -> Out:
    """두 번째 장부터도 첫 장처럼 — 팬 반응을 들었으면 가운데 상태로 이어 묻는다 (굽는 중일 때)."""
    tip = record(tip, n, "sizzle", val)
    out = after_quiet(tip) if val == "quiet" else None
    if out is None:
        a = current(tip)["answers"]
        if {"wet_center", "undercooked"} & set(a.get("stages") or []):
            return _progress(tip, "처음에는 소리가 났군요. " + now_advice(tip, "cooking"))
        out = Out([B.text(f"처음에는 소리가 났군요. **{C.QUESTIONS['center_state']['ask']}**"),
                   _chips(C.QUESTIONS["center_state"]["chips"])], tip)
    elif (out.pending or {}).get("kind") == KIND:
        return out
    else:
        out.blocks[-1] = _chips(C.QUESTIONS["center_state"]["chips"])
    out.pending = {"kind": KIND, "id": "center", "dish": tip["dish"], "n": n}
    return out


def _recorded(tip: dict, n: int, val: str) -> Out:
    """증상을 그 장에 적었다 — 지금 굽는 중인지에 따라 할 일이 다르니 그것만 묻는다 (지난 '굽는 중'은 쓰지 않는다)."""
    tip = {k: v for k, v in tip.items() if k not in ("when", "state", "done_note")}
    if n == 1:
        md = f"첫 번째 장은 **{SAY[val]}**으로 적어 둘게요."
    else:
        md = f"**{nth(n)} 장의 상태로 따로 적어 둘게요.**"
    return Out([B.text(md + " 지금도 팬에서 굽고 있나요?"), _chips(NOW_CHIPS)], tip, _ask_now(tip), forget_now=True)


def _new_piece(tip: dict, n: int, qid: str, val: str) -> Out:
    first = (pieces(tip)[0].get("answers") or {}).get(qid)
    tip = {k: v for k, v in record(tip, n, qid, val).items() if k not in ("when", "state", "done_note")}
    same = " 첫 번째 장과 같은 상황이에요." if first == val else ""
    md = f"**{nth(n)} 장은 {SAY[val]}**으로 따로 적어 둘게요.{same}"
    again = val == "quiet" and "preheat" in (tip.get("told") or [])
    if cause := ("이번에도 조용했다면, 앞 장을 꺼낸 뒤 **팬을 다시 충분히 달구고** 반죽을 올려 보세요." if again else _cause(val)):
        md += "\n\n" + cause
    tip, chips = _after(tip, val)
    return Out([B.text(md), chips, status(tip)], tip, forget_now=True)


def _after(tip: dict, val: str) -> tuple[dict, dict]:
    """관찰을 적은 뒤의 버튼 — 다음 장 요령을 이미 말했으면(조용했음) 같은 질문 대신 해 본 결과를 고르게."""
    if val == "quiet":
        return dict(told(tip, "preheat"), next_asked=True), _chips(RESULT_CHIPS)
    return tip, _chips(["다음 장은 어떻게 해?"])


def _corrected(tip: dict, n: int, qid: str, val: str) -> Out:
    tip = record(tip, n, qid, val, fix=True)
    md = f"{nth(n)} 장은 **{SAY[val]}**으로 고쳤어요."
    if cause := _cause(val):
        md += "\n\n" + cause
    tip, chips = _after(tip, val)
    return Out([B.text(md), chips], tip, answers={qid: val} if n == 1 and qid != "stages" else {})


def back(tip: dict) -> Out:
    """상담 복귀 — 최신 상태 한 줄과 다음 질문 하나. 지난 기록은 접어 둔다."""
    tip = {k: v for k, v in tip.items() if k not in ("when", "state", "done_note")}
    cur = current(tip)
    val = latest(cur)
    lead = f"**{tip['dish']} 상담으로 돌아왔어요.**"
    if not val:
        return Out([B.text(lead + " 지금 전 상태가 어떤지 알려 주세요.")], tip, forget_now=True)
    if val == "good":
        return Out([B.text(f"{lead} 마지막에 {said(cur['n'], val)} 하셨어요. 더 궁금한 점이 있으세요?"),
                    status(tip)], tip, forget_now=True)
    md = f"{lead} 마지막에 {said(cur['n'], val)} 하셨어요.\n\n지금도 굽고 있나요, 꺼내 놓으셨나요?"
    return Out([B.text(md), _chips([*NOW_CHIPS, "다음 장을 부칠 거야"]), status(tip)], tip, _ask_now(tip), forget_now=True)


# ── 판정 ─────────────────────────────────────────────────────────────────────────────────────────────────


def _symptom(t: str) -> str | None:
    """전 이야기로만 읽히는 증상 — 국·볶음에도 쓰는 '눌어붙어'는 뺀다."""
    if re.search(r"(?:덜|안)\s*익", t):
        return "undercooked"              # 말한 그대로 — '덜 익었다'를 '축축하다'로 바꿔 되묻지 않는다
    code = next((c for c, rx, *_ in C._SYMPTOMS if rx.search(t)), None)
    if code in _STAGE_OF:
        return _STAGE_OF[code]
    return "soggy" if _VAGUE.search(t) and not re.search(r"안\s*눅눅|눅눅하지\s*않", t) else None


def _names_other(t: str, dish: str) -> bool:
    """문장에 다른 요리 이름이 있는가 ('김치전이 눅눅해'·'미역국이 싱거워')."""
    from app.services.chat import dish_ctx, dish_tip, soup_tip

    for name in (soup_tip.dish_in(t), dish_tip.dish_in(t), dish_ctx.find(t), C._dish_of(t)):
        if name and name != "전" and name not in dish and dish not in name:
            return True
    return False


def _elsewhere(state: dict, dish: str) -> str | None:
    """조리 상담을 두고 넘어간 다른 요리 (전이 아닌 것). 없으면 None."""
    from app.services.chat import dish_ctx

    if state.get("cook_focus") == dish:
        return None
    cur = (dish_ctx.current(state) or {}).get("dish") or state.get("cook_focus")
    return None if not cur or C.pan_dish(cur) else cur


def _answer_pending(t: str, pq: dict, tip: dict, state: dict) -> Out | None:
    pid, dish = pq.get("id"), tip["dish"]
    n_said = piece_no(t)
    top = max(p["n"] for p in pieces(tip))
    if pid == "obs":
        qid, val, n = pq["qid"], pq["val"], pq.get("n") or 1
        if n_said and n_said > top or (_NEW.search(t) and not _FIX.search(t)):
            return _new_piece(tip, n_said if n_said and n_said > top else top + 1, qid, val)
        if _FIX.search(t) or n_said:
            return _corrected(tip, n_said or n, qid, val)
        if re.search(r"둘\s*다|아니야|아니요|아뇨", t):
            return _leave(tip)
        if C._UNSURE.search(t):
            return Out([B.text("괜찮아요, 적어 둔 기록은 그대로 둘게요.\n\n" + _cause(val))], tip, keep_memory=True)
    elif pid == "which":
        here = re.sub(r"\s", "", t)
        short = dish[-2:]                                      # '해물파전' → '파전 이야기야'도 같은 요리
        other = pq.get("other") or ""
        if _NO.search(t) or (other and other in here):
            from app.services.chat import soup_tip

            soup = soup_tip.soup_dish(other)
            return Out([B.text(f"**{other}** 이야기군요. 어떤 점이 아쉬우세요?"),
                        *([_chips(["국물이 싱거워", "국물이 짜"])] if soup else [])], tip, focus=False, keep_memory=True)
        if _YES.search(t) or short in here:
            lead = f"{dish} 상담으로 돌아왔어요."
            tip = {k: v for k, v in tip.items() if k not in ("when", "state", "done_note")}
            if pq.get("obs"):
                o = _obs_question(tip, *pq["obs"]) if (current(tip)["answers"].get(pq["obs"][0])) else \
                    _corrected(tip, current(tip)["n"], *pq["obs"])
                o.blocks[0]["data"]["md"] = lead + " " + o.blocks[0]["data"]["md"]
                o.forget_now = True
                return o
            if n_said:
                return _soggy(tip, n_said, pq["stage"], pq.get("when"))
            o = _piece_question(tip, pq["stage"], lead, pq.get("when"))
            o.forget_now = True
            return o
    elif pid == "piece":
        stage = pq["stage"]
        if n_said or _NEW.search(t) or re.search(r"다음\s*장", t):
            n = n_said or top + 1
            return _soggy(tip, n, stage, pq.get("when"))
        hit = C.free_answer(t, tip)
        if hit and hit[0] == "sizzle":
            # 장 번호 대신 팬 반응으로 답했다 — 첫 장 기록과 다르면 새 장이다. 앞서 말한 증상도 함께 적는다
            if pieces(tip)[-1]["answers"].get("sizzle") in (None, hit[1]):
                return _piece_question(tip, stage, when=pq.get("when"))
            new = record(tip, top + 1, "stages", stage)
            if pq.get("when") == "cooking":
                return _later_sizzle(dict({k: v for k, v in new.items() if k != "state"}, when="cooking"), top + 1, hit[1])
            return _new_piece(new, top + 1, *hit)
        if re.search(r"둘\s*다|아니야|아니요|아뇨", t):
            return _leave(tip)
        if C._UNSURE.search(t):
            return Out([B.text("괜찮아요. 지금도 팬에서 굽고 있나요?"), _chips(NOW_CHIPS)], tip, _ask_now(tip), forget_now=True)
    elif pid == "fix":
        for qid in ("sizzle", "center_state", "center_cause"):
            for val, rx in C._ANS[qid]:
                if qid in pq.get("qids", []) and val in SAY and rx.search(t):
                    return _corrected(tip, n_said or pq.get("n") or 1, qid, val)
        if st := _symptom(t):
            return _corrected(tip, n_said or pq.get("n") or 1, "stages", st)
    elif pid == "sizzle":
        kind, val = C.match_answer(t, C.pending("sizzle", dish))
        if kind == "answer":
            if tip.get("when") == "cooking" and tip.get("state") != "done":
                return _later_sizzle(tip, pq["n"], val)
            return _new_piece(tip, pq["n"], "sizzle", val)
        if kind == "unsure":
            md, tip = next_advice(tip)
            return Out([B.text("괜찮아요. " + md)], tip)
    elif pid == "now":
        kind, val = C.match_answer(t, C.pending("cook_when", dish))
        if re.search(r"부칠\s*거|부치려", t):
            kind, val = "answer", "next"
        if kind == "answer" and val in ("cooking", "done"):
            new = dict(tip, when=val, **({"state": "done"} if val == "done" else {}))
            lead = "아직 굽는 중이군요. " if val == "cooking" else "꺼내 놓으셨군요. "
            return _progress(new, lead + now_advice(new, val))
        if kind == "answer" or kind == "unsure":
            return _next(tip, going=kind == "answer")
    elif pid == "center":
        kind, val = C.match_answer(t, C.pending("center_state", dish))
        if kind == "answer":
            return center_answer(val, record(tip, pq["n"], "center_state", val))
        if kind == "unsure":
            return _progress(tip, "괜찮아요. " + now_advice(tip, "cooking"))
    elif pid == "progress":
        return _progress_answer(t, pq, tip)
    elif pid == "more":
        if _NO.search(t) or _LAST.search(t) or re.search(r"끝|없어", t):
            return _end(tip)
        if _YES.search(t) or re.search(r"이어서|부칠|더\s*부|남았", t):
            return _next(tip, going=True)
    return None


_RETURN = re.compile(r"돌아갈|돌아가|이어서|이어\s*갈|계속\s*(?:할|준비)|마저\s*(?:할|준비)")


def prep_return(text: str | None, state: dict) -> dict | None:
    """조리 상담을 하다가 준비하던 다른 요리로 돌아가는 말이면 그 준비 기록(dish_ctx), 아니면 None."""
    from app.services.chat import dish_ctx

    t = " ".join((text or "").split())
    ctx, tip = dish_ctx.current(state), state.get("cook_tip") or {}
    if not ctx or not tip.get("dish") or ctx["dish"] == tip["dish"] or len(t) > 40 or not _RETURN.search(t):
        return None
    return ctx if ctx["dish"] in re.sub(r"\s", "", t) and not re.search(r"레시피|추천|상품", t) else None


def step(text: str | None, state: dict) -> Out | None:
    """이 말을 조리 상담 흐름이 받으면 답(Out), 아니면 None."""
    t = " ".join((text or "").split())
    tip = state.get("cook_tip") or {}
    dish = tip.get("dish")
    if not t or len(t) > 80 or not C.pan_dish(dish):
        return None
    from app.services.chat import prep_guard

    pq = state.get("pending") or {}
    if prep_guard.WHERE_NOW.search(t) or (prep_guard.PIECE_SUMMARY.search(t) and not _NOW_ONLY.search(t)):
        return None        # '장별로 나눠서 보여 줘' — 기다리는 질문의 답이 아니라 기록 보기
    asks = bool(re.search(r"\?|어떻게|상태만|자세히", t))      # 되묻는 말도 답이 아니다
    if pq.get("kind") == KIND and pq.get("dish") == dish and not _OTHER_REQ.search(t) and not asks \
            and (out := _answer_pending(t, pq, tip, state)) is not None:
        return out
    if _OTHER_REQ.search(t) or _names_other(t, dish):
        return None
    if pq.get("kind") == "cook_q" and pq.get("id") == "sizzle" and len(pieces(tip)) == 1 and not asks \
            and C.match_answer(t, pq)[0] == "clarify" and (s_ := _symptom(t)) not in (None, "soggy", "undercooked") \
            and s_ not in (current(tip)["answers"].get("stages") or []):
        # 팬 반응을 묻는 중에 다른 증상을 더 말했다 — 모르겠다고 하지 않고 함께 적은 뒤 질문을 잇는다
        q = C.QUESTIONS["sizzle"]
        return Out([B.text(f"**{SAY[s_]}**도 함께 적어 둘게요.\n\n**{q['ask']}**"), _chips(q["chips"])],
                   record(tip, 1, "stages", s_), dict(pq))
    if pq.get("kind") == "cook_q" and pq.get("dish") == dish and not _FIX.search(t) and not piece_no(t) \
            and C.match_answer(t, pq)[0] == "answer":
        return None        # 지금 기다리는 질문의 답('둘 다 아니야')을 정정으로 읽지 않는다 — 질문 경로가 받는다

    reading = (state.get("kitchen_last") or {}).get("reading") or {}
    if reading.get("text") == t and any(isinstance(x, dict) and x.get("result") for x in reading.get("tried") or []):
        return None        # 해 본 조치와 결과('다시 구웠는데 겉만 딱딱해졌어') — 다른 방법을 고르는 경로가 받는다
    if C.constraints(t) or C.history(t, dish):
        return None        # 조건·조리 이력도 전용 경로로

    n_said, sym = piece_no(t), _symptom(t)
    hit = C.free_answer(t, tip)
    if (m := prep_guard.RESUME.search(t)) and (dish in m.group(1) or m.group(1).strip() in (dish, dish[-2:])):
        return back(tip)

    other = _elsewhere(state, dish)
    if other:
        # 다른 요리를 준비하는 중 — 전에서 쓰는 말이면 어느 요리 이야기인지부터. 기록은 바꾸지 않는다
        from app.services.chat import dish_tip, soup_tip

        if not (sym or (hit and hit[0] == "sizzle")) or "?" in t:
            return None
        if soup_tip.detect(t, other, state.get("cook_note")) if soup_tip.soup_dish(other) else \
                (dish_tip.group_of(other) and dish_tip.detect(t, other, state.get("cook_note"))):
            return None
        if dish in re.sub(r"\s", "", t):
            return _piece_question(tip, sym, f"{dish} 상담으로 돌아왔어요.") if sym else None
        pend = {"kind": KIND, "id": "which", "dish": dish, "other": other, "stage": sym, "when": C.now_stage(t), "obs": list(hit) if not sym and hit else None}
        return Out([B.text(f"**아까 {dish} 이야기인가요?** 맞다면 그 상담으로 이어갈게요."),
                    _chips([f"응, {dish} 이야기야", f"아니, {other} 이야기야"])], tip, pend, focus=False, keep_memory=True)

    cur, when = current(tip), C.now_stage(t)
    if prep_guard.NEXT_PIECE.search(t):
        return _next(tip)
    if _NOW_ONLY.search(t) and not re.search(r"정리|요약|나눠", t):        # 장별 정리는 prep_guard 가 전체 기록으로
        val = latest(cur)
        md = (f"{dish} {said(cur['n'], val)} 하셨어요." if val else
              f"{dish} 상태는 아직 말씀하신 것이 없어요.")
        if tip.get("when") == "cooking":
            md += " 마지막 말씀으로는 굽는 중이에요."
        return Out([B.text(md)], tip)
    if _DETAIL.search(t) and len(t) <= 25 and ((state.get("turns") or [{}])[-1] or {}).get("stage") == "cooking_tip":
        return _detail(tip)

    fresh = bool(tip.get("next_asked"))        # 다음 장 이야기를 한 뒤 — 이어지는 관찰은 새 장일 수 있다
    many = len(pieces(tip)) > 1
    top = max(p["n"] for p in pieces(tip))
    fix = bool(_FIX.search(t)) or (C.is_fix(t) and bool(hit or sym))      # '아니, …'만으로는 정정이 아니다
    # 이미 바삭하게 끝난 장의 이야기일 수 없다 — 표시가 없어도 그다음 장으로 본다 (2026-12-16 사용자 화면)
    #   '이어서 부칠 거야'라고 한 뒤의 말도 새 장 이야기다 (2026-12-16 사용자 PDF '장별로 나눠서 보여 줘')
    over = bool(cur["answers"].get("result") or tip.get("continuing"))
    newer = (bool(_NEW.search(t)) or over) and not fix

    if hit:
        qid, val = hit
        before = cur["answers"].get(qid)
        waiting = pq.get("kind") == "cook_q" and pq.get("id") == qid
        if n_said and n_said > top:
            return _new_piece(tip, n_said, qid, val)
        if fix or n_said:
            n = n_said or cur["n"]
            old = next((p for p in pieces(tip) if p["n"] == n), {"answers": {}})["answers"].get(qid)
            return _corrected(tip, n, qid, val) if old and old != val else None
        if newer and (fresh or before or many):
            return _new_piece(tip, top + 1, qid, val)
        if before and not waiting and (fresh or before != val):
            return _obs_question(tip, qid, val)
        if many and not before:
            return _new_piece(tip, cur["n"], qid, val)
        return None
    if _LAST.search(t) and not sym and "?" not in t:
        return _end(tip)
    if when == "done" and many and len(t) <= 24 and not sym:
        return _in_pan(tip, cur["n"], "done")
    if re.search(r"이어서\s*부|더\s*부칠|다음\s*장\S*\s*부(?:칠|쳐)", t) and "?" not in t:
        return _next(tip, going=True)
    if fix and len(t) <= 25 and not sym:
        return _ask_fix(tip, cur)
    if not _BAD.search(t) and _GOOD.search(t) and len(t) <= 25:
        n = n_said or (top + 1 if fresh or newer else cur["n"])
        tip = record(tip, n, "result", "good")
        return Out([B.text(f"잘됐네요! **{nth(n)} 장은 바삭하게 된 것**으로 적어 둘게요. 남은 반죽도 같은 방법으로 부치시면 돼요.")], tip)
    if sym and "?" not in t and not re.search(r"어떻게|방법|왜|팁|이유", t):
        if n_said and (n_said > top or many or fresh):
            return _soggy(tip, n_said, sym, when)
        if newer and (fresh or many):
            return _soggy(tip, top + 1, sym, when)
        if fresh:
            return _piece_question(tip, sym, when=when)
        if many:
            return _soggy(tip, cur["n"], sym, when)
        if sym == "undercooked":         # 속이 덜 익은 전은 첫 장이어도 여기서 — 속까지 익히라는 안내가 먼저다
            return _soggy(tip, cur["n"], sym, when or ("done" if tip.get("state") == "done" else tip.get("when")))
        return None
    if not sym and pq.get("kind") != "cook_q" and str(((state.get("turns") or [{}])[-1] or {}).get("stage") or "").startswith(("cooking_tip", "cook_", "guard_cook")):
        return _small_talk(t, tip, top, when)
    return None


def _soggy(tip: dict, n: int, sym: str, when: str | None = None) -> Out:
    tip = record(tip, n, "stages", sym)
    if when in ("cooking", "done"):
        return _in_pan(tip, n, when)
    if sym != "soggy":
        return _recorded(tip, n, sym)
    md = f"{nth(n)} 장도 눅눅했군요. **이번에는 반죽을 올렸을 때 바로 지글지글했나요, 한동안 조용했나요?**"
    return Out([B.text(md), _chips(["바로 지글지글했어", "한동안 조용했어", "잘 모르겠어"])], tip,
               {"kind": KIND, "id": "sizzle", "dish": tip["dish"], "n": n}, forget_now=True)


def _ask_fix(tip: dict, cur: dict) -> Out | None:
    a = cur["answers"]
    swap = {"sizzled": "한동안 조용했어", "quiet": "바로 지글지글했어", "thick": "물기가 모여 있었어", "wet": "가운데가 두꺼웠어",
            "from_start": "접시에 놓으면 눅눅해", "after_plating": "처음부터 눅눅했어", "wet_center": "처음부터 눅눅했어"}
    vals = [a.get("sizzle"), a.get("center_state"), *(a.get("stages") or [])[-1:]]
    vals = [v for v in vals if v in swap]
    if not vals:
        return None
    md = (f"어떤 점을 고칠까요? 지금은 {said(cur['n'], vals[0])} 적어 두었어요." if len(vals) == 1 else
          f"어떤 점을 고칠까요? {nth(cur['n'])} 장은 지금 이렇게 적어 두었어요.\n\n" + "\n".join(f"- {TAG[v]}" for v in vals))
    return Out([B.text(md), _chips(list(dict.fromkeys(swap[v] for v in vals))[:3])], tip,
               {"kind": KIND, "id": "fix", "dish": tip["dish"], "n": cur["n"],
                "qids": ["sizzle", "center_state", "center_cause"]}, keep_memory=True)


def _detail(tip: dict) -> Out:
    """'자세히 설명해 줘' — 짧은 답 제한을 풀고, 지금 상황에 맞는 요령부터 풀어서."""
    a = current(tip)["answers"]
    order = []
    if a.get("sizzle") == "quiet":
        order.append("preheat")
    if a.get("center_state") or "wet_center" in (a.get("stages") or []) or a.get("sizzle") == "sizzled":
        order.append("thin")
    if "after_plating" in (a.get("stages") or []):
        order.append("steam")
    order = list(dict.fromkeys([*order, "thin", "preheat", "steam"]))
    first, rest = order[:2], order[2:]
    val = latest(current(tip))
    lead = f"{said(current(tip)['n'], val)} 하셨으니, 먼저 볼 것부터 풀어 드릴게요.\n\n" if val and val != "good" else ""
    blocks = [B.text(lead + C.HOWTO_MD[first[0]]), B.text(C.HOWTO_MD[first[1]]),
              B.text("나머지 요령과 근거 자료도 함께 적어 두었어요.", more=C.HOWTO_MD[rest[0]] + "\n\n" + C.SOURCE, more_label="더 보기")]
    return Out(blocks, tip)
