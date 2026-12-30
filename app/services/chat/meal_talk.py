"""끼니 짜는 대화 — 집에 있는 재료 · 쓸 수 있는 조리 도구 · 인원 · 시간을 기억해 메뉴를 정한다 (2026-12-21 저녁 시작).

무엇이 잘못됐나 (2026-12-21 네 세트 측정 '크게 빈 곳' 1번 · 식사 장면 73차례 중 3차례만 통과):
'오늘 저녁 뭐 해 먹지? 냉장고에 계란이랑 두부 있어'는 '식품 이름을 알려 주세요'로, '퇴근하고 20분 안에'는 '퇴근'을 상품으로 찾았다.
'세 명이 먹을 거야'는 '명이'(명이나물)를 찾았고, '전자레인지는 점검 중이라 못 써'는 상품 조건으로만 남았다.

설계 (상세: docs/claude/meal_talk_design_2026-12-21.md)
1. start(): 끼니를 정하자는 말 — '저녁 뭐 해 먹지', '도시락 뭐 싸지', '메뉴 짜 줘'. 레시피·상품을 콕 집은 말은 받지 않는다.
2. facts(): 한 말에서 사실만 읽는다 — 있는 재료 / 없는 재료 / 쓸 수 있는·없는 도구 / 인원(몇 명 · 한 명 더) /
   빨리(퇴근·N분 안) / 설거지 적게 / 미리 만들어 두기 / 불 없이. 절마다 '있다·없다'를 따로 본다.
3. 대화 동안 state['meal']에 쌓는다. 끼니 이야기 바로 뒤의 사실 말('손님 한 명 더 온대')은 메뉴를 다시 맞춘다.
4. menu(): 아래 표(사람이 정리한 흔한 가정식 · 필요한 재료와 도구)에서 있는 재료가 많이 겹치고, 못 쓰는 도구가 필요 없는 것을 3개.
   조리 시간·칼로리·영양 같은 숫자는 말하지 않는다 (근거 없음). '빨리'는 조리 단계가 적은 요리를 앞에 둘 뿐이다.
5. 고르면('1번으로 할게', '김치찌개로') 그 요리 레시피로 인원과 함께 넘긴다 — 기존 레시피 흐름이 분량을 맞춘다.
AI 호출 없음. 상품은 찾지 않는다 (사 달라는 말이 아니다).

2026-12-21 밤 넓힘: 인원 셈('어른 둘이랑 아이 하나' 3명 · '나까지 다섯 명'), 재료의 양('두 개'), '계획에서 빼'(없는 것과 다르다),
매운맛·국물·차갑게, 도시락·아침·브런치에 맞는 요리, '하나만 골라 줘'·'다른 메뉴'·'있는 것 없는 것 나눠 줘',
개봉일을 모르는 재료(안전하다고 말하지 않고 메뉴에서 빼 둔다). 끼니 이야기 도중의 말은 상품으로 찾지 않는다.
"""

from __future__ import annotations

import re

# ── 표: 요리 · 꼭 있어야 할 재료 · 도구(하나만 있으면 됨, 빈 목록이면 불·도구 없이) · 성격 ───────────────────────────────
# 성격: quick(단계가 적은 편) · one_pot(그릇·도구 하나로 끝나는 편) · ahead(미리 만들어 두기 좋은 편) · no_fire(불 없이)
#       hot(매운 편) · soup(국물) · cold(차갑게 먹어도 되는 편) · box(도시락에 싸기 좋은 편) · light(아침에 가볍게) · brunch
DISHES: list[dict] = [
    {"dish": "계란볶음밥", "need": ["계란", "밥"], "tools": ["팬"], "tags": {"quick", "one_pot", "box"}},
    {"dish": "김치볶음밥", "need": ["김치", "밥"], "tools": ["팬"], "tags": {"quick", "one_pot", "box", "hot"}},
    {"dish": "김치찌개", "need": ["김치"], "tools": ["냄비"], "tags": {"one_pot", "hot", "soup"}},
    {"dish": "된장찌개", "need": ["된장"], "tools": ["냄비"], "tags": {"one_pot", "soup"}},
    {"dish": "두부부침", "need": ["두부"], "tools": ["팬"], "tags": {"quick"}},
    {"dish": "두부조림", "need": ["두부"], "tools": ["팬", "냄비"], "tags": {"ahead", "box"}},
    {"dish": "두부김치", "need": ["두부", "김치"], "tools": ["팬"], "tags": {"hot"}},
    {"dish": "계란말이", "need": ["계란"], "tools": ["팬"], "tags": {"quick", "ahead", "box", "light"}},
    {"dish": "계란찜", "need": ["계란"], "tools": ["전자레인지", "냄비"], "tags": {"quick", "one_pot", "light"}},
    {"dish": "참치마요덮밥", "need": ["참치", "밥"], "tools": [], "tags": {"quick", "one_pot", "no_fire", "cold"}},
    {"dish": "주먹밥", "need": ["밥"], "tools": [], "tags": {"quick", "ahead", "no_fire", "box", "cold", "light"}},
    {"dish": "샌드위치", "need": ["식빵"], "tools": [], "tags": {"quick", "ahead", "no_fire", "box", "cold", "light", "brunch"}},
    {"dish": "프렌치토스트", "need": ["식빵", "계란"], "tools": ["팬"], "tags": {"quick", "light", "brunch"}},
    {"dish": "라면", "need": ["라면"], "tools": ["냄비"], "tags": {"quick", "one_pot", "hot", "soup"}},
    {"dish": "떡볶이", "need": ["떡"], "tools": ["팬", "냄비"], "tags": {"one_pot", "hot"}},
    {"dish": "어묵볶음", "need": ["어묵"], "tools": ["팬"], "tags": {"quick", "ahead", "box"}},
    {"dish": "소시지야채볶음", "need": ["소시지"], "tools": ["팬"], "tags": {"quick", "box", "brunch"}},
    {"dish": "감자조림", "need": ["감자"], "tools": ["냄비", "팬"], "tags": {"ahead", "box"}},
    {"dish": "감자채볶음", "need": ["감자"], "tools": ["팬"], "tags": {"ahead", "box"}},
    {"dish": "제육볶음", "need": ["돼지고기"], "tools": ["팬"], "tags": {"hot"}},
    {"dish": "닭볶음탕", "need": ["닭"], "tools": ["냄비"], "tags": {"one_pot", "hot", "soup"}},
    {"dish": "닭가슴살샐러드", "need": ["닭가슴살"], "tools": [], "tags": {"quick", "no_fire", "cold", "brunch", "box"}},
    {"dish": "만두", "need": ["만두"], "tools": ["에어프라이어", "팬", "냄비", "전자레인지"], "tags": {"quick", "one_pot"}},
    {"dish": "애호박전", "need": ["애호박"], "tools": ["팬"], "tags": set()},
    {"dish": "버섯볶음", "need": ["버섯"], "tools": ["팬"], "tags": {"quick", "ahead", "box"}},
    {"dish": "스팸구이", "need": ["스팸"], "tools": ["팬", "에어프라이어"], "tags": {"quick"}},
    {"dish": "간장계란밥", "need": ["계란", "밥"], "tools": ["팬"], "tags": {"quick", "one_pot", "light"}},
    {"dish": "오므라이스", "need": ["계란", "밥"], "tools": ["팬"], "tags": {"brunch"}},
    {"dish": "계란국", "need": ["계란"], "tools": ["냄비"], "tags": {"quick", "one_pot", "soup", "light"}},
    {"dish": "콩나물국", "need": ["콩나물"], "tools": ["냄비"], "tags": {"quick", "one_pot", "soup"}},
    {"dish": "미역국", "need": ["미역"], "tools": ["냄비"], "tags": {"one_pot", "soup", "ahead"}},
    {"dish": "만둣국", "need": ["만두"], "tools": ["냄비"], "tags": {"quick", "one_pot", "soup"}},
    {"dish": "떡국", "need": ["떡국떡"], "tools": ["냄비"], "tags": {"one_pot", "soup"}},
    {"dish": "카레라이스", "need": ["카레", "밥"], "tools": ["냄비"], "tags": {"one_pot", "ahead"}},
    {"dish": "토스트", "need": ["식빵"], "tools": ["토스터", "팬", "오븐", "에어프라이어"], "tags": {"quick", "one_pot", "light", "brunch"}},
    {"dish": "치즈토스트", "need": ["식빵", "치즈"], "tools": ["토스터", "오븐", "에어프라이어", "팬", "전자레인지"], "tags": {"quick", "one_pot", "light", "brunch"}},
    {"dish": "계란샌드위치", "need": ["계란", "식빵"], "tools": ["냄비", "전자레인지"], "tags": {"ahead", "box", "cold", "light", "brunch"}},
    {"dish": "고구마구이", "need": ["고구마"], "tools": ["에어프라이어", "오븐"], "tags": {"one_pot", "light"}},
    {"dish": "애호박볶음", "need": ["애호박"], "tools": ["팬"], "tags": {"quick", "ahead", "box"}},
    {"dish": "시금치나물", "need": ["시금치"], "tools": ["냄비"], "tags": {"ahead", "box"}},
    {"dish": "고등어구이", "need": ["고등어"], "tools": ["팬", "에어프라이어", "오븐"], "tags": {"one_pot"}},
    {"dish": "새우볶음밥", "need": ["새우", "밥"], "tools": ["팬"], "tags": {"one_pot", "box"}},
    {"dish": "소불고기", "need": ["소고기"], "tools": ["팬"], "tags": {"ahead", "box"}},
    {"dish": "잔치국수", "need": ["국수"], "tools": ["냄비"], "tags": {"soup"}},
    {"dish": "간장돼지불고기", "need": ["돼지고기"], "tools": ["팬"], "tags": {"ahead", "box"}},
    {"dish": "수육", "need": ["돼지고기"], "tools": ["냄비"], "tags": {"one_pot"}},
    {"dish": "찜닭", "need": ["닭"], "tools": ["냄비"], "tags": {"one_pot"}},
    {"dish": "닭백숙", "need": ["닭"], "tools": ["냄비"], "tags": {"one_pot", "soup"}},
    {"dish": "양배추전", "need": ["양배추"], "tools": ["팬"], "tags": {"quick"}},
    {"dish": "양파계란덮밥", "need": ["양파", "계란", "밥"], "tools": ["팬"], "tags": {"one_pot"}},
    {"dish": "연어구이", "need": ["연어"], "tools": ["에어프라이어", "팬", "오븐"], "tags": {"nice", "one_pot"}},
    {"dish": "통삼겹구이", "need": ["돼지고기"], "tools": ["에어프라이어", "오븐"], "tags": {"nice", "one_pot"}},
    {"dish": "닭다리구이", "need": ["닭"], "tools": ["에어프라이어", "오븐"], "tags": {"nice", "one_pot"}},
    {"dish": "토마토계란볶음", "need": ["토마토", "계란"], "tools": ["팬"], "tags": {"quick", "one_pot", "light", "brunch"}},
]
# 재료 이름 — 표의 재료 + 흔한 냉장고 재료 (같은 말: '달걀'→계란, '햄'→스팸 …)
SAME = {"달걀": "계란", "계란": "계란", "햄": "스팸", "참치캔": "참치", "밥": "밥", "햇반": "밥", "즉석밥": "밥", "빵": "식빵",
        "식빵": "식빵", "떡볶이떡": "떡", "떡": "떡", "닭고기": "닭", "닭": "닭", "삼겹살": "돼지고기", "목살": "돼지고기",
        "앞다리살": "돼지고기", "돼지고기": "돼지고기", "어묵": "어묵", "오뎅": "어묵", "비엔나": "소시지", "소시지": "소시지",
        "소세지": "소시지",
        "냉동밥": "밥", "찬밥": "밥", "식은밥": "밥", "즉석국": "즉석국", "소고기": "소고기", "쇠고기": "소고기", "소면": "국수", "국수": "국수",
        "카레가루": "카레", "카레": "카레", "미역": "미역", "떡국떡": "떡국떡", "오징어": "오징어"}
