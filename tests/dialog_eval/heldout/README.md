# 처음 보는 문장 평가 — AI 로 시험하기 (2026-12-20)

지인 시험(맥 미니 도착 뒤) 전까지는 **다른 AI(GPT·Grok·Gemini)가 쓴 문장**으로 시험한다.
고객 대화를 모으지 않고도 '처음 듣는 말투'를 얼마나 알아듣는지 숫자로 잴 수 있다.

## 1. 다른 AI 에게 평가 문장 받기

아래 글을 GPT·Grok·Gemini 에 그대로 붙여 넣는다. 받은 YAML 을 `tests/dialog_eval/heldout/ai_<날짜>_<AI이름>.yaml` 로 저장한다.

```
한국 식품 추천 챗봇을 시험할 문장을 만들어 줘. 손님은 방금 '요즘 뜨는 간식' 목록(슈톨렌·크리스마스과자세트·머랭롤 같은)을 봤다.
아래 일(expect)마다 3문장씩, 실제 사람이 카톡에 쓰듯 다양한 말투(반말·존댓말·줄임말·오타 조금·사투리 조금)로.
같은 낱말을 되풀이하지 말고, 식품 이름은 넣지 마. YAML 만 출력해.

일 목록:
- taste_first: 인기·유행보다 내 입맛대로 골라 달라
- taste: 좋아하거나 싫은 맛·식감 (달콤·쫀득·바삭·고소·매콤 / 느끼함·너무 단 것·매운 것)
- budget: 금액 상한 (배송비 포함 등, 숫자나 '만오천 원' 같은 한글 숫자)
- strict: 맞는 게 없으면 억지로 고르지 말고 없다고 해 달라
- why: 왜 이걸 골랐는지
- other: 전혀 다른 종류·느낌으로 보고 싶다
- pick_one: 하나만 골라 달라
- ready: 조리 없이 바로 먹을 수 있는 것
- summary: 지금까지 말한 조건을 정리해 달라 (before 로 조건을 먼저 말한 장면에서)
- diff: 아까 목록과 지금 목록이 뭐가 다르냐 (before 로 목록을 한 번 바꾼 장면에서)
- unsure: 지금 후보 중 아직 확인 안 된 게 뭐냐

taste 문장에는 정답 취향도 적어 줘: want(좋아함)·avoid(피함), 키는 아래만.
  want: sweet(달콤) chewy(쫀득) crispy(바삭) savory(고소) spicy(매콤)
  avoid: greasy(느끼함) too_sweet(너무 단 것) spicy(매운 것)
'너무'·'조금' 같은 강도는 적지 마 (이 시스템은 강도를 저장하지 않는다).

형식:
start: 요즘 뜨는 간식 뭐 있어?
turns:
  - say: "문장"
    expect: 일이름
    want: [sweet]        # taste 일 때만
    avoid: [greasy]      # taste 일 때만
```

## 2. 재기 (맥)

```
# 규칙만 (AI 해석 없이)
HELDOUT_FILE=tests/dialog_eval/heldout/ai_1220_gpt.yaml HELDOUT_REPORT=var/ai_test/report_1220.md \
  uv run pytest tests/dialog_eval/test_heldout.py -q -s -k rules_only

# 실제 AI 해석까지 (OpenAI 키 필요)
HELDOUT_REAL_LLM=1 HELDOUT_FILE=tests/dialog_eval/heldout/ai_1220_gpt.yaml HELDOUT_REPORT=var/ai_test/report_1220.md \
  uv run pytest tests/dialog_eval/test_heldout.py -q -s -k rules_only
```

실제 AI 측정은 **OpenAI 로만** 보냅니다 (`.env` 의 `OPENAI_API_KEY` — 셸에 남은 같은 이름의 값보다 먼저 씁니다).
`AI 호출 N · 오류 N` 줄을 꼭 봅니다. 호출이 0이거나 오류가 있으면 시험이 실패합니다 — 그 숫자는 '규칙만'과 같아서 AI 실력이 아닙니다.

