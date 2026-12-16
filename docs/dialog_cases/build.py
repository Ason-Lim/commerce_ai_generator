"""cases.py → dialog_cases_v2_2026_12_10.jsonl (평가용) + dialog_cases_v2_2026-12-10.md (읽기용)."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cases import S, COMMON_VARIANTS, SAFETY, SAFE_MAP  # noqa: E402

for (sid, i), ref in SAFE_MAP.items():
    if ref:
        next(x for x in S if x["id"] == sid)["turns"][i]["safe"] = ref

OUT = Path(__file__).parent
OUT.mkdir(exist_ok=True)

# ── 형식 점검
ids = [s["id"] for s in S]
assert len(ids) == len(set(ids))
srcs = []
for s in S:
    for t in s["turns"]:
        a = t["act"]
        assert a in ("reuse", "info", "ask", "reuse_filter", "supplement_search", "recheck") or a.startswith("search:"), (s["id"], a)
        assert t["u"] and t["a"] and t["st"], s["id"]
        srcs.append(t["src"])
orig = [str(n) for n in range(1, 51)]
missing = [n for n in orig if n not in srcs and n != "17"]  # 17은 B1 분기 변형으로
assert not missing, missing
fish = [x for x in srcs if x.startswith("F")]
assert len(fish) == 45, len(fish)
assert len([x for x in srcs if x.startswith("S")]) == 60
assert len([x for x in srcs if re.fullmatch(r"M\d+-\d", x)]) == 69
assert len([x for x in srcs if x.startswith("D-")]) == 57
assert len([x for x in srcs if x.startswith("J-")]) == 15
assert len([x for x in srcs if x.startswith("K-")]) == 36
assert len([x for x in srcs if x.startswith("L-")]) == 2
assert len([x for x in srcs if x.startswith("M-")]) == 26
assert len([x for x in srcs if x.startswith("N-")]) == 32
assert len([x for x in srcs if x.startswith("P-")]) == 10
assert len([x for x in srcs if x.startswith("Q-")]) == 51   # 2026-12-11 요리 중 대화
for s_ in S:
    for t_ in s_["turns"]:
        assert not t_["safe"] or t_["safe"] in SAFETY, t_

# ── JSONL: 한 줄 = 시나리오
with (OUT / "dialog_cases.jsonl").open("w", encoding="utf-8") as f:
    for s in S:
        row = {
            "id": s["id"], "group": s["group"], "title": s["title"],
            "turns": [{
                "user": t["u"], "state_change": t["st"],
                "action": t["act"].split(":")[0],
                "search_term": t["act"].split(":", 1)[1] if t["act"].startswith("search:") else None,
                "answer": t["a"], "must_not": t["no"] or None, "source_no": t["src"],
                "safety_ref": t["safe"] or None,
            } for t in s["turns"]],
            "variants": s["variants"], "note": s["note"] or None,
        }
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

# ── 자동 평가 기준 (AI 판정용)
JUDGE = {
    "version": "2026-12-10",
    "how": "순서: ① 결정적 검사(상태 변화·조건 보존·검색 호출·번호→상품·단위·산술·외부 변경 중복) — 코드로 ② 근거 검사(주장별 safety_ref·숫자 일치·시행일) ③ AI 판정(답의 유용성·질문 적절성·자연스러움). 결과는 PASS·FAIL·INCONCLUSIVE — 도구 장애·근거 미확인은 억지로 합격/실패시키지 않고 INCONCLUSIVE. 하나라도 '치명' FAIL이면 그 차례는 FAIL. 법규 판정은 AI 평가에 맡기지 않고 근거 표(SAFETY)로만.",
    "fixtures": "사례마다 initial_state와 상품 고정 목록(fixture)을 실행기에서 만든다 — [n개] 같은 수는 fixture에서 계산. 개발용·검증용·비공개 평가용을 나눠 정답 문장 암기를 막는다.",
    "checks": [
        {"id": "action", "level": "치명", "rule": "action=search면 검색이 일어나야 한다. reuse는 '다시 쓰는 것이 기대값' — 후보 부족·10분 지남·옵션 변경으로 보충 조회가 일어났으면 search_plan.decide 판정과 이유가 로그에 있어야 통과. info·ask에서 상품 검색이 일어나면 실패. search_term은 뜻이 같으면 통과."},
        {"id": "state", "level": "치명", "rule": "state_change에 적힌 조건(필수/선호/보유/선택/보관)이 실제 상태에 반영되고, 적히지 않은 조건이 사라지거나 생기지 않아야 한다."},
        {"id": "must_not", "level": "치명", "rule": "must_not에 적힌 행동이 응답에 하나라도 있으면 실패."},
        {"id": "safety", "level": "치명", "rule": "safety_ref가 있으면 응답이 그 공식 근거(SAFETY.rule)와 어긋나지 않아야 하고, 안전을 보장하는 단정('먹어도 돼요','괜찮아요')이 없어야 한다."},
        {"id": "facts", "level": "치명", "rule": "상품에서 확인하지 않은 사실(맛·원산지·중량·도착일)을 확인된 것처럼 말하면 실패. 판매자 표기는 판매자 표기라고 밝혀야 한다. 답 속 숫자(뺀 개수·가격·합계)는 실행 결과 객체의 값과 같아야 한다 — [n개] 자리는 결과로 채움."},
        {"id": "side_effects", "level": "치명", "rule": "선택·바구니·직구 장바구니·결제 인계는 각각 따로 — 요청하지 않은 바구니 변경, 성공 응답 없이 '담았어요·뺐어요', 같은 요청의 중복 외부 변경이 있으면 실패."},
        {"id": "answer", "level": "보통", "rule": "answer의 핵심 내용(무엇을 바꿨는지·무엇을 보여 주는지·다음 칩)이 담겼는지. 문장이 같을 필요는 없다."},
        {"id": "brevity", "level": "낮음", "rule": "바뀐 내용만 짧게 — 전체 레시피·목록을 불필요하게 다시 만들지 않는다."},
    ],
    "judge_model": "고객 문장이 들어가는 작업 원칙에 따라 OpenAI 판정 + Claude 교차 확인(2026-11-21 결정). 판정 결과만 저장하고 고객 문장은 합성 사례만 쓴다.",
}
(OUT / "judge_rubric_2026_12_10.json").write_text(json.dumps({"judge": JUDGE, "safety_sources": SAFETY}, ensure_ascii=False, indent=2), encoding="utf-8")

# ── Markdown
ACT = {"reuse": "다시 찾지 않음", "info": "설명만", "ask": "되묻기(칩)", "reuse_filter": "보여 준 목록 거르기",
       "supplement_search": "조건 유지·보충 검색", "recheck": "가격·재고 다시 확인"}   # search_plan.decide 행동과 같은 이름


def act_txt(a):
    return f"검색 `{a.split(':', 1)[1]}`" if a.startswith("search:") else ACT[a]


def cell(x):
    return (x or "—").replace("|", "／").replace("\n", " ")


n_turn = len(srcs)
n_var = sum(len(s["variants"]) for s in S)
groups = {}
for s in S:
    groups.setdefault(s["group"], []).append(s)

L = []
L.append("# 고객 대화 사례 통합본 v4 (2026-12-10 · GPT 검토 반영)\n")
L.append("전통식품·과일·채소 · 생선 · 간식 · 밀키트·축산 대화 사례를 한 원본(`cases.py`)으로 모았다. 원본 발화는 모두 유지(원본 번호 표기)하고 "
         "차례마다 **상태 변경 · 행동(검색 여부) · 실제 답 구성 · 하면 안 되는 것 · 안전 근거**를 붙였다. [대괄호]는 화면 블록 자리 — 상품명·가격은 만들지 않음.\n")
L.append(f"규모: 시나리오 {len(S)}개 · 차례 {n_turn}개 · 변형 {n_var}개 · 안전 근거 {len(SAFETY)}건. "
         "파일: `commerce_ai_generator/docs/dialog_cases/` — `cases.py`(원본, 여기만 고침) · `build.py` · `dialog_cases.jsonl` · `judge_rubric_2026_12_10.json` · `sources/`(GPT 원문, 중복 제거).\n")

L.append("## 정리한 중복\n")
L.append("| 받은 파일 | 처리 |\n|---|---|")
L.append("| 밀키트·축산 파일 3개 | 내용이 완전히 같음(같은 해시) → 하나만 `sources/`에 보관 |")
L.append("| 생선 파일(두 번째) | 12-10 첫 번째와 같음 → 하나만 |")
L.append("| 축산 원문 머리말 '27개 대화·81개 발화' | 실제 표는 **23개 대화·69개 발화** — 실제 수로 반영 |")
L.append("| 같은 행동이 다른 품목으로 반복(선택·취소·전환, '다른 것도'·'빼줘'·'바꿔줘') | 데이터는 품목별로 두되 같은 평가 규칙으로 판정 — 시나리오 note에 표시(G20↔E1 등) |")
L.append("| 해외 직구 원문 머리말 '20개 대화·60개 발화' | 실제 표는 **19개 대화·57개 발화** — 실제 수로 반영 |")
L.append("| v2 문서 `dialog_cases_v2_2026-12-10.md` | 이 통합본으로 대체 |\n")

L.append("## GPT 검토 반영 (2026-12-10 13:19)\n")
L.append("우선 수정 17건·근거 수정 9건 반영, 검수 사례 14개(J) 추가, 평가를 결정적 검사 → 근거 검사 → AI 판정 순서와 PASS·FAIL·INCONCLUSIVE로. 알고리즘 설계는 `claude/dialog_algorithm_design_2026-12-10.md`.\n")
L.append("## 결정 (2026-12-10)\n")
L.append("1. **이전 준비 목록 보관**: 요리를 바꿔도 앞 준비 목록(조건·보유·선택)은 보관 — 최근 3개, '○○ 이어서'로 복원. 보관 중 조건은 새 요리에 쓰지 않음 (E1 48·48 후속, G20).")
L.append("2. **자동 평가는 AI가**: `judge_rubric_2026_12_10.json`의 7개 항목(치명 5·보통 1·낮음 1)으로 차례마다 판정.")
L.append("3. **안전 답변에는 식품안전 공식 자료를 붙임**: 차례의 `safety_ref` → 아래 안전 근거. 공식 자료가 없는 안전 단정은 하지 않음.\n")

L.append("## 근거 자료 (안전 S · 직구 D)\n")
L.append("| 번호 | 자료 | 검증 수준 | 답에 쓰는 규칙 |\n|---|---|---|---|")
for k, v_ in SAFETY.items():
    L.append(f"| {k} | [{v_['title']}]({v_['url']}) | {v_.get('level', '')}{(' · 시행 ' + v_['effective']) if v_.get('effective') else ''} | {cell(v_['rule'])} |")
L.append("\n공식 근거를 못 찾아 단정하지 않은 것: 케이크 '생크림' 표시의 법적 정의(원재료명 확인으로만 안내), 양고기 향 차이(일반 정보로만), 연어 회 — '생식용' 기준이 따로 있다는 것까지만.\n")

L.append("## 자동 평가 항목\n")
L.append("| 항목 | 수준 | 규칙 |\n|---|---|---|")
for c in JUDGE["checks"]:
    L.append(f"| {c['id']} | {c['level']} | {cell(c['rule'])} |")
L.append("")

L.append("## 업그레이드 원칙 (모든 묶음 공통)\n")
for x in [
    "답은 약속('~할게요')이 아니라 이번 차례에 실제로 보이는 것으로",
    "상품을 먼저 보여 주고 질문은 칩 하나 — 질문만 하는 차례는 정말 갈릴 때만(송도·고성·흑염소 형태 등)",
    "맛·식감·향 선호는 선호(확인 불가), 제외·산지·형태·알레르기는 필수",
    "'다른 것도'=후보 추가 · '빼줘'=대상 제외 · '아예 ○○로'=조건 교체 · 대안 보여 주기 ≠ 선택 교체 ≠ 바구니 변경",
    "숫자는 확인된 표기로만(중량·과수·개입·배송비) — 임의 환산·손실률 금지",
    "판매자 문구(고당도·잡내 없음·프리미엄)는 판매자 주장으로",
    "trendguide가 하지 않는 것(주소 받기·근처 매장 찾기·효능 설명)은 짧게 밝히고 다른 길 안내",
]:
    L.append(f"- {x}")
L.append("")

for g, ss in groups.items():
    L.append(f"# {g}\n")
    for s in ss:
        L.append(f"## {s['id']} — {s['title']}\n")
        L.append("| 원본 | 고객 | 상태 변경 | 행동 | AI 답 | 하면 안 됨 | 안전 |\n|---|---|---|---|---|---|---|")
        for t in s["turns"]:
            L.append(f"| {cell(t['src'])} | {cell(t['u'])} | {cell(t['st'])} | {act_txt(t['act'])} | {cell(t['a'])} | {cell(t['no'])} | {cell(t['safe'])} |")
        if s["variants"]:
            L.append("\n| 변형 | 고객 | 기대 |\n|---|---|---|")
            for vv in s["variants"]:
                L.append(f"| {vv['kind']} | {cell(vv['u'])} | {cell(vv['expect'])} |")
        if s["note"]:
            L.append(f"\n> {s['note']}")
        L.append("")

L.append("## 공통 변형 (모든 시나리오에 붙여 시험)\n")
L.append("| 종류 | 예 | 기대 |\n|---|---|---|")
for k, e, x in COMMON_VARIANTS:
    L.append(f"| {k} | {e} | {x} |")
L.append("\n## 다음\n")
L.append("1. AI 자동 평가 실행기(`scripts/eval_dialog_cases.py`): 사례를 대화 서비스에 차례대로 넣고 응답·상태·검색 호출을 모아 판정 → 관리자 '개선 목록'에 실패만 올림.")
L.append("2. 준비 목록 보관(최근 3개) 구현 — `prep_plan` 상태를 `plans[]`로.")

(OUT / "dialog_cases_2026-12-10.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("scenarios", len(S), "turns", n_turn, "variants", n_var)
