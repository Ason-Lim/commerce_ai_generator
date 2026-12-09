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
# 올리브유 맛이 그대로 드러나는 요리 — 엑스트라버진을 기준으로 찾는다
DISHES = (
    ("알리오 올리오", r"알리오\s*(?:에\s*)?올리오|aglio\s*e?\s*olio|오일\s*파스타|봉골레"),
    ("파스타", r"파스타|스파게티|링귀네"),
    ("샐러드", r"샐러드|드레싱|카프레제"),
    ("빵 찍어 먹기", r"빵\s*(?:에\s*)?찍어|바게트|브루스케타|발사믹"),
)
ORIGINS = (("이탈리아", r"이탈리아|이태리|이탈이아|italia|italy|italian"), ("스페인", r"스페인|spain|spanish"),
           ("그리스", r"그리스|greece|greek"))
_COMMON = re.compile(r"흔히|보통|현지|많이\s*(?:쓰|사용)|주로\s*(?:쓰|사용)|정통")
_RECIPE = re.compile(r"레시피|만드는\s*(?:법|방법)|어떻게\s*만들|조리법")

ORIGIN_TITLE = {"이탈리아": r"이탈리아|이태리|ital(?:y|ia|iano|ian)", "스페인": r"스페인|spain|españa|espa[nñ]ol",
                "그리스": r"그리스|greece|greek"}
_PDO = re.compile(r"\bD\.?O\.?P\b|\bI\.?G\.?P\b|\bPDO\b|\bPGI\b", re.IGNORECASE)


def detect(text: str, dish: str | None = None) -> dict | None:
    """{'dish', 'origin', 'common', 'asked_grade', 'query'} 또는 None (요리·원산지·'흔히'가 없으면 평소 검색).
    dish: 대화의 준비 목록 요리 (2026-12-09 prep_plan — '올리브유 추천해 줘'만 말해도 알리오 올리오용).
    2026-12-09 GPT 검토(설계안): 요리 규칙의 권장은 **선호** — 고객이 엑스트라버진을 말했을 때만 등급으로 거른다(필수).
    말하지 않았으면 '올리브유'로 찾고 등급별 칸(엑스트라버진 칸 먼저)으로 보여 준다."""
    t = text or ""
    if not (_OIL.search(t) or dish) or _RECIPE.search(t) or _OTHER.search(t):
        return None
    if not _OIL.search(t) and dish:
        return None                                  # 준비 목록 요리여도 올리브유 질문일 때만
    dish = dish or next((name for name, rx in DISHES if re.search(rx, t, re.IGNORECASE)), None)
    origin = next((name for name, rx in ORIGINS if re.search(rx, t, re.IGNORECASE)), None)
    common = bool(_COMMON.search(t))
    if not (dish or origin or common):
        return None
    asked = bool(_GRADE.search(t))
    return {"dish": dish, "origin": origin, "common": common, "asked_grade": asked,
            "query": "엑스트라버진 올리브유" if asked else "올리브유"}


def lead(ctx: dict) -> str:
    """답 맨 앞 — 요리·원산지를 어떤 조건으로 바꿨는지(필수인지 권장인지) + 고를 때 볼 점(일반 정보)."""
    dish, origin, asked = ctx.get("dish"), ctx.get("origin"), ctx.get("asked_grade")
    what = f"{dish}용 올리브유" if dish else f"{origin or '현지'} 요리에 흔히 쓰는 올리브유"
    why = ("올리브유 맛이 그대로 드러나는 쓰임이라 엑스트라버진을 권해요" if dish
           else "흔히 쓰는 건 엑스트라버진이에요")
    if asked:
        head = f"**{what}** — 말씀하신 대로 **엑스트라버진**으로 제한해 찾았어요" + (f" ({dish}용이라는 목적은 그대로)." if dish else ".")
    else:
        head = (f"**{what}**를 찾았어요. {why} — 권장일 뿐이라 다른 등급도 빼지 않고 **등급별 칸**으로 보여 드려요"
                "(엑스트라버진 칸이 먼저). 엑스트라버진만 보시려면 '엑스트라 버진으로'라고 말씀해 주세요.")
    if origin:
        head += f" '{origin}' 원산지는 상품명 표기로만 짚어 드려요 (검색 결과를 원산지로 거르지는 않았어요)."
    tips = ["등급: 엑스트라버진은 국제올리브협회(IOC) 기준 산도 0.8% 이하인 가장 높은 등급이에요. 퓨어·포마스는 정제한 기름이 "
            "바탕이라 향이 약해요."]
    if dish in ("알리오 올리오", "파스타"):
        tips.append("조리용·마무리용: 마늘을 약불에 볶을 때는 무난한 엑스트라버진을 넉넉히, 다 만든 뒤 접시에 두르는 마무리용은 "
                    "향이 진한 냉압착 제품을 따로 쓰기도 해요.")
    elif dish in ("샐러드", "빵 찍어 먹기"):
        tips.append("익히지 않고 그대로 먹어 향이 잘 느껴져요 — 수확·병입 시기가 가까운(신선한) 제품일수록 향이 좋아요.")
    tips.append("원산지: 여러 나라 올리브를 섞은 제품도 많아요. 산지를 원하시면 라벨의 원산지 표기(예: 100% Italiano)나 "
                "DOP·IGP(원산지 보호 인증) 표기를 확인해 보세요.")
    return head + "\n\n**고를 때 볼 점** (일반 정보)\n" + "\n".join(f"- {t}" for t in tips)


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