보고서(`var/ai_test/report_*.md`)에 알아들음 비율, 샘(식품 아닌 말로 검색해 보인 것), 놓친 문장, 예시 후보가 남는다.
`var/` 는 커밋하지 않는다.

## 3. 나아지게 하기 (사람이 확인하는 학습)

1. 놓친 문장을 보고, **AI 가 일은 맞게 골랐는데 검사에서 버렸는지**(예: 부정 말 목록에 없는 '질색') 아니면 **일을 잘못 골랐는지** 나눈다.
2. 검사 문제 → 규칙(meaning._NEG 등)을 고친다.
3. 일을 잘못 고름 → 같은 뜻을 **다른 말로 바꿔 쓴** 문장을 `data/meaning_examples.yaml` 에 더한다.
   평가 문장을 그대로 옮기지 않는다 (옮기면 다음 평가가 암기가 된다 — 시험 `test_examples_never_copy_heldout` 이 막는다).
4. 다음 날 다른 AI 가 쓴 새 파일로 다시 잰다. 같은 파일로 다시 재면 숫자가 부풀려진다.

예시가 100개를 넘으면 meaning.py 가 '비슷한 예시 고르기'를 함께 쓴다 (그 전에는 일마다 고정 예시 하나).
그때 비슷함을 재는 방법(지금의 글자 두 개 묶음 vs 임베딩 `text-embedding-3-small`)은 **같은 평가 묶음으로 정확도·지연·비용을 비교한 뒤** 정한다.
임베딩으로 바꾸더라도 손님 문장은 OpenAI 로만 보낸다 (DeepSeek 금지 규칙 그대로).

## 4. 층별 검사 (2026-12-20 추가 — GPT 검토 반영)

뜻(`expect`)이 맞아도 조건이 사라지거나 엉뚱하게 검색하면 실패입니다. 차례마다 아래를 **골라서** 붙일 수 있습니다 (없으면 검사하지 않음).

```yaml
  - say: "내 조건 짧게 정리해 줘"
    before: ["달달하고 쫀득한 거. 느끼한 건 싫어.", "배송비까지 만 원 안으로"]   # 이 문장 전에 할 말 (연속 장면)
    expect: summary                       # summary · diff · unsure 도 쓸 수 있음
    keep: [want, avoid, cap]               # 이 문장 뒤에도 남아야 하는 조건
    no_search: true                        # 상품을 찾으면 안 됨
    must_say: ["달콤", "쫀득", "1만 원"]    # 답에 있어야 하는 낱말
    want: [sweet, chewy]                   # 저장된 맛 취향이 정확히 이것 (취향 층)
    avoid: [greasy]
```

`before` 가 없으면 차례마다 '시작 말 → 그 문장'만 하는 **독립 시험**이고, `before` 가 있으면 **연속 장면 시험**입니다.
화면에는 층별로 `상태 ○/○ · 취향 ○/○ · 실행 ○/○ · 답변 ○/○ · 전체 통과 ○/○` 가 따로 나옵니다.

## 5. 문장 묶음은 세 가지로 나눠 둡니다

| 묶음 | 폴더 | 쓰는 법 |
|---|---|---|
| 처음 보는 문장 | `heldout/` | 고칠 때 보지 않음 — 일반화 실력 측정. 한 번 보고 고쳤으면 더는 '처음 보는' 묶음이 아님 |
| 고정 회귀 장면 | `regression/` | 시험 PDF에서 고친 장면. 네 층이 모두 맞아야 통과 (보통 `uv run pytest`에 포함) |
| 실제 사용 | (맥 미니 뒤 지인 시험) | 과업 완료·사용성 — 숫자는 따로 기록 |

다른 AI가 쓴 문장이라도 그 AI에게 익숙한 표현일 수 있어, 보고할 때는 "누가 썼나"와 "개발에 썼나"를 따로 적습니다.
