"""검색 전 문 — '식품 이름이 없는 말'은 찾지 않는다 (2026-12-19, GPT 구조 제안 '해석하지 못한 문장을 검색어로 보내는 기본 경로를 없앤다').

시험 PDF 7~12에서 되풀이된 공통 원인: '사고'·'비슷한 것'·'방금'·'살지'·'처음'·'정한'·'총 .'·'다른'·'재료 목록'·
'마음에 드는 게 없네'가 검색어가 됐다. 낱말마다 막던 목록(service._TIME_WORDS·_TALK_WORDS, dish_ctx.FUNCTION_WORDS)을
한 곳에서 같이 보고, 거기에 '꾸밈·동사 꼴' 판단과 '문장부호뿐인 검색어'를 더한다.

- before(text): 검색(쿠팡 호출) **전에** — 문장의 낱말이 모두 기능어·꾸밈말이면 찾지 않는다.
- after(query): 검색어를 뽑은 뒤 — 검색어가 기능어·꾸밈말뿐이면 보여 주지 않는다.
식품 이름표(키워드 태그 표)에 있는 말은 끝 모양이 동사 같아도 식품으로 본다 ('가지'·'누룽지'). AI 호출 없음.
"""

from __future__ import annotations

import re

# 대화를 잇거나 상태·행동을 말하는 낱말 (시험 PDF 7~12에서 검색어가 된 말 포함)
META = {
    "사고",
    "살지",
    "살까",
    "사도",
    "살게",
    "살래",
    "사려고",
    "정한",
    "정해진",
    "정한것",
    "말한",
    "얘기한",
    "고른",
    "총",
    "전체",
    "합쳐서",
    "모두",
    "비슷한",
    "비슷한것",
    "다른",
    "다른거",
    "나머지",
    "소량",
    "조금",
    "조금만",
    "대량",
    "재료",
    "목록",
    "리스트",
    "재료목록",
    "마음",
    "마음에",
    "드는",
    "게",
    "없네",
    "없어",
    "별로",
    "별로네",
    "별로야",
    "별로다",
    "다",
    "그만",
    "취소",
    "비교",
    "비교해",
    "정리",
    "정리해",
    "요약",
    "추천",
    "추천한",
    "추천해",
    "보여",
    "보여줘",
    "알려",
    "알려줘",
    "찾아",
    "찾아줘",
    "것",
    "거",
    "걸",
    "건",
    "하나",
    "하나만",
    "둘",
    "두",
    "개",
    "중",
    "중에",
    "둘중",
    "왜",
    "덜",
    "더",
    "제일",
    "가장",
    "처음",
    "먼저",
    "방금",
    "아까",
    "다시",
    "그냥",
    "일단",
    "참고",
    "후보",
    "참고후보",
    "맞는",
    "조건",
    "따로",
    "같은",
    "오늘은",
    "이제",
    "그런데",
    "근데",
    "대신",
    "그럼",
    "그러면",
    "아니",
    "네",
    "응",
    "좋아",
    "괜찮아",
    "돼",
    "할게",
    "할래",
    "맛볼",
    "맛보기",
    "맛만",
    "먹을",
    "먹는",
    "드실",
    "줄",
    "부담",
    "부담돼",
    "넉넉해도",
    "많아도",
    "줘",
    "주세요",
    "해",
    "해줘",
    "예산",
    "판단",
    "설명",
    "수",
    "있게",
    "내가",
    "제가",
    "먹는데",
    "양",
    "많으면",
    "적으면",
    "이",
    "그",
    "저",
    "안",
    "못",
    "검색",
    "말고",
    "빼고",
    "원",
    "만원",
    "천원",
    "돼요",
    "있어요",
    "필요해",
    "필요",
    "어때",
    "뭐야",
    "뭐지",
}
_JOSA = re.compile(r"(?:으로|로|은|는|이|가|을|를|도|만|부터|까지|에서|에|랑|이랑|하고|과|와|의|요)$")
# 꾸밈·동사 꼴 ('정한'·'마음에 드는'·'괜찮은'·'싶은') — 식품 이름표에 없을 때만
_VERBISH = re.compile(
    r"(?:한|던|된|할|싶은|드는|없는|있는|맞는|좋은|괜찮은|같은|싶어|없네|있네|했어|할게|할래|해줘|해\s*줘)$"
)


def _food(word: str) -> bool:
    from app.services.trends import tags as tagmod

    try:
        return any(t.matches(word) for t in tagmod.load())
    except Exception:  # noqa: BLE001 — 표를 못 읽으면 식품일 수도 있다고 본다
        return True


def _meta_word(w: str) -> bool:
    from app.services.chat import dish_ctx
    from app.services.chat import service as svc  # 예전 목록(때·지시·상담 말)도 함께 본다

    # 붙여 쓴 요청 '사과추천해줘' → '사과'로 본다
    stem = re.sub(r"(?:추천|찾아|보여|알려|골라)(?:해)?(?:줘|주세요|줄래)?$", "", w)
    if stem and stem != w:
        return _meta_word(stem)
    base = _JOSA.sub("", w) or w
    known = META | dish_ctx.FUNCTION_WORDS | svc._TIME_WORDS | svc._TALK_WORDS
    if w in known or base in known:
        return True
    if re.fullmatch(r"\d+(?:\.\d+)?\s*(?:%|명|개|원|만원|인분)?", base):
        return True
    if (
        re.fullmatch(r"(?:[일이삼사오육칠팔구]?[십백천만])+원?", w)
        or re.sub(r"(?:해|해줘|해요|해서|하고)$", "", w) in known
    ):  # '사만'·'이만'·'삼천'
        return True
    return bool(_VERBISH.search(w)) and not _food(base)


def _words(s: str) -> list[str]:
    return [w.strip(".") for w in re.findall(r"[가-힣A-Za-z0-9.%]+", s or "") if w.strip(".")]


def after(query: str | None) -> bool:
    """검색어가 식품 이름 없이 기능어·꾸밈말·문장부호뿐인가 ('총 .'·'정한'·'다른'·'재료 목록')."""
    q = (query or "").strip()
    if not q:
        return False
    words = _words(q)
    return not words or all(_meta_word(w) for w in words)


def before(text: str | None) -> bool:
    """문장 전체가 기능어·꾸밈말뿐이라 찾을 식품이 없는가 — 쿠팡을 부르기 전에 본다.
    ('그럼 다른 하나로 할게'·'마음에 드는 게 없네' → True, '과자 추천해 줘'·'가지 볶음' → False)"""
    words = _words(text)
    return bool(words) and len(words) <= 12 and all(_meta_word(w) for w in words)
