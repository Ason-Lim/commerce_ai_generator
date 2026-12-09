"""2026-12-09 사용자 PDF·GPT 검토·구글 AI 답 참고 — 요리·원산지를 말한 올리브유 질문.

'알리오 올리오에 사용하는 엑스트라 버진 올리브유', '이탈리아에서 흔히 사용하는 올리브유' 가 요리·원산지를 버리고
'올리브유'·'엑스트라버진 올리브유' 일반 검색과 같은 답이 됐다. 요리를 **재료 조건**으로 바꾼다:
  요리(오일 파스타·샐러드 등 올리브유 맛이 그대로 드러나는 것)·'현지에서 흔히' → 등급 조건 엑스트라버진 (답에서 밝힘)
  원산지(이탈리아 등) → 쿠팡 검색어에는 넣지 않고(검색 API 가 '이탈리아 올리브유'에 무관한 상품을 줬다) 상품명 표기로 짚음,
                        해외 직구 칸은 원산지 꾸밈말로 찾음('italian extra virgin olive oil')
고르는 기준 줄은 일반 정보로만 — 상품이 그렇다고 확인한 것처럼 쓰지 않는다.
"""

from __future__ import annotations

import re

_OIL = re.compile(r"올리브\s*(?:유|오일)|olive\s*oil|엑스트라\s*버진|엑스트라버진", re.IGNORECASE)
_GRADE = re.compile(r"엑스트라\s*버진|extra\s*virgin|EVOO", re.IGNORECASE)
_OTHER = re.compile(r"포마스|포머스|퓨어|정제", re.IGNORECASE)
# 올리브유 맛이 그대로 드러나는 요리. 2026-12-09 GPT 검토(봉골레): 봉골레를 알리오 올리오의 별칭으로 두지 않는다 —
#   요리 이름은 따로, 같은 묶음(오일 베이스 파스타)의 공통 기준을 함께 쓴다.
DISHES = (
    ("봉골레", r"봉골레|vongole"),
    ("알리오 올리오", r"알리오\s*(?:에\s*)?올리오|aglio\s*e?\s*olio"),
    ("오일 파스타", r"오일\s*파스타|페페론치노\s*파스타"),
    ("파스타", r"파스타|스파게티|링귀네"),
    ("샐러드", r"샐러드|드레싱|카프레제"),
    ("빵 찍어 먹기", r"빵\s*(?:에\s*)?찍어|바게트|브루스케타|발사믹"),
)
OIL_PASTA = ("봉골레", "알리오 올리오", "오일 파스타")
_RELAX = re.compile(r"상관\s*없|아무거나|아무\s*(?:올리브|거|등급)|포마스도|퓨어도|등급\s*(?:상관|무관|안\s*따)|다른\s*등급도")
ORIGINS = (("이탈리아", r"이탈리아|이태리|이탈이아|italia|italy|italian"), ("스페인", r"스페인|spain|spanish"),
           ("그리스", r"그리스|greece|greek"))
_COMMON = re.compile(r"흔히|보통|현지|많이\s*(?:쓰|사용)|주로\s*(?:쓰|사용)|정통")
_RECIPE = re.compile(r"레시피|만드는\s*(?:법|방법)|어떻게\s*만들|조리법")

ORIGIN_TITLE = {"이탈리아": r"이탈리아|이태리|ital(?:y|ia|iano|ian)", "스페인": r"스페인|spain|españa|espa[nñ]ol",
                "그리스": r"그리스|greece|greek"}
_PDO = re.compile(r"\bD\.?O\.?P\b|\bI\.?G\.?P\b|\bPDO\b|\bPGI\b", re.IGNORECASE)


def kept_grade(prev_query: str, text: str) -> bool:
    """2026-12-09 GPT 검토(봉골레): 앞서 고객이 엑스트라버진을 말했으면, 풀어 달라고 하기 전까지 그 조건을 유지한다."""
    return bool(_GRADE.search(prev_query or "")) and not _RELAX.search(text or "") and not _OTHER.search(text or "")


