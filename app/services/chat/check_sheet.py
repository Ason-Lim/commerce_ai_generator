"""단체 준비의 확인표 (2026-12-22 큐레이션·선물 측정 B2B-6 · B2BCHOICE-6).

정한 것 · 가정으로 셈한 견적 · 판매처에 확인할 것 · 아직 정하지 않은 것을 나눠 적는다. 확인된 것처럼 말하지 않고, 승인·주문은 하지 않는다.
state['sheet'] = {'docs': [], 'sample', 'choose', 'no_swap', 'tax_in'} — 대화에서 말한 준비 조건. 검색·AI 호출 없음.
"""

from __future__ import annotations

import re

_ASK = re.compile(
    r"확인표|점검표|검토표|검토서|체크\s*리스트|초안만|(?:확인|체크)할\s*(?:항목|것|거|사항)\S*\s*.{0,12}(?:정리|나눠|분리|알려|적어|뽑아)|결재\s*(?:올릴|용)"
)
_SAMPLE = re.compile(r"샘플\S*\s*(?:\S+\s*){0,2}(?:승인|확인|받|보고|먼저|전)")
_CHOOSE = re.compile(r"(?:중에?서?|가운데)\s*(?:에\s*)?(?:고르게|선택하게|고를\s*수\s*있게)")
_SWAP = re.compile(r"품절\S*\s*.{0,24}(?:돌리|바꾸|대체하|보내)지\S{0,2}\s*(?:마|말)")
_PREFER = re.compile(r"(?<![A-Za-z])(?P<k>[A-Ca-c])\s*(?:안|업체|견적)?\S{0,2}\s*(?:우선|먼저)")


def note(state: dict, text: str | None) -> dict:
    """이번 말의 준비 조건을 적어 둔 state — 단체 준비 이야기가 아니면 그대로."""
    from app.services.chat import group_say

    t, c = " ".join((text or "").split()), state.get("buy_conds") or {}
    if not (group_say.live(c) or group_say._GIFT.search(t)):
        return state
    old = dict(state.get("sheet") or {})
    new = dict(old, docs=list(old.get("docs") or []))
    for name, rx in group_say.DOCS:
        m = rx.search(t)
        if not m:
            continue
        if group_say._NO_DOC.match(t[m.end() :]):
            new["docs"] = [d for d in new["docs"] if d != name]
        elif name not in new["docs"] and not group_say.supposed(text, c):
            new["docs"].append(name)
    if _SAMPLE.search(t):
        new["sample"] = True
    if _CHOOSE.search(t):
        new["choose"] = True
    if _SWAP.search(t):
        new["no_swap"] = True
    if re.search(r"(?:총액|예산|총\s*집행)\S*\s*(?:은|는)?\s*(?:세금|부가세)\s*(?:까지\s*)?포함", t):
        new["tax_in"] = True
    if (m := _PREFER.search(t)) and m["k"].upper() in ((state.get("quotes") or {}).get("by") or {}):
        new["prefer"] = m["k"].upper()
    return dict(state, sheet=new) if new != dict(old, docs=list(old.get("docs") or [])) else state


def asked(text: str | None) -> bool:
    return bool(_ASK.search(" ".join((text or "").split())))


