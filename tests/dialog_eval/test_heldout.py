"""처음 보는 문장 묶음 평가 (2026-12-20 사용자 결정 2번) — tests/dialog_eval/heldout/*.yaml.

차례마다 새 대화에서 '시작 말 → 그 문장' 두 차례를 하고 잰다.
- 알아들음: 기대한 일(expect)의 처리기로 갔다
- 샘: 식품 아닌 말로 상품을 검색했다 (0 이어야 한다 — 이 시험이 막는 것은 이것뿐)
- 못 알아들음: '정확히 알아듣지 못했어요'
알아들음 비율은 숫자로 보고만 한다 (규칙을 이 문장에 맞춰 고치면 암기가 되므로 통과 기준으로 쓰지 않는다).

2026-12-20 GPT 검토(A 기본 연속 대화 — 뜻은 맞았는데 조건 정리에서 맛 취향이 빠짐): 차례마다 고를 수 있는 검사를 더했다.
  before: [말, ...]   시작 말 뒤, 이 문장 전에 할 말 (연속 대화 장면)
  keep: [want, avoid, cap, taste_first, strict]   이 문장 뒤에도 트렌드 간식 조건에 남아 있어야 하는 것 (상태 층)
  no_search: true     상품을 찾지 않아야 한다 (실행 층)
  must_search: true   상품을 찾아야 한다 (실행 층) · cap: 10000   저장된 총예산이 정확히 이것 (상태 층)
  must_not_say: [낱말, ...]   답에 있으면 안 되는 낱말 (답변 층)
  report: {...}   파일 맨 위 — 이 묶음에서 쓸 가짜 급상승 리포트 (없으면 빈 리포트)
  start 가 없는 파일은 새 대화 첫 문장부터 시작한다.
  must_say: [낱말, ...]   답에 있어야 하는 낱말 — 뜻이 전달됐는지 (답변 층)
  want: [키, ...] / avoid: [키, ...]   이 문장 뒤 저장된 맛 취향이 정확히 이것인지 (취향 층 — 키는 taste_pref.ATTRS·AVOIDS)
층마다 따로 센다: 의미(expect) · 상태(keep) · 실행(no_search) · 답변(must_say). 모두 맞아야 '전체 통과'.

실제 AI 로 재기 (맥, OpenAI 키 필요):
    HELDOUT_REAL_LLM=1 uv run pytest tests/dialog_eval/test_heldout.py -q -s
보통 시험에서는 AI 없이(규칙만) 잰다. 'oracle' 시험은 정답을 아는 가짜 AI 로 연결(검사·처리기 표)이 맞는지 본다.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from app.services.chat import meaning, search_gate
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

# HELDOUT_FILE=경로 로 AI 가 만든 평가 파일 하나만 잴 수 있다 (tests/dialog_eval/heldout/README.md)
SETS = (
    [Path(os.environ["HELDOUT_FILE"])]
    if os.environ.get("HELDOUT_FILE")
    else sorted((Path(__file__).parent / "heldout").glob("*.yaml"))
)
# 고정 회귀 장면 (개발에 쓴 문장) — 처음 보는 문장 평가와 따로 재고, 여기서는 모든 층이 맞아야 통과
REGRESSION = sorted((Path(__file__).parent / "regression").glob("*.yaml"))
STAGE = {
    "taste_first": ("trend_snack_taste",),
    "taste": ("trend_snack",),
    "budget": ("trend_snack",),
    "ready": ("trend_snack",),
    "strict": ("trend_snack_pick", "trend_snack"),
    "why": ("card_question",),
    "other": ("trend_snack_other",),
    "pick_one": ("trend_snack_pick",),
    "summary": ("trend_snack_summary",),
    "diff": ("trend_snack_diff",),
    "unsure": ("trend_snack_unsure",),
    "open": ("trend_snack_open",),  # 새 대화에서 맛으로 찾기 시작 — 조건을 되말하고 하나만 묻는다 (snack_find)
    "find": ("trend_snack",),  # 그 조건으로 상품을 찾음
    # 2026-12-21 사용자 시험 ①~⑥·기본 연속 대화 36차례 (snack_talk) — 검색 없이 답하는 말
    "keep": ("trend_snack_keep",),
    "changed": ("trend_snack_changed", "trend_snack_changed_last"),
    "evidence": ("trend_snack_evidence",),
    "form": ("trend_snack_form",),
    "sort": ("trend_snack_sort",),
    "back": ("trend_snack_back",),
    "hold": ("trend_snack_hold",),
    "stop": ("trend_snack_stop",),
    "recheck": ("trend_snack_recheck",),
    "over": ("trend_snack_over",),
    "end": ("trend_snack_end",),
    "pick_n": ("trend_snack_pick2", "trend_snack_pick3"),
    "why_list": ("trend_snack_why", "card_question"),
    "strong": ("trend_snack_strong",),
    "price_meant": ("trend_snack_price_meant",),
    "same_pack": ("trend_snack_same_pack",),
    "praise": ("small_talk_praise",),
    # 2026-12-21 식품 개념 비교 (food_compare) — '잼과 스프레드 차이점'
    "compare": ("fcmp_concept",),
    "compare_more": ("fcmp_sugar", "fcmp_sub", "fcmp_use", "fcmp_narrow", "fcmp_container", "fcmp_find"),
    "shop": ("shopping",),
    # 2026-12-21 처음 보는 문장에서 고친 것 — 검색 관심의 이유·숫자 뜻 (trend_why) · 알레르기 안내
    "allergy": ("domain_health",),
    "twhy_why": ("twhy_why",),
    "twhy_cause": ("twhy_cause",),
    "twhy_times": ("twhy_times",),
    "twhy_sum": ("twhy_sum",),
    "twhy_split": ("twhy_split",),
    "twhy_sales": ("twhy_sales",),
    "twhy_metric": ("twhy_metric",),
    # 2026-12-21 '홍화씨오일이 뜨는 이유' — 가진 숫자가 있나 · 그 숫자는 어디서 나왔나
    "twhy_num": ("twhy_num",),
    "twhy_source": ("twhy_source",),
    "why_up": ("twhy_why", "cat_why_up"),
}
MARK = {"taste": "쪽으로 봤어요", "budget": "넘는 상품은 뺐고", "ready": "조리"}


class _RealReader:
    """실제 AI 해석기 — OpenAI 로만 보낸다.

    2026-12-20: tests/conftest.py 가 CUSTOMER_LLM_PROVIDER=deepseek 를 기본으로 넣어 평가 문장이 DeepSeek 로 향했고,
    셸에 남은 예시용 키가 .env 키를 가려 모든 호출이 실패했는데도 meaning.read 가 오류를 삼켜 '규칙만'과 같은 숫자가 나왔다.
    → .env 값을 먼저 쓰고 공급자를 못박으며, 부른 수와 오류를 세어 하나라도 실패하면 측정을 무효로 한다.
    """

    def __init__(self, env: dict | None = None):
        from dotenv import dotenv_values

        from app.services.nlu.llm_client import LLMClient

        if env is None:
            env = {**os.environ, **dotenv_values(Path(__file__).resolve().parents[2] / ".env")}
        env = {**env, "CUSTOMER_LLM_PROVIDER": "openai"}
        self.client = LLMClient(
            meaning.PROMPT, provider="deepseek", env=env, timeout=meaning.TIMEOUT, task="meaning_read", thinking=False
        )
        self.client.fallback = None  # 다른 AI 로 넘어가면 무엇을 쟀는지 알 수 없다
        assert self.client.provider == "openai", f"OpenAI 로만 잰다 (지금 {self.client.provider})"
        self.calls = 0
        self.errors: list[str] = []

    def __call__(self, text: str) -> dict:
        self.calls += 1
        try:
            return self.client.chat_json(text, temperature=0)
        except Exception as e:
            self.errors.append(type(e).__name__)
            raise


def _ok(expect: str, r: dict) -> bool:
    if r["stage"] not in STAGE[expect]:
        return False
    return expect not in MARK or MARK[expect] in r["text"]


def measure(sqlite_db, monkeypatch, path: Path, reader=None) -> dict:
    if not path.exists():
        pytest.skip(
            f"평가 파일이 없어요: {path} — 다른 AI 에게 받은 YAML 을 이 이름으로 저장한 뒤 다시 실행하세요 "
            "(tests/dialog_eval/heldout/README.md 1번). HELDOUT_FILE 을 빼면 기본 평가 파일로 잽니다."
        )
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    rows = []
    for t in data["turns"]:
        w = World(sqlite_db)
        w.s.trend_snack_foods = lambda: FOODS
        if data.get("report"):
            w.s.trend_report = lambda: data["report"]
        w.s.meaning_reader = reader(t) if callable(reader) and getattr(reader, "per_turn", False) else reader
        if data.get("start"):  # 없으면 새 대화 첫 문장부터 (2026-12-20 사용자 시험 1-1)
            w.ask(data["start"])
        for b in t.get("before") or []:
            w.ask(b)
        r = w.ask(t["say"])
        conds = ((w.s._load(w.sid)[0].get("tsnack") or {}).get("conds")) or {}
        state_ok = all(conds.get(k) for k in t.get("keep") or [])
        act_ok = not (t.get("no_search") and r["queries"]) and not (t.get("must_search") and not r["queries"])
        say_ok = all(x in r["text"] for x in t.get("must_say") or []) and not any(
            x in r["text"] for x in t.get("must_not_say") or []
        )
        if "cap" in t:
            state_ok = state_ok and conds.get("cap") == t["cap"]
        # 취향 층 (2026-12-20 Grok 'gold_preferences'를 우리 식으로 — 속성·좋음/피함만, 강도는 저장하지 않으므로 보지 않음)
        taste_ok = all(set(conds.get(k) or []) == set(t[k]) for k in ("want", "avoid") if k in t)
        # 샘 = 식품 아닌 말로 찾은 결과를 손님에게 보였다 (관문이 멈추고 되물은 차례는 샘이 아니다)
        leak = r["stage"] not in ("confirm_search", "clarify_product") and any(
            search_gate.after(q) or not search_gate.known_food(q) for q in r["queries"]
        )
        rows.append(
            {
                "say": t["say"],
                "expect": t["expect"],
                "stage": r["stage"],
                "ok": _ok(t["expect"], r),
                "leak": leak,
                "unclear": r["stage"] == "follow_unclear",
                "state": state_ok,
                "act": act_ok,
                "said": say_ok,
                "taste": taste_ok,
                "all": _ok(t["expect"], r) and state_ok and act_ok and say_ok and taste_ok,
            }
        )
    n = len(rows)
    return {
        "n": n,
        "understood": sum(x["ok"] for x in rows) / n,
        "leak": sum(x["leak"] for x in rows),
        "unclear": sum(x["unclear"] for x in rows),
        "layers": {k: sum(x[k] for x in rows) for k in ("state", "taste", "act", "said", "all")},
        "rows": rows,
    }


def _write_report(name: str, m: dict) -> None:
    """HELDOUT_REPORT=경로 면 놓친 문장과 '예시 후보'를 마크다운으로 남긴다 — 사람이 확인한 것만 data/meaning_examples.yaml 에.
    평가 문장 자체는 예시로 옮기지 않는다 (옮기면 다음 평가가 암기가 된다): 같은 뜻을 다른 말로 바꿔 쓴 문장을 예시로."""
    out = os.environ.get("HELDOUT_REPORT")
    if not out:
        return
    miss = [x for x in m["rows"] if not x["ok"]]
    lines = [
        f"# 처음 보는 문장 평가 — {name}",
        "",
        f"알아들음 {m['understood']:.0%} ({round(m['understood'] * m['n'])}/{m['n']}) · 샘 {m['leak']} · 못 알아들음 {m['unclear']}",
        "",
        "## 놓친 문장",
        "| 문장 | 기대한 일 | 간 곳 |",
        "|---|---|---|",
        *[f"| {x['say']} | {x['expect']} | {x['stage']} |" for x in miss],
        "",
        "## 예시 후보 (사람이 확인한 뒤, 평가 문장이 아닌 바꿔 쓴 문장으로 data/meaning_examples.yaml 에)",
        "```yaml",
        *[f"- say: (같은 뜻, 다른 말로 — 예: {x['say'][:12]}…)\n  out: {{act: {x['expect']}}}" for x in miss],
        "```",
    ]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with Path(out).open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n\n")


def _report(name: str, m: dict) -> None:
    _write_report(name, m)
    print(
        f"\n[{name}] 알아들음 {m['understood']:.0%} ({round(m['understood'] * m['n'])}/{m['n']}) · 샘 {m['leak']} · 못 알아들음 {m['unclear']}"
    )
    ly = m.get("layers") or {}
    if ly:
        print(
            f"  층별: 상태 {ly['state']}/{m['n']} · 취향 {ly['taste']}/{m['n']} · 실행 {ly['act']}/{m['n']} · 답변 {ly['said']}/{m['n']} · 전체 통과 {ly['all']}/{m['n']}"
        )
    for x in m["rows"]:
        flags = "".join(
            c for c, k in (("상", "state"), ("취", "taste"), ("실", "act"), ("답", "said")) if not x.get(k, True)
        )
        print(
            f"  {'O' if x['ok'] else 'X'} {x['expect']:<11} {x['stage']:<18} {x['say']}"
            + (f"  (틀린 층: {flags})" if flags else "")
        )


@pytest.mark.parametrize("path", SETS, ids=[p.stem for p in SETS])
def test_heldout_rules_only(sqlite_db, monkeypatch, path):
    """규칙만 — 샘 0. 알아들음 비율은 보고만."""
    reader = _RealReader() if os.environ.get("HELDOUT_REAL_LLM") == "1" else None
    m = measure(sqlite_db, monkeypatch, path, reader)
    _report(path.stem + (" · 실제 AI" if reader else " · 규칙만"), m)
    if reader:
        print(f"  AI 호출 {reader.calls} · 오류 {len(reader.errors)} {reader.errors}")
        assert reader.calls and not reader.errors, "AI 호출이 없거나 실패했다 — 이 숫자는 '실제 AI' 측정이 아니다"
    assert m["leak"] == 0, [x for x in m["rows"] if x["leak"]]


def test_real_reader_is_openai_only(monkeypatch):
    """측정 문장은 시험 기본값(CUSTOMER_LLM_PROVIDER=deepseek)과 상관없이 OpenAI 로만 간다."""
    monkeypatch.setenv("CUSTOMER_LLM_PROVIDER", "deepseek")
    r = _RealReader({"OPENAI_API_KEY": "o", "ANTHROPIC_API_KEY": "a", "DEEPSEEK_API_KEY": "d", "DEEPSEEK_MODEL": "m"})
    assert r.client.provider == "openai" and r.client.fallback is None


class _Oracle:
    """정답(expect)을 그대로 고르는 가짜 AI — 연결(검사 → 처리기 표)만 본다."""

    per_turn = True
    WANT = {"taste": {"want": ["chewy", "sweet"], "avoid": []}}

    def __call__(self, turn):
        def ask(_payload):
            act = turn["expect"]
            out = {"act": "budget" if act == "budget" else act, "confidence": "high", "want": [], "avoid": []}
            if act == "taste":
                out |= self.WANT["taste"]
            return out

        return ask


@pytest.mark.parametrize("path", SETS, ids=[p.stem for p in SETS])
def test_heldout_oracle_wiring(sqlite_db, monkeypatch, path):
    """정답을 아는 가짜 AI 면 금액 없는 문장의 budget 같은 '검사로 버린 것' 말고는 다 알아들어야 한다."""
    m = measure(sqlite_db, monkeypatch, path, _Oracle())
    _report(path.stem + " · 가짜 AI(정답)", m)
    assert m["leak"] == 0
    assert m["understood"] >= 0.9, [x for x in m["rows"] if not x["ok"]]


@pytest.mark.parametrize("path", REGRESSION, ids=[p.stem for p in REGRESSION])
def test_regression_scenes(sqlite_db, monkeypatch, path):
    """고정 회귀 장면 — 의미·상태·실행·답변 네 층이 모두 맞아야 한다 (AI 없이 규칙만)."""
    m = measure(sqlite_db, monkeypatch, path, None)
    _report(path.stem + " · 회귀 장면", m)
    assert m["leak"] == 0
    assert m["layers"]["all"] == m["n"], [x for x in m["rows"] if not x["all"]]
