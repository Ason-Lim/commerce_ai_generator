"""MA-2026-034 Phase 4 I0-A persistence test safety foundation.

This pytest bootstrap installs a non-networking SQLAlchemy engine factory before
application test-target modules are imported.  The returned engine is deliberately
incapable of opening a real database connection.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import sqlalchemy
import sqlalchemy.engine
import sqlalchemy.engine.create


_DENIAL_MESSAGE = (
    "MA-2026-034 I0-A denied real persistence resource access during non-integration tests"
)


@dataclass(frozen=True)
class _DeniedPersistenceEngine:
    """Inert engine-shaped sentinel that cannot acquire a real resource."""

    url: Any = None

    def connect(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(_DENIAL_MESSAGE)

    def begin(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(_DENIAL_MESSAGE)

    def raw_connection(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(_DENIAL_MESSAGE)

    def dispose(self, *args: Any, **kwargs: Any) -> None:
        return None


def _denied_create_engine(url: Any, *args: Any, **kwargs: Any) -> _DeniedPersistenceEngine:
    """Return an inert sentinel instead of constructing a real SQLAlchemy engine."""

    return _DeniedPersistenceEngine(url=url)


# Install before application test-target imports during pytest collection.
sqlalchemy.create_engine = _denied_create_engine
sqlalchemy.engine.create_engine = _denied_create_engine
sqlalchemy.engine.create.create_engine = _denied_create_engine


# 2026-11-11: AI 결과 저장소(app/services/ai/cache.py)는 테스트마다 임시 파일 — 실제 data/ai_cache 를 건드리지 않는다
import pytest as _pytest  # noqa: E402


@_pytest.fixture(autouse=True)
def _isolated_ai_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_CACHE_DB", str(tmp_path / "ai_cache.sqlite3"))
    monkeypatch.setenv("COUPANG_LINK_LIVE", "0")  # 2026-12-19: 대화 답에서 쿠팡 랭킹을 실제로 부르지 않는다 (시험은 스스로 넣는다)
    monkeypatch.delenv("AI_CROSS_CHECK", raising=False)
    monkeypatch.setenv("B2B_PROPOSAL_AI", "0")      # 2026-11-12: 제안서 AI 본문(Claude·GPT 실제 호출)은 테스트에서 끈다
    monkeypatch.setenv("BLOG_SERP", "0")            # 2026-11-20: 블로그 초안의 네이버 검색(세부 질문·제목 유사도)은 테스트에서 끈다


# 2026-11-16: 테스트 대화가 실수 신호(var/signals)를 쌓지 않게 — 신호 테스트는 스스로 켠다
import os as _os  # noqa: E402

_os.environ.setdefault("MISS_SIGNALS", "off")
# 2026-12-21: 시험이 운영 기록에 섞였다 — 문의 티켓·노출 중지 상품·주간 검수 문장(var/cs), 쇼핑커넥트 발급 요청(data/affiliate),
#   답변 평가(var/chat). 모으는 때부터(모듈 단위 fixture·화면 시험 서버 포함) 임시 폴더를 쓰고, 맥 알림도 울리지 않게 한다.
#   .env 는 이미 있는 값을 덮지 않으므로 여기서 먼저 정한다. 시험마다 새 폴더는 아래 _isolated_records.
import atexit as _atexit  # noqa: E402
import shutil as _shutil  # noqa: E402
import tempfile as _tempfile  # noqa: E402

_RECORDS = _tempfile.mkdtemp(prefix="cag_test_records_")
_atexit.register(_shutil.rmtree, _RECORDS, ignore_errors=True)
_os.environ["MISS_SIGNALS_DIR"] = _os.path.join(_RECORDS, "signals")     # 2027-01-02: 시험이 실제 신호 파일을 덮어썼다
_os.environ["CS_DIR"] = _os.path.join(_RECORDS, "cs")
_os.environ["OPERATOR_NOTIFY"] = "off"
_os.environ["CHAT_FEEDBACK_DB"] = _os.path.join(_RECORDS, "answer_feedback.sqlite3")
_os.environ["SC_DB_PATH"] = _os.path.join(_RECORDS, "shopping_connect.sqlite3")
_os.environ["SC_REQUEST_QUEUE"] = "0"


@_pytest.fixture(autouse=True)
def _isolated_records(monkeypatch, tmp_path):
    monkeypatch.setenv("CS_DIR", str(tmp_path / "cs"))
    monkeypatch.setenv("MISS_SIGNALS_DIR", str(tmp_path / "signals_records"))
    monkeypatch.setenv("CHAT_FEEDBACK_DB", str(tmp_path / "answer_feedback.sqlite3"))


# 2026-11-24: 클릭·구매 측정 기록(var/measure)도 같은 이유로 끔 — 측정 테스트는 스스로 켠다
_os.environ.setdefault("MEASURE", "off")


# 2026-11-16 (2단계): 트렌드 글 저장소도 테스트마다 임시 폴더 — 실제 var/trends/posts 의 게시 글이 대화 테스트에 섞이지 않게
@_pytest.fixture(autouse=True)
def _isolated_trend_posts(monkeypatch, tmp_path):
    monkeypatch.setenv("TREND_POSTS_DIR", str(tmp_path / "trend_posts"))


# 2026-11-21: 고객 문장 작업의 OpenAI 전환(llm_client.customer_route)은 .env 키가 있는 맥에서 기존 테스트의 공급자를 바꾼다 —
# 기존 테스트는 예전 공급자 그대로 두고, 전환 자체는 tests/services/nlu/test_customer_route.py 가 env 를 넘겨 시험한다.
_os.environ.setdefault("CUSTOMER_LLM_PROVIDER", "deepseek")
# 2026-11-21: 테스트 대화가 로컬 모델 학습 데이터셋(var/dataset)을 쌓지 않게 — 데이터셋 테스트는 스스로 켠다
_os.environ.setdefault("DATASET_CAPTURE", "0")
_os.environ.setdefault("COUPANG_GAPS", "off")      # 2026-11-22: 테스트가 var/commerce 에 쿠팡 빈칸 기록을 남기지 않게
_os.environ.setdefault("COUPANG_SEARCH_LINK", "off")
_os.environ.setdefault("COUPANG_MORE_ON_FEW", "off")   # 2026-11-22: 기존 테스트의 쿠팡 호출 수·화면이 그대로이게   # 2026-11-22: 테스트가 딥링크 API·링크 저장소를 건드리지 않게
_os.environ.setdefault("TREND_WRITER", "off")       # 2026-12-07: 트렌드 글 초안 테스트가 실제 글쓰기 AI(Claude)를 부르지 않게


@_pytest.fixture(autouse=True)
def _plan_shadow_in_tmp(monkeypatch, tmp_path):
    """2026-12-09 준비 목록 3단계: 두 경로 비교 기록(data/plan_shadow.jsonl)은 시험마다 임시 폴더에."""
    from app.services.chat import plan_shadow

    monkeypatch.setattr(plan_shadow, "PATH", tmp_path / "plan_shadow.jsonl")


# 2026-12-17: 미리 받아 둔 식약처 영양 자료(var/nutrition)는 맥에만 있다 — 시험 결과가 컴퓨터마다 달라지지 않게 자료 없음이 기본
@_pytest.fixture(autouse=True)
def _no_local_nutrition(monkeypatch, tmp_path):
    from app.services.commerce import nutrition

    monkeypatch.setattr(nutrition, "PATH", tmp_path / "no_nutrition.csv")
    from app.services.commerce import ingredients   # 2026-12-18: 원재료 자료(var/nutrition/ingredients.csv)도 맥에만

    monkeypatch.setattr(ingredients, "PATH", tmp_path / "no_ingredients.csv")
    monkeypatch.setattr(ingredients, "QR_PATH", tmp_path / "no_foodqr.csv")
    from app.services.commerce import pack_label    # 2026-12-30: 포장지 표기 정보도 맥에만

    monkeypatch.setattr(pack_label, "PATH", tmp_path / "no_haccp_label.csv")
    from app.services.commerce import haccp, recalls     # 2026-12-23: 회수 목록도 맥에만, 인증 조회는 시험이 켠다

    monkeypatch.setattr(recalls, "PATH", tmp_path / "no_recalls.csv")
    monkeypatch.setattr(haccp, "KEY_ENVS", ())
    haccp._CACHE.clear()