INGR = sorted({*SAME, *(n for d in DISHES for n in d["need"]),
               "양파", "대파", "파", "당근", "애호박", "버섯", "두부", "김치", "된장", "감자", "참치", "라면", "만두", "스팸",
               "김", "치즈", "우유", "고구마", "양배추", "콩나물", "시금치", "닭가슴살", "베이컨", "새우", "고등어",
               "토마토", "오이", "상추", "부추", "마늘", "고추장", "간장", "버터", "잼", "시럽", "요거트", "아보카도", "브로콜리", "파프리카",
               "옥수수", "젓갈", "소금", "설탕", "식초", "마요네즈", "드레싱", "케첩", "참기름", "고춧가루", "깻잎", "배추", "단무지", "맛살", "김가루", "국수", "떡국떡"},
              key=lambda w: (-len(w), w))
TOOLS = {"전자레인지": "전자레인지", "레인지": "전자레인지", "에어프라이어": "에어프라이어", "에프": "에어프라이어",
         "오븐": "오븐", "토스터": "토스터", "토스트기": "토스터", "프라이팬": "팬", "후라이팬": "팬", "팬": "팬", "냄비": "냄비", "밥솥": "밥솥",
         "가스레인지": "불", "가스": "불", "인덕션": "불", "화구": "불", "불": "불"}
FIRE = {"팬", "냄비"}       # 불(가스·인덕션)이 있어야 쓰는 도구

_START = re.compile(
    r"(?:아침|점심|저녁|야식|도시락|끼니|한\s*끼|반찬|밥)\S{0,4}\s*(?:은|는)?\s*"
    r"(?:뭐|뭘|무엇|메뉴|어떻게|차려|차릴|해\s*먹|만들어\s*먹|싸|쌀|준비|짜|정해|정하)"
    r"|(?:아침|점심|저녁|브런치|야식)\S{0,2}\s*(?:메뉴\S{0,2}\s*)?(?:좀\s*)?추천|브런치\S{0,2}\s*(?:메뉴|뭐|뭘|해\s*먹|만들|차려|준비)"
    r"|(?:남은|있는|집에\s*있는)\s*(?:재료|걸|것|거)\S{0,2}\s*(?:로|으로|만으로)?\s*.{0,8}(?:해결|때우|차려|해\s*먹|한\s*끼|저녁|점심|아침)"
    r"|메인\S{0,3}\s*(?:\S+\s*){0,2}(?:곁들임|반찬|사이드)"
    r"|아침에?\s.{0,16}(?:먹고\s*(?:나갈|나가|출근|갈)|먹을\s*수\s*있는\s*(?:거|것|메뉴))"
    r"|(?:뭐|뭘)\s*(?:해\s*먹|만들어\s*먹|해\s*줄|차려)|메뉴\s*(?:좀\s*)?(?:짜|정해|정하|골라|같이)|식단\s*(?:좀\s*)?짜|끼니\s*(?:좀\s*)?(?:짜|정)"
)
# 2026-12-22 측정: '오늘 저녁 한 끼만 간단하게 짜줘'·'아침은 십 분 안에 준비해서 먹고 나가야 해'·'월화수 저녁을 둘이 해결할 건데'를 받지 못했다
_START_MORE = re.compile(
    r"(?:끼|끼니|식단|아침|점심|저녁|브런치|야식|도시락|식사)\S{0,3}\s*(?:\S+\s+){0,5}?(?:짜\s*(?:줘|주세요|줄래|볼|보|자)|구성해|맞춰\s*줘)"
    r"|(?:아침|점심|저녁|브런치|끼니)\S{0,2}\s*(?:\S+\s+){0,3}?(?:준비해서\s*먹|해결할|해결하려|만들\s*거|해\s*먹을\s*거|차려\s*먹)"
    r"|(?:둘|셋|넷|\d\s*명|혼자)\S{0,2}\s*(?:집에서\s*)?브런치"
)
# 상품을 찾지 말라는 말 — '상품'이라는 낱말만 보고 상품 부탁으로 읽지 않게 먼저 뗀다
_MUTED = re.compile(r"[^,.!?]*(?:상품|검색|추천)\S{0,2}\s*(?:검색\S{0,2}\s*)?(?:은|는)?\s*(?:아직\s*|지금은?\s*)?(?:하지\s*(?:는\s*)?(?:마|말)|말고|찾지\s*마|안\s*해도)[^,.!?]*")
_WON = re.compile(r"(?:예산\S{0,2}\s*)?(?:전체\s*|총\s*)?(?:배송비\s*(?:까지\s*)?(?:포함\S{0,2}\s*)?)?(?:\d[\d,.]*|[일이삼사오육칠팔구만천]+)?\s*(?:만|천)?\s*\d*\s*천?\s*원\S{0,2}\s*(?:이하|안쪽|이내|안|선|정도|까지)?\S{0,2}")
_KO_MIN = {"오": 5, "십": 10, "십오": 15, "이십": 20, "스무": 20, "이십오": 25, "삼십": 30, "사십": 40}
_NOT_START = re.compile(r"유명|레시피|만드는\s*(?:법|방법)|사고\s*싶|살래|사야|살\s*(?:것|거)|장\s*보|주문|구매|최저가|얼마|가격|상품|배송|간편하|간편식|데워\s*먹|밀키트")
_CLAUSE = re.compile(r"[,.!?~·]|(?<=[가-힣])(?<!냉장)(?<!냉동)(?:고|는데|은데|(?<!레인)지만|니까|라서|어서|이고)\s+")
_NEG = re.compile(r"없|떨어졌|다\s*썼|다\s*먹었|못\s*(?:써|쓰|씀|쓴)|안\s*(?:돼|되|써|쓰)|고장|점검|수리|빼고|말고|싫")
_POS = re.compile(r"있|남았|남아|생겼|쓸\s*수|써도|쓸게|사\s*왔|사\s*뒀|샀|찾았|뿐|(?:쓰|넣)(?:고|자|을래|을게|을\s*거)|쓸래|쓸\s*거")
_SKIP = re.compile(r"빼|말고|싫|안\s*(?:먹|쓸|넣)|못\s*먹")       # '없다'와 다르다 — 있지만 이번에는 쓰지 않는다
_NO_MORE = re.compile(r"더(?:는|이상)?\s*없")                      # '계란은 더 없어' — 말한 것이 전부라는 뜻
_NOT_MUST = re.compile(r"(?:꼭|무조건|전부|모두|다)\s*.{0,10}(?:아니|않아도|필요\S{0,2}\s*없|안\s*(?:써|쓰|넣)\S*\s*(?:돼|되|괜찮)|아냐)")
_AMT = (r"(?P<amt>\d+(?:\.\d+)?\s*(?:kg|g|ml|L|개|모|봉지|봉|팩|장|캔|단|통|공기|쪽|마리|알|줄)"
        r"|(?:한|두|세|네|다섯|여섯|열|반)\s*(?:개|모|봉지|봉|팩|장|캔|줌|단|통|공기|쪽|마리|알|줄)|반\s*(?:개|모|통|단)?|조금|약간|많이|넉넉히)")