def detect(text: str, dish: str | None = None, kept_grade: bool = False) -> dict | None:
    """{'dish', 'dishes', 'origin', 'common', 'asked_grade', 'kept', 'query'} 또는 None (요리·원산지·'흔히'가 없으면 평소 검색).
    dish: 대화의 준비 목록 요리 (prep_plan — '올리브유 추천해 줘'만 말해도 그 요리용).
    요리 규칙의 권장은 **선호** — 고객이 엑스트라버진을 말했을 때(또는 앞서 말한 것을 유지할 때)만 등급으로 거른다(필수)."""
    t = text or ""
    if not _OIL.search(t) or _RECIPE.search(t) or _OTHER.search(t):
        return None
    found = [(m.start(), name) for name, rx in DISHES if (m := re.search(rx, t, re.IGNORECASE))]
    named = [name for _, name in sorted(found)]            # 말한 순서대로
    if any(n != "파스타" for n in named):
        named = [n for n in named if n != "파스타"]          # '봉골레 파스타' → 봉골레
    dishes = named or ([dish] if dish else [])
    origin = next((name for name, rx in ORIGINS if re.search(rx, t, re.IGNORECASE)), None)
    common = bool(_COMMON.search(t))
    asked = bool(_GRADE.search(t))
    if not (dishes or origin or common or (kept_grade and _OIL.search(t) and not asked)):
        return None
    grade = asked or kept_grade
    from app.services.commerce import brands as brands_mod

    brand = brands_mod.find(t)                 # 2026-12-09: '퓨도토 올리브유' — 말한 브랜드는 검색어에 남긴다
    query = ("엑스트라버진 올리브유" if grade else "올리브유")
    # 2026-12-09 사용자 PDF('스페인산 올리브유'): 원산지를 검색어에서 빼고 '올리브유'로 찾아 스페인산 상품(소르반 등)이 빠졌다 —
    #   쿠팡 파트너스 사이트·검색 API 모두 '스페인 올리브유'에 스페인산 상품을 준다(12-09 확인). 원산지는 검색어에 남긴다.
    if origin:
        query = f"{origin} {query}"
    return {"dish": "·".join(dishes) or None, "dishes": dishes, "origin": origin, "common": common,
            "asked_grade": grade, "kept": kept_grade and not asked, "brand": brand["name"] if brand else None,
            "query": f"{brand['name']} {query}" if brand else query}


_EVOO_FIRST = "(엑스트라버진 칸이 먼저)"