def md(state: dict, text: str = "", name: str | None = None) -> str:
    from app.services.chat import group_say, quote
    from app.services.chat.talk_gate import josa

    c, s, qs = state.get("buy_conds") or {}, state.get("sheet") or {}, state.get("quotes") or {}
    docs, chosen = s.get("docs") or [], state.get("chosen") or {}
    done = group_say.summary(c)
    if s.get("tax_in"):
        done.append("전체 예산은 세금 포함")
    if chosen.get("title"):
        done.append(f"골라 둔 상품: {chosen['title']}")
    out = [f"**{name + ' ' if name else ''}확인표 (초안)**", "**정한 것**\n" + _li(done or ["아직 적은 조건이 없어요"])]
    rows, n = [], group_say.count(c)
    for k, q in sorted((qs.get("by") or {}).items()):
        total = quote.total_of(q, c)
        if total is None:
            continue
        say = f"{'견적 ' + k if k != quote.ONE else '말씀하신 값'}: 합계 {total:,}원"
        if q.get("n") and not q.get("shelf") and (not n or n[0] != q["n"]):
            say += f" ({q['n']}{q.get('unit') or '개'} 기준)"
        if gap := quote.against(total, q.get("cap") or quote.cap_of(c), c):
            say += f". {re.sub(r'[*]', '', gap)}"
        if s.get("prefer") == k:
            say += " **먼저 검토**"
        rows.append(say)
    if rows:
        out.append("**가정으로 셈한 견적** (받은 견적이 아니에요)\n" + _li(rows))
    maybe = "" if n else _said(qs)
    ask = [
        f"{n[0]}{'개' if n[1] == '명' else n[1]}를 살 수 있는지"
        if n and n[1] != "곳"
        else f"{maybe}{josa(maybe, '을', '를')} 살 수 있는지 (수량은 확정 전)"
        if maybe
        else "필요한 수량을 살 수 있는지"
    ]
    ask += ["실제 상품값과 배송비", f"{c['deadline']}까지 받을 수 있는지" if c.get("deadline") else "받는 날"]
    places = int(c.get("places") or 0)
    if places >= 2 or "여러 주소로 나눠 보내기" in docs:
        ask.append(
            f"{places}곳으로 나눠 보내 주는지와 곳마다 드는 배송비"
            if places >= 2
            else "여러 주소로 나눠 보내 주는지와 곳마다 드는 배송비"
        )
    for d, line in (
        ("세금계산서", "세금계산서를 발행해 주는지"),
        ("거래명세서", "거래명세서를 발행해 주는지"),
        ("법인카드 영수증", "법인카드로 결제되고 영수증이 나오는지"),
        ("띠지·로고", "로고 띠지를 할 수 있는지와 그 값"),
    ):
        if d in docs:
            ask.append(line)
    if s.get("sample"):
        ask.append("샘플을 먼저 받아 볼 수 있는지")
    if s.get("choose") or qs.get("box"):
        ask.append("종류를 섞어 살 수 있는지와 종류별 최소 수량")
    if c.get("room_temp"):
        ask.append("포장에 적힌 보관 방법이 실온인지")
    if c.get("gift_wrap") or c.get("indiv"):
        ask.append("하나씩 따로 포장되는지")
    out.append("**판매처에 확인할 것** (아직 확인된 것은 없어요)\n" + _li(ask))
    miss = []
    if not n:
        miss.append(f"수량: 견적에서 말씀하신 {maybe} (확정 전)" if maybe else "인원이나 수량")
    if not c.get("budget") and not c.get("set_cap"):
        miss.append("예산")
    elif c.get("budget_total") and not c.get("with_ship"):
        miss.append("전체 예산에 배송비를 넣을지")
    if not state.get("group_names") and not chosen.get("title") and not (state.get("followup") or {}).get("query"):
        miss.append("식품 종류")
    if not c.get("deadline"):
        miss.append("받아야 하는 날")
    if s.get("choose"):
        miss.append("종류마다 몇 분이 고르실지")
    if c.get("maybe"):
        miss.append(f"더 오실 수 있는 {c['maybe']}명")
    if miss:
        out.append("**아직 정하지 않은 것**\n" + _li(miss))
    rule = ["승인: 아직 안 됨", "주문: 하지 않음"]
    if s.get("sample"):
        rule.append("샘플을 승인하시기 전에는 대량 주문하지 않기")
    if s.get("no_swap"):
        rule.append("품절되면 다른 종류로 바꾸지 않고, 고른 분께 다시 묻기")
    out.append("**승인과 주문**\n" + _li(rule))
    if re.search(r"주소|명단|연락처", text):
        out.append("받는 분 주소나 명단은 여기에 적지 않으셔도 돼요.")
    return "\n\n".join(out)


def _said(qs: dict) -> str:
    """견적에서 말한 수량 — '50개' · '50개나 100개'. 정한 수량이 아니다."""
    got = {}
    for q in (qs.get("by") or {}).values():
        if not q.get("shelf"):  # 고른 상품 하나의 셈은 손님이 말한 수량이 아니다
            for x in q.get("ns") or ([q["n"]] if q.get("n") else []):
                got[f"{x}{q.get('unit') or '개'}"] = x
    return " 또는 ".join(sorted(got, key=got.get))


def _li(rows: list[str]) -> str:
    return "\n".join(f"- {x}" for x in rows)