_ENV = re.compile(r"(?P<e>냉장고|보냉\s*가방|아이스\s*팩|보온\s*도시락|보온병)(?!에)")
_BY_TOOL = r"(?:로|으로)(?:만\s|(?:만)?\s*(?:되는|돼|되|가능|할\s*수|만들|돌려|데우|하는|해\s*먹))"
_HOT = r"(?:매운|매콤|맵|얼큰|칼칼)"
_MILD = re.compile(_HOT + r"\S{0,2}\s*(?:(?:거|건|것|걸|음식|맛)\S{0,2}\s*)?(?:은|는|을)?\s*(?:다\s*|좀\s*)?(?:빼|못|싫|안|말고|별로|힘들|제외)|안\s*(?:맵|매운|매콤)|맵지\s*않")
_WANT_HOT = re.compile(r"(?<!안 )(?<!안)" + _HOT + r"\S{0,3}\s*(?:(?:거|게|것|걸|쪽)\S{0,2}\s*)?(?:이|가)?\s*(?:당기|땡기|좋|먹고\s*싶|괜찮)")
_WHO = re.compile(r"아이|애(?:는|가|들)|동생|친구|엄마|아빠|남편|아내|손님|한\s*명(?:은|이)|나는|난\s|저는|내\s*(?:것|거)")
_ONLY = re.compile(r"만\s*(?:있|써|쓸)")
_NUM = {"한": 1, "혼자": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "하나": 1}
_N = r"\d{1,2}|한|두|세|네|다섯|여섯|일곱|여덟"
_PEOPLE = re.compile(
    r"(?<![가-힣\d])(?:(?P<n>" + _N + r")\s*(?:명|사람|식구|인분)(?!\s*(?:은|는|이|만)?\s*(?:[가-힣]+(?:을|를)\s*)?(?:안|못|싫))"
    r"|(?P<solo>혼자|(?:둘|셋|넷|다섯|여섯)이서|(?:둘|셋|넷|다섯|여섯)(?:이|만)?(?=\s*(?:$|[,.!~?]|먹|뭐|뭘|무엇|무슨|같이|함께|간단|모여|나눠\s*먹|이?[야고]|있|살|해|집에|기념일|에서|올|와|서|저녁|점심|아침|브런치|될|돼|됐|국물|메뉴|으?로\s*바꾸))))"
)
_ALL = re.compile(r"(?:나|저|우리)?\s*(?:까지|포함\S{0,2}|모두|총|전부|다\s*(?:해서|합쳐|합해)\S{0,2})\s*(?P<n>" + _N + r")\s*(?:명|사람)")
_ADULT_KID = re.compile(
    r"(?:어른|성인)\s*(?P<a>\d|하나|둘|셋|넷|한\s*명|두\s*명|세\s*명|네\s*명)\S{0,3}?\s*(?:에|이랑|랑|하고|과|와|,)?\s*"
    r"(?:아이|애|어린이|아기)\s*(?P<k>\d|하나|둘|셋|넷|한\s*명|두\s*명|세\s*명)"
)
_MORE = re.compile(r"(?:(?:(?P<d>\d{1,2})|(?P<k>한|두|세|네))\s*(?:명|사람)\S{0,2}|(?<![가-힣])(?P<c>하나|둘|셋|넷)(?:이|은)?)\s*(?:더|추가|늘)")
_LESS = re.compile(r"(?:(?:(?P<d>\d{1,2})|(?P<k>한|두|세|네))\s*(?:명|사람)\S{0,2}|(?<![가-힣])(?P<c>하나|둘|셋|넷)(?:이|은)?)\s*(?:빠|못\s*(?:와|온|오)|안\s*(?:와|온|오)|줄)")
_QUICK = re.compile(r"(?P<m>\d{1,3})\s*분\s*(?:안|이내|만에|컷|정도|쯤만|만\s*쓰|$|[.,](?!\d))|빨리|후다닥|간단|금방|퇴근|바빠|바쁘|시간\s*(?:없|이\s*없)"
                    r"|(?:요리|만들|해\s*먹|차리|조리)\S{0,3}\s*(?:은|는)?\s*(?:좀\s*|너무\s*|진짜\s*)?(?:귀찮|번거|힘들|싫)")
_LAZY = re.compile(r"(?:요리|만들|해\s*먹|차리|조리)\S{0,3}\s*(?:은|는)?\s*(?:좀\s*|너무\s*|진짜\s*)?(?:귀찮|번거|힘들|싫)")
# '소스는 새로 안 살래' — 장보기를 멈추는 말이 아니라 집에 있는 것으로 하겠다는 조건
_NO_NEW = re.compile(r"(?P<w>소스|양념|조미료|재료|기름|드레싱)\S{0,2}\s*(?:새로\s*|따로\s*|더\s*)*(?:안\s*(?:살래|살게|사)|사지\s*않)\S*")
_FEW = re.compile(r"설거지\S{0,3}\s*(?:적|줄|귀찮|싫|하기\s*싫|최소)|그릇\S{0,3}\s*(?:적|하나)|냄비\s*하나")
_NO_RUSH = re.compile(r"시간\S{0,2}\s*(?:넉넉|많|여유|상관\s*없)|천천히\s*(?:해도|만들)")
_NO_AHEAD = re.compile(r"(?:전날|미리)\s*.{0,8}(?:못|안\s*(?:돼|되|할)|없|싫|어려)")
_AHEAD = re.compile(r"전날|미리|밤에\s*(?:준비|만들|해\s*두)|만들어\s*(?:두|놓)|해\s*(?:두|놓)고")
_NO_FIRE = re.compile(r"불\s*(?:없이|안\s*쓰|못\s*(?:써|쓰)|쓰기\s*싫|쓰지\s*않)")
MEALS = ("도시락", "브런치", "아침", "점심", "저녁", "야식")


def _t(text: str) -> str:
    """띄어쓰기를 고르고 '십오 분'을 '15분'으로, '~라는 소리가 아니야'(있고 없음을 바로잡는 말)는 뗀다."""
    t = " ".join((text or "").split())
    t = re.sub(r"(?<![가-힣])(이십오|십오|이십|삼십|사십|스무|십|오)\s*분(?=\s*(?:안|이내|만|쯤|정도|쓰|이면|이하|까지|컷|$|[,.]))", lambda m: f"{_KO_MIN[m[1]]}분", t)
    return re.sub(r"[^,.!?]*없(?:단|다는)\s*(?:건|거|게|말)\S{0,2}\s[^,.!?]*(?:소리|말|뜻)\S{0,2}\s*아니\S*[.!]?", " ", t).strip() or t


def money(m: dict) -> str:
    """끼니 이야기에서 말한 예산 — 상품을 찾기 전이라 맞는지 모른다고 말한다."""
    b = m.get("money")
    return f" 예산({b})에 맞는지는 아직 상품을 찾아보지 않아 확인하지 못했어요." if b else ""


def _money(t: str) -> str | None:
    from app.services.chat.budget import parse_budget

    b = parse_budget(t)
    if not b or not b.get("max") or b.get("none"):
        return None
    per = "한 끼 " if re.search(r"(?:한\s*끼|끼니\S{0,2}|끼당)\s*\S{0,6}\s*(?:원|만|천)", t) and not re.search(r"전체|총|합쳐|합해|주문", t) else ""
    ship = " · 배송비 포함" if re.search(r"배송비\S{0,2}\s*(?:까지|포함|합쳐|더해)|배송비도", t) else ""
    return f"{per}{b['label']}{ship}"


def start(text: str) -> bool:
    """끼니를 정하자는 말. 제철 재료 한 끼 장보기(menu_plan: 생새우·굴 …)는 그쪽이 맡는다."""
    from app.services.recipe_chat import menu_plan

    from app.services.chat import meal_set

    t = _MUTED.sub(" ", _t(text)).strip()
    if not t or len(t) > 120:
        return False
    if meal_set.asks_days(t):       # '4인 가족 5일치 식단'
        return True
    if meal_set.SET.search(t) and not re.search(r"레시피|만드는|사고\s*싶|살래|최저가|주문해|밀키트", t):
        return True
    if _NOT_START.search(t) or not (_START.search(t) or _START_MORE.search(t) or _set_out(t) or _what_eat(t)):
        return False
    if any(k in t for k in menu_plan.FALLBACK):
        return False
    # '참나물로 저녁 메뉴 뭐 해 먹지?' — 재료 하나를 주재료로 콕 집은 말(…로/으로)은 그 재료 한 끼 메뉴·장보기(menu_plan)가 맡는다
    for m in _MAIN.finditer(t):
        if m["w"] not in MEALS and m["w"] not in ("오늘", "내일", "간단히", "빨리", "같이", "뭐"):
            return False
    return True


