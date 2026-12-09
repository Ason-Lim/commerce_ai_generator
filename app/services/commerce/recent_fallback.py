"""최근 본 상품의 이동 주소가 사라졌을 때 갈 곳 (2026-12-09 사용자 요청).

'최근 본 상품'은 브라우저에 7일 남지만, 대화 카드 주소(/go/{세션}/k/{키})는 그 대화의 최근 검색 5번,
'이번 주 주목' 주소(/home/hgo/{키})는 서버 메모리 10분만 상품을 기억한다. 그 뒤에 누르면 홈('/')으로 돌아와
손님에게는 '눌렀는데 첫 페이지로 돌아온다'로 보였다.

최근 본 상품 링크는 브라우저에 있는 상품명을 ``?t=`` 로 붙여 보내고, 서버가 상품을 못 찾으면 그 이름으로
쿠팡 검색 화면에 보낸다. 상품명은 이동 주소를 만드는 데만 쓰고 저장·기록하지 않는다(쿠팡 약관 제5조 ③).
"""

from __future__ import annotations

import re
from urllib.parse import quote

MAX_LEN = 60
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def search_url(title: str | None) -> str | None:
    """상품명 → 쿠팡 검색 주소. 쓸 이름이 없으면 None."""
    t = _CTRL.sub(" ", title or "")
    t = re.sub(r"\s+", " ", t).strip()[:MAX_LEN].strip()
    if not t:
        return None
    return "https://www.coupang.com/np/search?q=" + quote(t)


__all__ = ["search_url", "MAX_LEN"]
