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

형식:
start: 요즘 뜨는 간식 뭐 있어?
turns:
  - say: "문장"
    expect: 일이름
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

보고서(`var/ai_test/report_*.md`)에 알아들음 비율, 샘(식품 아닌 말로 검색해 보인 것), 놓친 문장, 예시 후보가 남는다.
`var/` 는 커밋하지 않는다.

## 3. 나아지게 하기 (사람이 확인하는 학습)

1. 놓친 문장을 보고, **AI 가 일은 맞게 골랐는데 검사에서 버렸는지**(예: 부정 말 목록에 없는 '질색') 아니면 **일을 잘못 골랐는지** 나눈다.
2. 검사 문제 → 규칙(meaning._NEG 등)을 고친다.
3. 일을 잘못 고름 → 같은 뜻을 **다른 말로 바꿔 쓴** 문장을 `data/meaning_examples.yaml` 에 더한다.
   평가 문장을 그대로 옮기지 않는다 (옮기면 다음 평가가 암기가 된다 — 시험 `test_examples_never_copy_heldout` 이 막는다).
4. 다음 날 다른 AI 가 쓴 새 파일로 다시 잰다. 같은 파일로 다시 재면 숫자가 부풀려진다.

예시가 100개를 넘으면 meaning.py 가 '비슷한 예시 고르기'를 함께 쓴다 (그 전에는 일마다 고정 예시 하나).