_WHAT_EAT = re.compile(r"(?:뭐|뭘|무엇을?)\s*(?:좀\s*)?먹(?:지|을까|을지|으면)")


def _what_eat(t: str) -> bool:
    """'오늘 뭐 먹지? 집에서 혼자 먹을 거야' (2026-12-22) — 이름 없이 묻되 집·인원·재료를 함께 말한 것. 물음뿐이면 맞히기 대화가 받는다."""
    if not _WHAT_EAT.search(t) or re.search(r"시켜|배달|주문|외식|나가서|사\s*먹", t) or _ASK_OTHER.search(_WON.sub(" ", t)):
        return False
    got = facts(t, {})
    return bool(re.search(r"집에서|집밥|해\s*먹|요리", t) or {"people", "have", "tools", "no_tools", "quick"} & set(got))


def _set_out(t: str) -> bool:
    """'주말 점심은 셋이고 팬 쓸 수 있어' — 끼니를 앞세워 조건을 둘 넘게 말한 것. 하나뿐이면 다른 이야기일 수 있어 두지 않는다."""
    if not re.search(r"(?<![가-힣])(?:도시락|브런치|아침|점심|저녁|야식)(?:은|는|엔|에는)\s", t) or _ASK_OTHER.search(_WON.sub(" ", t)) or "?" in t:
        return False
    got = facts(t, {})
    if _money(t):
        got["money"] = True
    return len({k for k in got if k in ("people", "tools", "no_tools", "quick", "minutes", "soup", "mild", "flavor", "few", "cold", "have", "money")}
               - ({"quick"} if "minutes" in got else set())) >= 2


_MAIN = re.compile(r"(?<![가-힣])(?P<w>[가-힣]{1,8}?)(?:으로|로)\s+(?:\S+\s+){0,2}(?:메뉴|뭐|뭘|식단|한\s*끼)")
_ASK_OTHER = re.compile(r"찾아|보여|레시피|만드는|사고|살래|주문|얼마|가격|차이|왜|뜨는|상품|배송|구매|\d\s*원|만\s*원|천\s*원|간식|밀키트|간편식|쇼핑")
_ASK_SOFT = re.compile(r"추천|골라|알려")


def follow_facts(text: str, m: dict) -> dict | None:
    """끼니 이야기 바로 뒤의 사실 말 ('전자레인지는 점검 중이라 못 써', '손님 한 명 더 온대'). 다른 부탁이면 None."""
    t = _t(text)
    if no_new := [m["w"] for m in _NO_NEW.finditer(t)]:
        rest_got = follow_facts(_NO_NEW.sub(" ", t), m) or {}
        return dict(rest_got, no_new=list(dict.fromkeys(no_new)))
    won = _money(t)
    rest = re.sub(r"배송\S{0,2}\s*(?:빠른|빨리)\s*(?:걸로|거로|거|것|쪽)?\S{0,2}|배송비\S{0,2}\s*포함\S{0,3}|장보기\S{0,2}", " ", _WON.sub(" ", t) if won else t)
    if not t or len(t) > 100 or _ASK_OTHER.search(rest):
        return None
    got = facts(t, m)
    if not re.search(r"(?:도시락|브런치|아침|점심|저녁|야식)\s*(?:메뉴)?\s*(?:으로|로|이야|말고)", t):
        got.pop("meal", None)       # '아침에 불 쓰는 건 싫어' — 끼니를 바꾼 말이 아니다
    if won:
        got["money"] = won
    if _ASK_SOFT.search(t) and not set(got) & {"have", "lack", "skip", "tools", "no_tools", "people", "mild", "soup", "cold"}:
        return None
    return got or None


# ── 끼니 이야기 도중의 다른 말 ─────────────────────────────────────────────────────────────────────────────────────
_ANY_ONE = re.compile(r"(?:그\s*중|거기서|여기서|이\s*중|알아서|아무거나|네가|제일\s*나은)\S{0,2}\s*.{0,8}(?:골라|정해|추천|하나)|하나만?\s*(?:딱\s*)?(?:골라|정해|찍어|추천)")
_OTHERS = re.compile(r"(?:다른|딴)\s*(?:메뉴|거|것|걸|요리)|메뉴\s*(?:더|바꿔)|(?:다|셋\s*다)\s*별로")
_SPLIT = re.compile(r"(?:있는|없는|가진|쓸|남겨|남길|모르는|보류|필요한|선택)\S{0,3}\s*.{0,24}(?:나눠|구분|정리|적어)|(?:조건|계획|최종)\S{0,2}\s*.{0,8}정리|뭐\s*기억|주제\S{0,3}\s*.{0,6}조건|조건\S{0,2}\s*표로|(?:각\s*(?:식사|끼니)|끼니\s*별|끼니마다)\S{0,2}")
_HOW_MANY = re.compile(r"(?:지금\s*)?몇\s*(?:명|인분)\S{0,4}\s*(?:이지|이야|으로|기준|$|\?)|(?:명|인분)\s*이?야\s*.{0,8}(?:명|인분)\s*이?야\s*\?")
_OLD = re.compile(r"(?:언제\s*(?:개봉|뜯|샀|열)|개봉\S{0,4}\s*.{0,6}(?:모르|기억)|(?:유통|소비)\s*기한\S{0,2}\s*.{0,6}(?:지났|지난|모르|넘)|상한\s*(?:거|것|건|지)|쉰\s*(?:거|냄새)|오래\s*된)")
_ROOM = re.compile(r"(?:상온|실온|밖)\S{0,2}\s*.{0,12}(?:둬도|두어도|놔도|괜찮|돼|되|보관)")
_LABEL = re.compile(r"(?:들어간|들어\s*있|들었|든)\S{0,3}\s*.{0,14}(?:안\s*되|안\s*돼|괜찮|확인|돼\?|되나|피하)")
_TELL = re.compile(r"(?:(?:하|쓰|먹|넣|두|만들)자|어|아|야|해|돼|지|네|래|마|데|다|요|음|워|려|줘|라|건)\s*[.!~]*$")
_LEAVE = re.compile(r"[?？]|볼래|갈래|바꿀래|싶|됐어|그만|고마워|안녕|주제|돌아가|비교|조사|뉴스|트렌드|알레르기|약|병원|개인정보|삭제|지워")


def other(text: str, m: dict) -> str | None:
    """끼니 이야기 도중 한 말의 종류 — any_one · others · split · how_many · old · room · note. 다른 부탁이면 None."""
    t = _t(text)
    if not t or len(t) > 100:
        return None
    if m.get("meals") and re.search(r"(?:날짜|요일|끼니|날)\s*(?:별|마다)", t) and re.search(r"메뉴|재료|식단|준비", t):
        return "plan"
    if (m.get("meals") or m.get("set")) and m.get("shown") and re.search(r"장\s*(?:볼|보)|(?:식단|메뉴)\S{0,2}\s*대로", t) and re.search(r"찾아|재료|골라", t):
        return "shop"
    if m.get("set") and re.search(r"(?:하나|한\s*가지)\S{0,2}\s*(?:빼야|뺀다|줄여야|줄인다)", t):
        return "drop_one"
    if re.search(r"보관|오래\s*두|며칠", t) and re.search(r"단정|장담|확정", t):
        return "no_claim"
    if m.get("except_day") and re.search(r"예외|기본", t) and re.search(r"나눠|구분|따로|정리", t):
        return "split_day"
    if _OLD.search(t) and not re.search(r"레시피|상품|찾아", t):
        return "old"
    if _ROOM.search(t) and re.search(r"도시락|차갑|차게|싸|그대로|둬|놔|두어", t):
        return "room"
    if _LABEL.search(t) and ingredients(t) and not re.search(r"상품|찾아|레시피", t):
        return "label"
    if _HOW_MANY.search(t):
        return "how_many"
    if _SPLIT.search(t):
        return "split"
    if re.search(r"상품|살래|사고|찾아|주문|가격|간식|최저가", t):
        return None
    if m.get("shown") and _ANY_ONE.search(t):
        return "any_one"
    if _OTHERS.search(t):
        return "others"
    if len(t) < 6 or _LEAVE.search(t) or _ASK_OTHER.search(t):
        return None
    if _TELL.search(t) and not _ASK_SOFT.search(t):
        return "note"
    # '밤에 할 것과 아침에 할 것만 나눠서' — 식품 이름이 없는 부탁을 상품으로 찾지 않는다
    words = [re.sub(r"(?:이랑|랑|하고|으로|로|에서|에|은|는|이|가|을|를|도|만|까지)$", "", w) for w in re.split(r"[\s,.!~]+", t) if w]
    from app.services.chat import search_gate

    return "note" if len(words) >= 3 and not any(search_gate.known_food(w) for w in words if len(w) >= 2 and not w.startswith("먹")) else None


