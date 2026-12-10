"""앞서 소개한 이름의 오타 (2026-12-09 GPT 검토 '강홈 사과를 추천해줘' — 앞 답에서 감홍을 소개했다).

앞 답에서 보여 준 이름(품종 등)과 자모 2개 이내로 다르고 글자 수가 같은 말이 있으면, **후보가 하나일 때만** 고쳐 찾고
고쳤다고 밝힌다. 후보가 여럿이면 고치지 않는다(묻는 편이 낫다). 브랜드 표·국립종자원 품종 목록에 있는 말은 실제 이름일 수 있어
고치지 않는다.
"""

from __future__ import annotations

import re

_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"


def jamo(word: str) -> list[str]:
    out = []
    for ch in word:
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            out += [_CHO[code // 588], _JUNG[(code % 588) // 28], _JONG[code % 28]]
        else:
            out.append(ch)
    return out


def _dist(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


# 지역 이름은 오타가 아니다 ('부산 사과' ≠ 부사) — 시도·과일 산지
_PLACES = set("""서울 부산 대구 인천 광주 대전 울산 세종 경기 강원 충북 충남 전북 전남 경북 경남 제주 청송 안동 문경 영주 밀양
얼음골 충주 봉화 예산 장수 거창 의성 포천 홍천 정선 영월 양구 철원 평창 인제 춘천 무주 제천 원주 산청 함양 김천 예천 군위 나주
상주 영천 경산 고령 성주 칠곡 영덕 울진 진안 남원 함안 하동 논산 금산 공주 청주 보은 옥천 영동 괴산 단양 음성 진천""".split())


def _real_name(word: str) -> bool:
    if word in _PLACES:
        return True
    try:                                         # 2026-12-10 지역 엔진의 시·군 이름 전체
        from app.services.region import engine

        if word in engine.place_names():
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.services.commerce import brands

        if brands.find(word):
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.services.reference import seed_varieties

        return seed_varieties.known(word) is True
    except Exception:  # noqa: BLE001
        return False


# 2026-12-10 사용자 PDF('처음 부터 눅눅해요' → '처음 부사 눅눅해요'): 조사·때·정도를 나타내는 말은 상품 이름이 아니다 — 고치지 않는다
GRAMMAR = set("""부터 까지 처음 첨에 말고 없이 정도 그냥 조금 너무 아주 다시 먼저 나중 지금 오늘 내일 어제 같이 함께 이거 그거 저거
이건 그건 이게 그게 여기 거기 뭐가 어떤 어떻게 왜요 맞아 아니 아니요 네네 좋아 싫어 처럼 보다 만큼 마다 에서 으로 한테 에게 이랑
하고 그리고 근데 그런데 그래서 아까 방금 계속 자꾸 별로 정말 진짜 완전 약간 대충 거의 전부 모두 둘다 우선 일단""".split())


def fix(text: str, names: list[str]) -> tuple[str, str] | None:
    """(틀린 말, 고친 이름) — 후보가 정확히 하나일 때만."""
    if not text or not names:
        return None
    words = {w for w in re.findall(r"[가-힣]{2,6}", text) if w not in GRAMMAR}
    hits = set()
    for w in words:
        for n in names:
            if n == w or len(n) != len(w) or n in text:
                continue
            if _dist(jamo(w), jamo(n)) <= 2 and not _real_name(w):
                hits.add((w, n))
    if len(hits) != 1 or len({n for _w, n in hits}) != 1:
        return None
    return next(iter(hits))