def lead(ctx: dict, tips: bool | str = True) -> str:
    """답 맨 앞 — 요리·원산지를 어떤 조건으로 바꿨는지(필수인지 권장인지) + 고를 때 볼 점(일반 정보, 대화에서 한 번만)."""
    dish, dishes, origin, asked = ctx.get("dish"), ctx.get("dishes") or [], ctx.get("origin"), ctx.get("asked_grade")
    if dish:
        what = f"{dish} 공용 올리브유" if len(dishes) > 1 else f"{dish}용 올리브유"
    elif ctx.get("common"):
        what = f"{origin or '현지'} 요리에 흔히 쓰는 올리브유"
    elif origin:                # '스페인산 올리브유' — 원산지를 물었지 요리 쓰임을 물은 게 아니다 (12-09 사용자 PDF)
        what = f"{origin}산 올리브유"
    else:
        what = "올리브유"
    why = ("올리브유 맛이 그대로 드러나는 쓰임이라 엑스트라버진을 권해요" if dish else
           "흔히 쓰는 건 엑스트라버진이에요" if ctx.get("common") else "")
    if ctx.get("kept"):
        head = f"**{what}**로 볼게요. 앞서 말씀하신 **엑스트라버진** 조건은 그대로 유지했어요."
    elif asked:
        head = f"**{what}** — 말씀하신 대로 **엑스트라버진**으로 제한해 찾았어요" + (f" ({dish}용이라는 목적은 그대로)." if dish else ".")
    else:
        head = ((f"**{what}**를 찾았어요. {why} — 권장일 뿐이라 다른 등급도 빼지 않고 **등급별 칸**으로 보여 드려요"
                 if why else f"**{what}**를 찾았어요. 등급이 섞여 있으면 **등급별 칸**으로 나눠 보여 드려요")
                + f"{_EVOO_FIRST}. 엑스트라버진만 보시려면 '엑스트라 버진으로'라고 말씀해 주세요.")
    if origin:
        obj = "을" if (ord(origin[-1]) - 0xAC00) % 28 else "를"     # 스페인을 · 이탈리아를
        head += (f" '{origin}'{obj} 검색어에 넣어 찾았고, 원산지는 상품명 표기로 짚어 드려요 "
                 "(상품명에 표기가 없는 상품도 빼지 않았어요 — 원산지는 판매처 상세·라벨에서 확인해 주세요).")
    if not tips:
        return head
    if tips == "dish":          # 일반 팁은 이미 보여 드렸고, 새로 말한 요리만의 팁 (모바일 — 같은 설명 반복 줄이기)
        if "봉골레" in dishes:
            return head + ("\n\n- 봉골레: 조개의 은은한 맛을 살리려고 쓴맛·매운맛이 강하지 않은 부드러운 맛의 엑스트라버진을 "
                           "고르기도 해요 — 맛 표현은 판매처 설명으로 확인해 주세요.")
        return head
    out = ["등급: 엑스트라버진은 가장 높은 등급이에요 — 국제올리브협회(IOC) 기준으로 산도(0.8% 이하) 같은 화학 기준과 맛·향 평가를 "
           "함께 통과해야 해요. 퓨어·포마스는 정제한 기름이 바탕이라 향이 약해요."]
    if "봉골레" in dishes:
        out.append("봉골레: 조개의 은은한 맛을 살리려고 쓴맛·매운맛이 강하지 않은 부드러운 맛의 엑스트라버진을 고르기도 해요 — "
                   "맛 표현은 판매처 설명으로 확인해 주세요.")
    if any(d in OIL_PASTA or d == "파스타" for d in dishes):
        out.append("한 병으로도 충분해요. 원하시면 볶는 데 쓰는 무난한 엑스트라버진과 다 만든 뒤 두르는 향 좋은 엑스트라버진을 "
                   "나눠 쓰기도 해요(선택).")
    elif any(d in ("샐러드", "빵 찍어 먹기") for d in dishes):
        out.append("익히지 않고 그대로 먹어 향이 잘 느껴져요 — 수확·병입 시기가 가까운(신선한) 제품일수록 향이 좋아요.")
    out.append("원산지: 여러 나라 올리브를 섞은 제품도 많아요. 산지를 원하시면 라벨의 원산지 표기(예: 100% Italiano)나 "
               "DOP·IGP(원산지 보호 인증) 표기를 확인해 보세요.")
    return head + "\n\n**고를 때 볼 점** (일반 정보)\n" + "\n".join(f"- {t}" for t in out)


def fit_lead(md: str, ctx: dict, has_evoo: bool) -> str:
    """검색 뒤 실제 결과에 맞춘다 — 국내 결과에 엑스트라버진이 없으면 '칸이 먼저'라고 하지 않는다."""
    if has_evoo or ctx.get("asked_grade"):
        return md
    return md.replace(_EVOO_FIRST, " — 다만 이번 국내 결과에는 엑스트라버진 표기 상품이 없어요(아래 해외 직구 칸에는 표기 상품이 있을 수 있어요)")


def mark_origin(ctx: dict, cards: list[dict]) -> str | None:
    """원산지를 말했으면 상품명 표기를 카드 이유 줄에 붙이고, 한 줄 안내를 돌려준다."""
    origin = (ctx or {}).get("origin")
    if not origin:
        return None
    rx = re.compile(ORIGIN_TITLE[origin], re.IGNORECASE)
    hits = 0
    for c in cards:
        title = c.get("title") or ""
        lines = []
        if rx.search(title):
            hits += 1
            lines.append(f"상품명 원산지 표기 '{origin}' (판매자 표기)")
        if _PDO.search(title):
            lines.append("상품명에 DOP·IGP 같은 원산지 인증 표기가 있어요 (판매자 표기)")
        for line in lines:
            if line not in [(w.get("text") if isinstance(w, dict) else w) for w in c.get("why") or []]:
                c["why"] = (c.get("why") or []) + [{"text": line, "basis": "mall"}]
    if not cards:
        return None
    if hits:
        return f"국내 후보 {len(cards)}개 중 상품명에 '{origin}' 원산지 표기가 있는 상품은 {hits}개예요."
    return f"국내 후보 상품명에는 '{origin}' 원산지 표기가 없어요 — 원산지는 판매처 상세·라벨에서 확인해 주세요."