_MEAL_W = r"(?P<meal>도시락|브런치|아침|점심|저녁|야식)"
_BACK = re.compile(rf"(?<![가-힣]){_MEAL_W}\s*(?:메뉴|이야기|얘기|계획|식단)?\s*(?:으로|로)\s*(?:다시\s*)?(?:돌아|이어)|다시\s*{_MEAL_W.replace('meal', 'meal2')}\s*(?:(?:메뉴|이야기|얘기|계획|식단)?\s*(?:으로|로)|만?\s*이어)")
_TOPIC = re.compile(rf"(?<![가-힣]){_MEAL_W}(?:은|는|엔|에는|만)(?=\s)")
_HOUSE = ("have", "lack", "amount", "no_tools", "env")      # 집에 있는 것 — 끼니가 바뀌어도 같다. 인원·맛·시간은 끼니마다 따로


def _plan(m: dict) -> dict:
    return {k: v for k, v in m.items() if k not in (*_HOUSE, "plans")}


def _house(m: dict) -> dict:
    out = {k: m[k] for k in _HOUSE if m.get(k)}
    if m.get("tools") and not m.get("tools_here"):
        out |= {k: m[k] for k in ("tools", "only_tools") if m.get(k)}
    return out


def switches(text: str, m: dict) -> bool:
    """다른 끼니 이야기로 넘어간 말 — '저녁은 셋이고 국물 있는 걸로'. 앞 끼니의 인원·시간·맛은 가져가지 않는다."""
    hit = re.search(rf"(?<![가-힣]){_MEAL_W}(?:은|는|엔|에는)(?=\s)", _t(text))
    return bool(hit and m.get("meal") and hit["meal"] != m["meal"] and not _ASK_OTHER.search(_WON.sub(" ", _t(text))))


def leave(m: dict) -> dict:
    """끼니를 옮길 때 가져갈 것 — 집에 있는 것과, 앞 끼니에서 정한 조건(plans)."""
    plans = dict(m.get("plans") or {})
    if m.get("meal"):
        plans[m["meal"]] = _plan(m)
    return dict(_house(m), plans=plans)


def back_plan(text: str, kept: dict) -> dict:
    """앞서 정해 둔 끼니를 다시 꺼낸 말이면 그 조건부터 — '아침은 셋이 먹을래'. plans 에서는 뺀다."""
    hit = re.search(rf"(?<![가-힣]){_MEAL_W}(?:은|는|엔|에는)(?=\s)", _t(text))
    return (kept.get("plans") or {}).pop(hit["meal"], {}) if hit else {}


def back(text: str, m: dict) -> dict | None:
    """'아침만 전날 준비 되는 걸로 바꾸고 브런치로 돌아가' — 앞 절은 그 끼니에만 적고, 정해 둔 끼니로 돌아간다."""
    t = _t(text)
    hit = _BACK.search(t)
    to = hit and (hit["meal"] or hit["meal2"])
    named = _TOPIC.search(t[: hit.start()]) if hit else None
    if not to or to not in {*(m.get("plans") or {}), m.get("meal")} or to == m.get("meal") and not named or _ASK_OTHER.search(t):
        return None
    kept = leave(m)
    if named and named["meal"] in kept["plans"] and named["meal"] != to:
        plan = merge(kept["plans"][named["meal"]], facts(t[: hit.start()]))
        kept["plans"][named["meal"]] = dict(_plan(plan), meal=named["meal"])
    return {**kept, **kept["plans"].pop(to)}


def ingredients(text: str) -> list[str]:
    return [n for n, _a in _names(_t(text))[0]]


def _people(t: str, now: int | None) -> tuple[int | None, str | None]:
    """(인원, 바뀐 방식). '한 명 더' — 처음 인원을 모르면 바꾸지 않는다."""
    for rx, sign in ((_MORE, 1), (_LESS, -1)):
        if m := rx.search(t):
            if m["c"] and (ingredients(t) or not re.search(r"온|오|와|왔|빠|줄|늘", t[m.end() - 1:])):
                continue        # '계란 하나 더' · '하나 더 보여줘' — 사람이 아니다
            n = int(m["d"]) if m["d"] else _NUM[m["k"] or m["c"]]
            if now is None:
                return None, "unknown_base"
            return max(1, now + sign * n), "more" if sign > 0 else "less"
    if m := _ADULT_KID.search(t):
        one = {"하": 1, "둘": 2, "셋": 3, "넷": 4, "한": 1, "두": 2, "세": 3, "네": 4}
        return sum(int(x) if x.isdigit() else one[x[0]] for x in (m["a"], m["k"])), "set"
    if m := _ALL.search(t) or _PEOPLE.search(t):
        n = m["n"]
        if not n:
            solo = m["solo"]
            n = "한" if solo == "혼자" else {"둘": "두", "셋": "세", "넷": "네", "다": "다섯", "여": "여섯"}[solo[0]]
        return (int(n) if n.isdigit() else _NUM[n]), "set"
    return None, None


def _names(cl: str) -> tuple[list[tuple[str, str | None]], str]:
    """절에 나온 재료 [(이름, 양)] 과 재료를 지운 나머지 — 긴 이름부터, 순서는 말한 순서대로."""
    found, rest = [], cl
    for w in INGR:      # '닭가슴살'을 '닭'으로 읽지 않게
        # 한 글자 이름(파·김·밥)은 낱말일 때만 — '파는'·'볶음밥'을 재료로 읽지 않는다
        rx = rf"(?<![가-힣]){w}(?=[은는이가도을를만,\s]|랑|하고|뿐|$)" if len(w) == 1 else re.escape(w)
        if m := re.search(rx, rest):
            amt = re.match(r"(?:은|는|이|가|도|을|를)?\s*" + _AMT, rest[m.end():])
            found.append((m.start(), SAME.get(w, w), " ".join(amt["amt"].split()) if amt else None))
            rest = re.sub(rx, " " * len(w), rest)
    got: dict[str, str | None] = {}
    for _i, n, amt in sorted(found, key=lambda x: x[0]):
        got[n] = got.get(n) or amt
    return list(got.items()), rest


def facts(text: str, now: dict | None = None) -> dict:
    """한 말에서 읽은 사실 — 빈 dict 이면 읽은 것이 없다."""
    from app.services.chat import meal_set

    t = _t(text)
    now = now or {}
    out: dict = meal_set.facts(t, now)
    if out.get("fire_split"):       # '하나는 불 안 쓰고 하나는 팬으로' — 불을 못 쓴다는 말이 아니다
        t = meal_set.FIRE_SPLIT.sub(" ", t)
    # '난 달걀 먹고 친구는 안 먹어' — 안 먹는 것은 친구 몫이다
    if (x := re.search(r"(?:난|나는|저는|나)\s*(?P<x>[가-힣]{1,6}?)(?:을|를|은|는)?\s*(?:잘\s*)?먹(?:고|는데|지만)\s*(?P<who>친구|동생|아이|애|남편|아내|엄마|아빠|손님)(?:는|은|가|이)?\s*(?:안|못)\s*먹", t)) \
            and (names := ingredients(x["x"])):
        out["skip"], out["skip_who"] = names, x["who"]
        t = (t[: x.start()] + " " + t[x.end():]).strip()
    for cl in [c for c in _CLAUSE.split(t) if c and c.strip()]:
        named, rest = _names(cl)
        names = [n for n, _a in named]
        if _NOT_MUST.search(cl):        # '꼭 다 쓰라는 뜻은 아니야' — 있는 재료는 그대로
            out["optional"] = True
            continue
        no_more = bool(_NO_MORE.search(cl))
        neg = bool(_NEG.search(cl) or _SKIP.search(cl)) and not no_more
        pos = (bool(_POS.search(cl)) and not neg) or bool(names and any(a for _n, a in named) and not neg)
        tools = []
        for w in sorted(TOOLS, key=lambda w: (-len(w), w)):
            tail = {"불": r"(?=\s|은|는|을|이|없|도|만|$)", "팬": r"(?!케이크)"}.get(w, "")
            if m := re.search(rf"(?<![가-힣]){w}{tail}", rest):
                tools.append(TOOLS[w])
                if re.match(_BY_TOOL, rest[m.end():]) and not neg:      # '전자레인지로 되는 걸로'
                    out["only_tools"] = out["tools_here"] = True      # 이 끼니에만 쓰는 도구 조건 — 집에 그것만 있다는 말이 아니다
                rest = rest[: m.start()] + " " * len(w) + rest[m.end():]
        ok = names and re.search(r"(?:은|는|도)\s*(?:다\s*)?(?:괜찮|먹어|먹는데|좋아|상관없)", cl) and not neg
        if names and no_more:
            out["no_more"] = names
        elif ok and not re.search(r"있|남았", cl):      # '치즈는 괜찮아' — 있다는 말이 아니다
            out["ok"] = [*out.get("ok", []), *names]
        elif names and not neg and re.search(r"(?:쓰|넣)(?:고|자|을래|을게)|쓸래|쓸\s*거", cl) and not re.search(r"있|남았", cl):
            out["use"] = [*out.get("use", []), *names]      # 쓰겠다는 말 — 집에 있다는 말과 다르다
        elif names and (pos or neg or re.search(r"랑|하고\s|(?<=\s)(?:와|과)\s", rest)):
            key = "have" if not neg else "skip" if _SKIP.search(cl) and not re.search(r"없|떨어졌|다\s*(?:썼|먹었)", cl) else "lack"
            if not (key == "skip" and _WHO.search(cl) and re.search(r"안\s*먹|못\s*먹|싫", cl)):
                out[key] = list(dict.fromkeys([*out.get(key, []), *names]))
            else:       # '친구는 계란을 안 먹어' — 한 사람 몫. 같이 먹을 메뉴에서는 빼 두고 그렇게 말한다
                out["skip"] = list(dict.fromkeys([*out.get("skip", []), *names]))
                out["skip_who"] = _WHO.search(cl)[0].strip()
            if key == "have" and (amts := {n: a for n, a in named if a}):
                out["amount"] = {**out.get("amount", {}), **amts}
        if tools:
            key = "no_tools" if neg else "tools"
            out[key] = list(dict.fromkeys([*out.get(key, []), *tools]))
            if _ONLY.search(cl) and not neg:
                out["only_tools"], out["tools_here"] = True, False
        for m in _ENV.finditer(cl):
            if neg or pos:
                out.setdefault("env", {})["".join(m["e"].split())] = not neg
    if re.search(r"근사|특별한|멋진|분위기\s*(?:있|나)", t):
        out["nice"] = True
    from app.services.chat import people_say

    n, how = _people(people_say.whole(t), now.get("people"))      # '한 명은 매운 걸 못 먹어' — 모두 한 명이라는 말이 아니다
    if how:
        out["people_how"] = how
        if n:
            out["people"] = n
    # 전날 준비에 쓸 시간('전날 밤 준비는 15분')은 만드는 시간 제한이 아니다
    fast = " ".join(s for s in re.split(r"[,.!?~]", t) if not _AHEAD.search(s))
    if _NO_RUSH.search(t):
        out["quick"], out["minutes"] = False, None
    elif _QUICK.search(fast):
        out["quick"] = True
        if mins := [int(x["m"]) for x in _QUICK.finditer(fast) if x["m"]]:
            out["minutes"] = mins[0]
    if _LAZY.search(t):
        out["lazy"] = True
    if _FEW.search(t):
        out["few"] = True
    if (x := re.search(r"(?P<d>내일|오늘|모레|[월화수목금토일]요일)만\s", t)) and _NO_AHEAD.search(t):
        out["except_day"] = x["d"]      # '내일만 전날 준비 못 해' — 다른 날 계획은 그대로
    elif _NO_AHEAD.search(t):
        out["ahead"] = False
    elif _AHEAD.search(t):
        out["ahead"] = True
    if _MILD.search(t):
        out["mild"] = True
        if _WANT_HOT.search(t) and _WHO.search(t):
            out["own_hot"] = True       # 사람마다 다르면 공통은 안 맵게, 매운맛은 따로
    elif _WANT_HOT.search(t):
        out["own_hot" if (now.get("mild")) else "want_hot"] = True
    if re.search(r"국물|국\s*(?:있는|종류)|찌개류", t):
        out["soup"] = not re.search(r"국물\S{0,3}\s*.{0,6}(?:빼|말고|싫|없)", t)
    if m := re.search(r"(?P<a>단맛|단\s*거|달달한\s*거|짭짤한\s*거|짠맛)\s*(?:보다|말고)\s*(?P<b>짭짤|짭쪼름|담백|고소|달달|달콤)|(?P<c>짭짤|짭쪼름|담백|고소|달달|달콤)(?:하[고게](?=[\s,])|한\s*(?:것|거)도\s*좋|\S{0,2}\s*(?:쪽|걸로|게\s*좋))", t):
        out["flavor"] = {"짭쪼름": "짭짤"}.get(m["b"] or m["c"], m["b"] or m["c"])
    if re.search(r"차갑게|차게|식어도|안\s*데우|데우지\s*않", t):
        out["cold"] = True
    if _NO_FIRE.search(t):
        out["no_tools"] = list(dict.fromkeys([*out.get("no_tools", []), "불"]))
    if re.search(r"(?:들고|싸)\s*(?:가|갈|간)|가져\s*(?:가|갈)", t):
        out["carry"] = True
    if out.get("day_people"):       # '수요일만 셋이야' — 다른 날 인원은 그대로
        out.pop("people", None)
        out.pop("people_how", None)
    # 여러 끼니를 함께 말하면 앞세운 끼니('저녁은 …') — '아침 제한은 적용하지 마'의 아침이 아니다
    said = sorted((hit.start(), meal) for meal in MEALS if (hit := re.search(rf"(?<![가-힣]){meal}", t)))
    if said:
        out["meal"] = next((meal for _i, meal in said if re.search(rf"(?<![가-힣]){meal}(?:은|는|엔|에는)(?=\s)", t)), said[0][1])
    return out


def merge(now: dict | None, got: dict) -> dict:
    """앞서 기억한 것에 이번 말을 더한다 — 있다고 했다가 없다고 하면 뒤의 말이 이긴다."""
    m = dict(now or {})
    for key, others in (("have", ("lack", "skip", "hold")), ("lack", ("have", "skip", "hold")), ("skip", ("hold",)),
                        ("tools", ("no_tools",)), ("no_tools", ("tools",))):
        if got.get(key):
            m[key] = list(dict.fromkeys([*m.get(key, []), *got[key]]))
            for other in others:
                m[other] = [x for x in m.get(other, []) if x not in got[key]]
    if got.get("ok"):
        m["skip"] = [x for x in m.get("skip", []) if x not in got["ok"]]
    if use := [x for x in got.get("use") or [] if x not in (m.get("have") or [])]:
        m["use"] = list(dict.fromkeys([*m.get("use", []), *use]))
    m["use"] = [x for x in m.get("use") or [] if not any(x in (m.get(k) or []) for k in ("have", "lack", "skip", "hold"))]
    if not m["use"]:
        m.pop("use")
    for key in ("amount", "env"):
        if got.get(key):
            m[key] = {**(m.get(key) or {}), **got[key]}
    if m.get("only_tools") and not m.get("tools"):
        m.pop("only_tools")
    if m.get("slots") and any(got.get(k) for k in ("have", "use", "share")):      # 있는 재료를 새로 알면 다시 고른다 — 손님이 바꾼 뒤면 그대로
        m["slots"] = [d if d in (m.get("fixed") or []) else None for d in m["slots"]]
    if got.get("day_people"):
        m["day_people"] = {**(m.get("day_people") or {}), **got["day_people"]}
    for key in ("set", "main", "main_kind", "sides", "side_light", "fire_split", "texture", "no_greasy", "meals", "by_day", "days", "share", "money", "except_day",
                "carry", "no_repeat"):
        if key in got:
            m[key] = got[key]
    if got.get("no_new"):
        m["no_new"] = list(dict.fromkeys([*(m.get("no_new") or []), *got["no_new"]]))
    if got.get("lazy"):
        m["lazy"] = True
    for key in ("people", "quick", "minutes", "few", "ahead", "meal", "mild", "own_hot", "want_hot", "soup", "cold", "flavor", "skip_who", "only_tools", "tools_here", "nice"):
        if key in got:
            m[key] = got[key]
    return m


def _usable(d: dict, m: dict) -> bool:
    no = set(m.get("no_tools") or [])
    if "불" in no:
        no |= FIRE
    if m.get("only_tools"):     # '에어프라이어만 있어' — 말한 도구만
        allowed = set(m.get("tools") or [])
        allowed |= FIRE if "불" in allowed else set()
        return not d["tools"] or any(x in allowed for x in d["tools"])
    return not d["tools"] or any(x not in no for x in d["tools"])


def _fits(d: dict, m: dict) -> bool:
    """조건에 어긋나지 않는 요리 — 도구 · 없는/안 쓸 재료 · 매운맛 · 국물 · 도시락."""
    out = {*(m.get("lack") or []), *(m.get("skip") or []), *(m.get("hold") or [])}
    tags = d["tags"]
    if "nice" in tags and not m.get("nice"):      # 특별한 날 요리는 그렇게 말했을 때만
        return False
    if m.get("no_greasy"):
        from app.services.chat import meal_set

        if d["dish"] in meal_set.GREASY:
            return False
    if not _usable(d, m) or out & set(d["need"]) or (m.get("mild") and "hot" in tags):
        return False
    if m.get("flavor") == "짭짤" and d["dish"] in ("프렌치토스트", "고구마구이"):
        return False
    if m.get("soup") and "soup" not in tags or m.get("soup") is False and "soup" in tags:
        return False
    if m.get("meal") == "도시락" and "box" not in tags:
        return False
    return not (m.get("cold") and not tags & {"cold", "box"})


def menu(m: dict, n: int = 3, seen: list[str] | None = None) -> list[dict]:
    """[{'dish','got','miss','tools','tags'}] — 있는 재료가 많이 겹치고 못 쓰는 도구가 필요 없는 것."""
    have = {*(m.get("have") or []), *(m.get("use") or [])} - {*(m.get("skip") or []), *(m.get("hold") or [])}
    fits = [(i, d) for i, d in enumerate(DISHES) if _fits(d, m) and d["dish"] not in (seen or [])]
    if sum(bool(have & set(d["need"])) for _i, d in fits) >= min(n, 2):      # 거의 없을 때만 다른 재료의 요리로 채운다
        fits = [(i, d) for i, d in fits if have & set(d["need"])]
    want = {"quick": "quick", "few": "one_pot", "ahead": "ahead", "want_hot": "hot", "cold": "cold", "nice": "nice"}
    rows = []
    for i, d in fits:
        got = [x for x in d["need"] if x in have]
        miss = [x for x in d["need"] if x not in have]
        score = len(got) * 10 - len(miss) * 4 + 3 * sum(bool(m.get(k)) and tag in d["tags"] for k, tag in want.items())
        score += {"아침": 3 * ("light" in d["tags"]), "브런치": 6 * ("brunch" in d["tags"]),
                  "도시락": 2 * ("ahead" in d["tags"])}.get(m.get("meal") or "", 0)
        rows.append((-score, i, {"dish": d["dish"], "got": got, "miss": miss, "tools": _tools_for(d, m), "tags": d["tags"]}))
    rows.sort(key=lambda r: r[:2])
    out, used, later = [], set(), []
    for _s, _i, r in rows:      # 같은 재료만 쓰는 요리가 셋 다 되지 않게 — 겹치면 뒤로
        key = tuple(sorted(r["got"])) if r["got"] else r["dish"]
        (later if key in used else out).append(r)
        used.add(key)
    return (out + later)[:n]


def _tools_for(d: dict, m: dict) -> list[str]:
    no = set(m.get("no_tools") or []) | (FIRE if "불" in (m.get("no_tools") or []) else set())
    ok = [x for x in d["tools"] if x not in no]
    if m.get("tools"):      # 쓸 수 있다고 한 도구를 먼저
        said = set(m["tools"]) | (FIRE if "불" in m["tools"] else set())
        ok.sort(key=lambda x: x not in said)
    return ok[:1]


def _with_amount(x: str, m: dict) -> str:
    a = (m.get("amount") or {}).get(x)
    return f"{x} {a}" if a else x


def lines(m: dict) -> list[str]:
    """기억한 조건 — 말하지 않은 것은 적지 않는다."""
    out = []
    if m.get("meal"):
        out.append(m["meal"])
    if m.get("people"):
        out.append(f"{m['people']}명")
    if m.get("meals") and not m.get("days"):
        out.append(f"{m['meals']}{'일치' if m.get('by_day') else '끼'}")
    if m.get("days"):
        out.append("·".join(m["days"]))
    for day, k in (m.get("day_people") or {}).items():
        out.append(f"{day}만 {k}명")
    if m.get("set"):
        out.append(f"메인 {m.get('main') or m.get('main_kind') or '1가지'} + 곁들임" + (f" {m['sides']}가지" if m.get("sides") else ""))
    if m.get("no_repeat"):
        out.append("같은 요리 연속 없이")
    if m.get("side_light"):
        out.append("곁들임은 가볍게")
    if m.get("no_greasy"):
        out.append("느끼하지 않게")
    if m.get("have"):
        out.append("있는 재료: " + "·".join(_with_amount(x, m) for x in m["have"]
                                      if x not in {*(m.get("skip") or []), *(m.get("hold") or [])}))
        if out[-1] == "있는 재료: ":
            out.pop()
    if m.get("use"):
        out.append("쓰고 싶은 재료: " + "·".join(m["use"]))
    if m.get("lack"):
        out.append("없는 재료: " + "·".join(m["lack"]))
    if m.get("skip"):
        out.append("안 쓸 재료: " + "·".join(m["skip"]) + (f"({m['skip_who'].removesuffix('는').removesuffix('은')} 몫이 섞여 있음)" if m.get("skip_who") and len(m["skip"]) > 1 else f"({m['skip_who'].removesuffix('는').removesuffix('은')} 몫 때문에)" if m.get("skip_who") else ""))
    if m.get("hold"):
        out.append("쓸지 보류: " + "·".join(m["hold"]))
    if m.get("tools"):
        out.append(("쓸 도구: " if not m.get("only_tools") else "이 끼니에 쓸 도구는 " if m.get("tools_here") else "있는 도구는 ") + "·".join(m["tools"]) + ("만" if m.get("only_tools") else ""))
    if m.get("no_tools"):
        out.append("못 쓰는 것: " + "·".join("불(가스·인덕션)" if x == "불" else x for x in m["no_tools"]))
    if m.get("quick"):
        out.append(f"{m['minutes']}분 안쪽" if m.get("minutes") else "빨리")
    if m.get("no_new"):
        out.append("새로 사지 않기: " + "·".join(m["no_new"]))
    if m.get("few"):
        out.append("설거지 적게")
    if m.get("ahead"):
        out.append("미리 만들어 두기")
    if m.get("mild"):
        out.append("안 맵게" + (" (매운맛은 드실 분 것에만 따로)" if m.get("own_hot") else ""))
    elif m.get("want_hot"):
        out.append("매콤하게")
    if m.get("soup") is not None:
        out.append("국물 있게" if m["soup"] else "국물 없이")
    if m.get("flavor"):
        out.append({"담백": "담백하게", "고소": "고소하게"}.get(m["flavor"], f"{m['flavor']}한 쪽"))
    if m.get("cold"):
        out.append("데우지 않고")
    if m.get("except_day"):
        out.append(f"{m['except_day']}만 전날 준비 없이")
    if m.get("money"):
        out.append(f"예산 {m['money']}")
    out += [f"{k} {'있음' if v else '없음'}" for k, v in (m.get("env") or {}).items()]
    return out


def _why(r: dict, m: dict) -> str:
    bits = []
    if r["got"]:
        own = [x for x in r["got"] if x not in (m.get("use") or [])]
        use = [x for x in r["got"] if x not in own]
        bits += ["·".join(own) + " 있음"] * bool(own) + ["·".join(use) + " 쓰기"] * bool(use)
    if r["miss"]:
        bits.append("·".join(r["miss"]) + "만 있으면 돼요" if m.get("have") else "·".join(r["miss"]) + " 필요")
    bits.append(f"{r['tools'][0]} 하나" if r["tools"] else "불·도구 없이")
    if m.get("few") and "one_pot" in r["tags"]:
        bits.append("설거지 적은 편")
    elif m.get("ahead") and "ahead" in r["tags"]:
        bits.append("미리 해 두기 좋은 편")
    elif m.get("quick") and "quick" in r["tags"]:
        bits.append("단계가 적은 편")
    return " · ".join(bits)


def ask_next(m: dict) -> str | None:
    """빠진 것 하나만 묻는다 — 재료 > 인원 > 도구 순."""
    if not m.get("have"):
        return "집에 있는 재료를 몇 가지 알려 주시면 그걸로 맞춰 볼게요 (예: 계란이랑 두부, 김치 있어)."
    if not m.get("people"):
        return "몇 명이 드시는지 알려 주시면 고른 요리 분량을 맞춰 드릴게요."
    if not (m.get("tools") or m.get("no_tools")):
        return "못 쓰는 조리 도구가 있으면 말씀해 주세요 (예: 전자레인지 고장, 불 없이)."
    return None


BOX_KEEP = "가져가는 동안과 먹기 전까지는 차갑게 보관해 주세요."
BOX_NO_COOLER = ("보냉가방이 없으면 이동 중에 차갑게 유지되는지 제가 확인할 수 없어요. 얼린 물이나 아이스팩을 함께 넣거나, "
                 "가서 사 드시는 쪽도 생각해 보세요.")


def old_food(names: list[str]) -> str:
    """개봉일·기한을 모르는 재료 — 안전하다고도 상했다고도 말하지 않는다."""
    what = f"**{'·'.join(names)}**" if names else "그 재료"
    return (f"{what} — 지금 드셔도 되는지는 제가 확인해 드릴 수 없어요. 냄새나 겉모습만으로 괜찮다고 판단하기도 어려워요. "
            "포장의 소비기한과 개봉 후 보관 안내를 확인해 보시고, 확실하지 않으면 쓰지 않는 쪽을 권해요.")


ROOM = ("차갑게 먹어도 되는 음식이라도 **실온에 오래 둬도 되는 것은 아니에요.** "
        "먹기 전까지 냉장 보관하고, 가져가는 동안은 아이스팩과 함께 두세요. 몇 시간까지 괜찮은지는 음식과 온도에 따라 달라 제가 말씀드릴 수 없어요.")


def label(names: list[str]) -> str:
    what = "·".join(names[:1])
    return (f"네, **{what}**{'이' if (ord(what[-1]) - 0xAC00) % 28 else '가'} 들어간 것은 피하는 쪽으로 볼게요. 빵이나 가공식품은 이름만으로 알 수 없으니 "
            f"포장의 **원재료명**에서 {what}{'이' if (ord(what[-1]) - 0xAC00) % 28 else '가'} 들었는지 확인해 주세요. 제가 대신 확인한 것은 아니에요.")


def split(m: dict) -> str:
    """있는 것 · 없는 것 · 안 쓸 것 · 아직 모르는 것 — 말하지 않은 재료를 '없음'으로 적지 않는다."""
    off = {*(m.get("skip") or []), *(m.get("hold") or [])}
    said = {*(m.get("have") or []), *(m.get("lack") or []), *(m.get("use") or []), *off}
    need = [x for d in DISHES if d["dish"] in (m.get("shown") or []) for x in d["need"]]
    rows = [("쓸 수 있는 재료", [_with_amount(x, m) for x in m.get("have") or [] if x not in off]),
            ("쓰고 싶다고 하신 재료 (있는지 확인 전)", m.get("use") or []), ("없는 재료", m.get("lack") or []), ("안 쓰기로 한 재료", m.get("skip") or []),
            ("쓸지 보류한 재료", m.get("hold") or []),
            ("메뉴에 필요한데 있는지 말씀 안 하신 재료", [x for x in dict.fromkeys(need) if x not in said])]
    md = "\n".join(f"- **{k}**: {'·'.join(v)}" for k, v in rows if v)
    rest = [x for x in lines(m) if not re.match(r"있는 재료|없는 재료|쓰고 싶은|안 쓸 재료|쓸지 보류", x)]
    if not m.get("people"):
        rest.append("인원 미정")
    if m.get("plans"):      # 끼니를 여럿 정하는 중이면 끼니마다 한 줄
        rows = [" · ".join(lines(p)) + ("" if p.get("people") else " · 인원 미정") for p in [*m["plans"].values(), _plan(m)]]
        return "끼니마다 말씀하신 조건을 따로 적었어요.\n" + (md + "\n" if md else "") + "\n".join(f"- {r}" for r in rows)
    return "지금까지 말씀하신 것만 나눠 적었어요.\n" + (md + "\n" if md else "") + "- **그 밖의 조건**: " + " · ".join(rest)


def ro(w: str) -> str:
    """받침에 맞춘 '로/으로' (ㄹ 받침은 '로')."""
    return "로" if (ord(w[-1]) - 0xAC00) % 28 in (0, 8) else "으로"


def pick_note(m: dict, recipe_text: str) -> str:
    """고른 요리의 레시피 앞에 붙일 말 — 있는 재료와 양, 못 쓰는 도구가 레시피에 나오면 알린다."""
    out = []
    have = [_with_amount(x, m) for x in m.get("have") or [] if x in recipe_text or (x == "계란" and "달걀" in recipe_text)]
    if have:
        out.append(f"집에 있다고 하신 **{'·'.join(have)}**{'을' if (ord(have[-1][-1]) - 0xAC00) % 28 else '를'} 쓰는 레시피예요."
                   + (" 양이 넉넉한지는 아래 분량과 견줘 봐 주세요." if m.get("amount") else ""))
    words = {"불": r"가스|인덕션|센\s*불|중\s*불|약\s*불|중약\s*불", "팬": r"프라이팬|후라이팬|팬"}
    bad = [x for x in m.get("no_tools") or [] if re.search(words.get(x, x), recipe_text)]
    if bad:
        out.append(f"못 쓴다고 하신 **{'·'.join(bad)}** 단계가 레시피에 있어요. 그 단계는 다른 방법으로 바꿔 달라고 말씀해 주세요.")
    return " ".join(out)


def answer(m: dict, changed: str | None = None, seen: list[str] | None = None) -> tuple[str, list[str], list[dict]]:
    from app.services.chat import meal_set

    if m.get("meals") or m.get("set"):
        start_md = {"more": f"네, **{m.get('people')}명**으로 바꿨어요. ", "less": f"네, **{m.get('people')}명**으로 줄였어요. ",
                    "set": f"네, **{m.get('people')}명**으로 기억할게요. ", "facts": "네, 기억해 둘게요. ", "others": "다른 것으로 골라 봤어요. ",
                    "optional": "네, 있는 재료를 다 쓰지 않아도 되는 걸로 볼게요. ", "back": f"네, **{m.get('meal')}** 이야기로 돌아왔어요. ",
                    "share": "네, 재료가 겹치는 쪽으로 다시 골랐어요. ",
                    "drop_day": "네, 그날만 빼고 나머지는 그대로 두었어요. ",
                    "swap": "네, 그 끼니만 바꾸고 나머지는 그대로 두었어요. ",
                    "unknown_base": "처음 몇 명이었는지 몰라서 인원은 아직 바꾸지 않았어요. "}.get(changed or "", "")
        return meal_set.plan_answer(m, start_md) if m.get("meals") else meal_set.set_answer(m, start_md, seen)
    rows = menu(m, seen=seen)
    if not rows and seen:       # 더 보여 줄 것이 없으면 처음 것으로 돌아간다
        rows, changed = menu(m), "no_more"
    meal = m.get("meal") or "끼니"
    head = {"more": f"네, **{m.get('people')}명**으로 바꿨어요. ", "less": f"네, **{m.get('people')}명**으로 줄였어요. ",
            "back": f"네, **{m.get('meal')}** 이야기로 돌아왔어요. ",
            "set": f"네, **{m.get('people')}명**으로 기억할게요. ", "facts": "네, 기억해 둘게요. ",
            "optional": "네, 있는 재료를 다 쓰지 않아도 되는 걸로 볼게요. ", "others": "다른 메뉴로 골라 봤어요. ",
            "no_more": "조건에 맞는 다른 메뉴가 제 목록에는 더 없어요. 앞서 본 메뉴를 다시 보여 드릴게요. ",
            "unknown_base": "처음 몇 명이었는지 몰라서 인원은 아직 바꾸지 않았어요. 모두 몇 명인지 알려 주세요. "}.get(changed or "", "")
    cond = lines(m)
    md = head + (f"**{meal}** 메뉴를 같이 정해 볼게요." if not changed else "") \
        + (f"\n지금 기억한 조건: {' · '.join(cond)}" if cond else "")
    if rows and m.get("have") and not any(r["got"] for r in rows):
        md += "\n\n있는 재료만으로 되는 요리는 제 목록에서 찾지 못했어요. 재료를 더 준비하면 되는 메뉴예요."
    if rows:
        md += "\n\n" + "\n".join(f"{i}. **{r['dish']}** — {_why(r, m)}" for i, r in enumerate(rows, 1))
        md += "\n\n하나 고르시면 " + (f"{m['people']}명 분량으로 " if m.get("people") else "") + "레시피를 이어 드릴게요."
        if m.get("minutes"):
            md += f" 조리 시간은 제가 확인한 숫자가 없어서, {m['minutes']}분 안에 되는지는 레시피 단계를 보고 판단해 주세요."
    else:
        md += "\n\n말씀하신 조건에 맞는 요리를 제 목록에서 찾지 못했어요. 다른 재료나 쓸 수 있는 도구를 알려 주시면 다시 맞춰 볼게요."
    if m.get("meal") == "도시락" and rows:
        md += " " + (BOX_KEEP if (m.get("env") or {}).get("보냉가방") is not False else BOX_NO_COOLER)
    if m.get("no_greasy") and rows:
        md += " 느끼한 것은 싫다고 하셔서 부침·볶음밥·햄 종류는 뺐어요."
    if m.get("carry") and rows and m.get("meal") != "도시락":
        md += f" 들고 가실 거면 {BOX_KEEP} 얼마나 두어도 되는지는 음식마다 달라 제가 말씀드릴 수 없어요."
    if m.get("no_new") and rows:
        md += f" {'·'.join(m['no_new'])}{'은' if (ord(m['no_new'][-1][-1]) - 0xAC00) % 28 else '는'} 새로 사지 않는 쪽으로 볼게요. 집에 어떤 양념이 있는지는 아직 몰라서, 레시피에 필요한 것이 있는지 확인해 주세요."
    if m.get("lazy") and rows:
        md += " 만들지 않고 드시려면 밀키트나 데워 먹는 제품으로도 볼 수 있어요."
    md += money(m)
    if q := ask_next(m):
        md += "\n\n" + q
    chips = [f"{r['dish']}{ro(r['dish'])} 할게" for r in rows[:3]]
    if m.get("lazy"):
        chips.append("간편하게 데워 먹는 걸로 찾아 줘")
    return md, chips, rows


_PICK = re.compile(r"^(?:그럼\s*|음\s*|좋아\s*|오케이\s*)?(?:(?P<o>첫|두|세)\s*번째|(?P<n>[123])\s*번(?:째)?|(?P<w>[가-힣]{2,10}?))\s*"
                   r"(?:거|것|걸|게|메뉴)?\s*(?:로|으로|가|이|를|을)?\s*"
                   r"(?:할게|할게요|할래|할래요|하자|해\s*줘|해\s*주세요|먹을게|먹자|좋아|좋겠어|갈게|정했어|만들래)\s*[.!~]*$")


def pick(text: str, shown: list[str] | None) -> str | None:
    """보여 준 메뉴 중 고른 요리 — 번호나 이름."""
    if not shown:
        return None
    m = _PICK.match(_t(text))
    if not m:
        return None
    if m["o"] or m["n"]:
        i = {"첫": 0, "두": 1, "세": 2}.get(m["o"] or "", int(m["n"] or 0) - 1)
        return shown[i] if 0 <= i < len(shown) else None
    w = m["w"]
    return next((d for d in shown if w == d or (len(w) >= 2 and (w in d or d in w))), None)
