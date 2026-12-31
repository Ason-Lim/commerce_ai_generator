import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Brand } from "./components/Brand";
import { ArrowUp, ArrowRight, Plus, Sparkles, ShoppingBag, Utensils, Square, Gift, Cookie, Leaf, TrendingUp, CalendarDays, ChefHat, Lightbulb, Snowflake, Sun, MapPin, Wallet, Package, Globe, Coffee, Heart, Trophy, CloudRain, CloudSnow, LifeBuoy, type LucideIcon } from 'lucide-react';
import { SavedProvider, useSaved } from './state/saved';
import { PENDING_ASK, PENDING_HOT } from './components/TrendsPage';
import { BlockRenderer } from './components/BlockRenderer';
import { ProductDetail } from './components/ProductDetail';
import { photosFor } from './lib/foodPhotos';
import { MobileTabBar, MOBILE_TAB_H, ShelfLink, SiteFooter, SiteNav } from './components/SiteNav';
import { TrendPostPanel } from './components/TrendPost';
import { FlowStepper } from './components/FlowStepper';
import { HomeRankings } from './components/HomeRankings';
import { ChatActions, type ChatActionsValue } from './components/ChatActions';
import type { FlowStep, SendPayload } from './state/useConversation';
import type { Message } from './types';
import type { Candidate, TrendPostRef } from './types/blocks';
import { answerFeedbackSignal, API_MODE, logCardsSeen, sendChat } from './api/client';
import { pageTitle } from './lib/pageTitle';
import { BusyStatus } from './components/BusyStatus';
import { ChatRail } from './components/ChatRail';
import { ShoppingPanel, type PanelEntry } from './components/ShoppingPanel';
import { rememberSession, rememberViewed, useBasket } from './state/shelf';
import { RecentViewed } from './components/RecentViewed';
import { patchIngredientCards } from './lib/ingredientCard';
import { BUSY_TIMEOUT_MS, TIMEOUT_MESSAGE, busyKind, openingFor, openingHold, OPENING_NEUTRAL, type BusyKind } from './lib/busyStages';

// ── 홈 화면 예시 질문: src/data/trend_examples_YYYY-MM-DD.json 중 최신 파일을 읽는다 ──
// 파일은 commerce_ai_generator/scripts/update_trend_examples.py가 매일 10시에 만든다.
// 2026-11-04: 운영 화면은 빌드 때 넣은 파일에 머물지 않도록, 열릴 때 /api/trend-examples 로 그날 파일을 다시 받는다
// (받지 못하면 빌드 때 넣은 최신 파일 → 기본 예시 순으로 쓴다)
type TrendExample = { category: string; icon?: string; keyword?: string; question: string; note?: string; /** 카드에 보일 짧은 제목 (없으면 question) */ title?: string };
type Example = { icon: LucideIcon; label: string; /** 누르면 보내는 질문 */ text: string; /** 카드에 보이는 짧은 제목 — 없으면 text */ title?: string; note: string; /** 음식 참고 이미지 (2026-12-22) — 이름이 맞는 사진만 (2026-12-28) */ photo?: string | null; /** 사진이 없을 때 글씨로 적을 식품 이름 */ keyword?: string };

// 2026-11-22 (3-C): 하루 4칸 — 지금 오르는(TrendingUp)·때·행사(CalendarDays)·오늘의 생활(ChefHat/Snowflake/Sun)·알뜰·발견(Lightbulb)
// 2026-12-01: 칸 안 배지(산지·제철·알뜰 장보기·보관·활용·해외 직구·주말 식탁·기념일·오늘 경기·눈·비) — app/services/trends/card_plan.py
const ICONS: Record<string, LucideIcon> = { Gift, Cookie, Utensils, Leaf, ShoppingBag, TrendingUp, CalendarDays, ChefHat, Lightbulb, Snowflake, Sun, MapPin, Wallet, Package, Globe, Coffee, Heart, Trophy, CloudRain, CloudSnow, Sparkles };

const FALLBACK_ROWS: Example[] = [
    { icon: Gift, label: '선물용', text: '부모님 선물로 좋은 식품 추천해줘', note: '예산에 맞춰서' },
    { icon: Cookie, label: '간식/디저트', text: '두바이 쫀득쿠키 추천해줘', note: '가격과 구성을 견줘서', keyword: '쿠키' },
    { icon: Utensils, label: '레시피/요리', text: '파스타 레시피로 장보기', note: '있는 재료는 빼고, 필요한 만큼', keyword: '파스타' },
    { icon: Leaf, label: '캠핑', text: '캠핑 갈 때 챙길 먹거리 추천해줘', note: '보관과 조리 방법까지 함께', keyword: '등심' }
];
const FALLBACK_PHOTOS = photosFor(FALLBACK_ROWS);
const FALLBACK_EXAMPLES: Example[] = FALLBACK_ROWS.map((r, i) => ({ ...r, photo: FALLBACK_PHOTOS[i] }));

const trendFiles = import.meta.glob<TrendExample[]>('./data/trend_examples_*.json', { eager: true, import: 'default' });

// 정상 파일: 질문이 3개 이상이고 키워드가 서로 겹치지 않는 파일 (같은 키워드만 반복된 파일은 건너뜀)
function isUsable(rows: unknown): rows is TrendExample[] {
    if (!Array.isArray(rows) || rows.length < 3) return false;
    const ok = rows.filter(r => r && typeof r.question === 'string' && r.question.trim() && typeof r.category === 'string');
    const keys = new Set(ok.map(r => (r.keyword || r.question).trim()));
    return ok.length >= 3 && keys.size === ok.length;
}

type ExampleSet = { examples: Example[]; date: string | null; /** 저녁 6시~새벽 2시의 야식 카드 (2026-12-31) */ night?: boolean };

/** 카드 아래 한 줄 — 위 배지와 같은 말은 뺀다 ('보관·활용 · 신선 보관' → '신선 보관') */
const noteOf = (r: TrendExample): string => {
    const parts = (r.note ?? '').split(' · ').map(x => x.trim()).filter(x => x && x !== r.category);
    return parts.join(' · ') || (r.keyword ? `급상승 키워드 · ${r.keyword}` : '');
};

function toExamples(rows: TrendExample[], day: string | null): ExampleSet {
    const date = day?.match(/(\d{4})-(\d{2})-(\d{2})/);
    const photos = photosFor(rows.slice(0, 4));
    return {
        date: date ? date[0] : null,
        examples: rows.slice(0, 4).map((r, i) => ({
            icon: ICONS[r.icon ?? ''] ?? ShoppingBag,
            label: r.category,
            text: r.question.trim(),
            title: typeof r.title === 'string' && r.title.trim() ? r.title.trim() : undefined,
            note: noteOf(r),
            photo: photos[i],
            keyword: r.keyword,
        })),
    };
}

function loadExamples(): ExampleSet {
    const paths = Object.keys(trendFiles).sort().reverse(); // 파일명 날짜 기준 최신순
    for (const path of paths) {
        const rows = trendFiles[path];
        if (isUsable(rows)) return toExamples(rows, path);
    }
    return { examples: FALLBACK_EXAMPLES, date: null };
}

const BUILT_EXAMPLES = loadExamples();

/** 서버의 그날 예시 (빌드 없이 매일 바뀜). 형식이 맞을 때만 쓴다 */
function useLiveExamples(): ExampleSet {
    const [set, setSet] = useState<ExampleSet>(BUILT_EXAMPLES);
    useEffect(() => {
        if (API_MODE === 'mock') return;
        const ctl = new AbortController();
        let timer: number | undefined;
        let next = 0;       // 낮·저녁 카드가 바뀌는 시각 (서버가 알려 준다)
        const load = () => fetch('/api/trend-examples', { signal: ctl.signal })
            .then(r => (r.ok ? r.json() : null))
            .then((d: { date?: string; items?: unknown; part?: string; next?: string } | null) => {
                const night = d?.part === 'night';      // 자정이 지나면 전날 밤 날짜라 빌드 날짜보다 앞설 수 있다
                if (d && typeof d.date === 'string' && isUsable(d.items) && (night || !BUILT_EXAMPLES.date || d.date >= BUILT_EXAMPLES.date)) {
                    setSet({ ...toExamples(d.items, d.date), night });
                }
                next = d?.next ? Date.parse(d.next) || 0 : 0;
                window.clearTimeout(timer);
                if (next > Date.now()) timer = window.setTimeout(load, next - Date.now() + 1000);
            })
            .catch(() => { /* 빌드 때 넣은 예시 그대로 */ });
        // 화면을 꺼 두면 타이머가 멈춘다 — 다시 볼 때 바뀔 시각이 지났으면 새로 받는다
        const seen = () => { if (document.visibilityState === 'visible' && next && Date.now() >= next) void load(); };
        document.addEventListener('visibilitychange', seen);
        void load();
        return () => { ctl.abort(); window.clearTimeout(timer); document.removeEventListener('visibilitychange', seen); };
    }, []);
    return set;
}


// 화면 안에서만 쓰는 메시지 key. crypto.randomUUID 는 HTTPS·localhost(보안 컨텍스트)에서만 있어서
// 같은 Wi‑Fi의 http://192.168.x.x 접속이나 오래된 인앱 브라우저에서는 없다 → 렌더 중 오류로 화면 전체가 비었다.
let idSeq = 0;
const newId = (): string =>
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID()
        : `m${Date.now().toString(36)}-${(idSeq += 1)}-${Math.random().toString(36).slice(2, 8)}`;

// 대화 세션 id 를 이 브라우저에 기억해 새로고침·재접속해도 서버에 저장된 레시피 기록(남은 양·부족 답변)을 이어 쓴다.
// 화면의 지난 메시지는 이 탭 동안만 sessionStorage 로 되살린다(아래 MSG_KEY). '새 대화'를 누르면 지운다. 저장소가 막힌 브라우저에서는 그냥 새 세션.
const SESSION_KEY = 'ai-food-chat-session';
/** 대화 중 보내기·중단 버튼 */
const ROUND = 'grid h-9 w-9 shrink-0 place-items-center rounded-full bg-accent text-onAccent transition hover:opacity-90 disabled:opacity-40';
const PROMPT_MAX = 120;   // 휴대폰 한 줄 입력창이 늘어나는 끝 (약 네 줄, 그 뒤로는 안에서 넘김)
const loadSession = (): string | null => { try { return window.localStorage.getItem(SESSION_KEY); } catch { return null; } };
const saveSession = (sid: string | null) => {
    try { if (sid) window.localStorage.setItem(SESSION_KEY, sid); else window.localStorage.removeItem(SESSION_KEY); } catch { /* 기억 못 해도 동작에는 지장 없음 */ }
};

// 2026-12-10 사용자: 새로고침하면 대화 화면이 사라졌다(첫 화면으로) — 이 탭에서 본 답을 sessionStorage 에 두고 되살린다.
// 탭을 닫으면 지워지고(sessionStorage), 같은 대화 번호일 때만 되살린다. 각 답은 받은 그대로(나중 상태로 다시 그리지 않음).
// 상세 이미지 글자 읽기(detail_read) 답은 저장하지 않는다(읽은 값 저장 안 함 결정). 최근 60개까지.
const MSG_KEY = 'ai-food-chat-messages';
const NETWORK_MESSAGE = '서버에 연결하지 못했어요. 인터넷 연결이 잠시 끊겼거나 서버가 다시 켜지는 중일 수 있어요.';
/** 2026-12-29 문의·도매 안내 — 정해 둔 글이라 'AI 식품 추천' 대신 '문의 도우미'로 적는다 */
const HELP_STAGE = /^domain_(affiliate|inquiry|wholesale)$/;
const NO_KEEP_STAGES = new Set(['detail_read']);
const loadMessages = (sid: string | null): Message[] => {
    if (!sid) return [];
    try {
        const raw = window.sessionStorage.getItem(MSG_KEY);
        const got = raw ? JSON.parse(raw) as { sid?: string; messages?: Message[] } : null;
        return got && got.sid === sid && Array.isArray(got.messages) ? got.messages : [];
    } catch { return []; }
};
const saveMessages = (sid: string | null, messages: Message[]) => {
    try {
        if (!sid || messages.length === 0) { window.sessionStorage.removeItem(MSG_KEY); return; }
        let keep = messages.filter(m => !(m.role === 'assistant' && m.stage && NO_KEEP_STAGES.has(m.stage))).slice(-60);
        for (;;) {
            try { window.sessionStorage.setItem(MSG_KEY, JSON.stringify({ sid, messages: keep })); return; }
            catch { if (keep.length <= 2) return; keep = keep.slice(Math.ceil(keep.length / 2)); }   // 저장 공간이 모자라면 오래된 것부터
        }
    } catch { /* 저장소 막힘 — 새로고침하면 첫 화면 (예전과 같음) */ }
};

/** 모바일 폭(sm 미만) — 아래 탭 바가 보이는 폭과 같다 */
function useIsMobile(): boolean {
    const q = '(max-width: 639px)';
    const [m, setM] = useState(() => typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia(q).matches);
    useEffect(() => {
        if (!window.matchMedia) return;
        const mq = window.matchMedia(q);
        const on = () => setM(mq.matches);
        mq.addEventListener?.('change', on);
        return () => mq.removeEventListener?.('change', on);
    }, []);
    return m;
}

/** 첫 화면 카드가 절반 이상 1초 넘게 보이면 한 번 센다 (2026-12-28) — 휴대폰은 옆으로 넘겨야 보이는 카드가 있다. 첫 화면을 열 때마다 새로 센다 */
function useCardsSeen(examples: Example[], home: boolean) {
    const row = useRef<HTMLDivElement>(null);
    useEffect(() => {
        if (!home || !row.current || typeof IntersectionObserver === 'undefined') return;
        const timers = new Map<Element, number>();
        const watch = new IntersectionObserver(entries => entries.forEach(e => {
            window.clearTimeout(timers.get(e.target));
            if (e.isIntersecting) timers.set(e.target, window.setTimeout(() => {
                watch.unobserve(e.target);
                logCardsSeen([(e.target as HTMLElement).dataset.card ?? '']);
            }, 1000));
        }), { threshold: 0.5 });
        row.current.querySelectorAll('[data-card]').forEach(el => watch.observe(el));
        return () => { watch.disconnect(); timers.forEach(t => window.clearTimeout(t)); };
    }, [examples, home]);
    return row;
}

export default function ChatWindow() {
    const { examples, date: examplesDate, night } = useLiveExamples();
    const mobile = useIsMobile();
    const promptBox = useRef<HTMLTextAreaElement>(null);
    const [messages, setMessages] = useState<Message[]>(() => loadMessages(loadSession()));
    // 2026-11-04: 네이버 쇼핑커넥트 상품이 실제로 보였을 때만 하단 고지에 네이버 수수료 문구를 붙인다
    const hasConnect = useMemo(() => messages.some(m => (m.blocks ?? []).some(b =>
        b.type === 'product_list' && b.data.items.some(it => it.affiliate_program === '네이버 쇼핑커넥트'))), [messages]);
    const [input, setInput] = useState('');
    const [sessionId, setSessionIdState] = useState<string | null>(loadSession);
    const setSessionId = (sid: string | null) => { setSessionIdState(sid); saveSession(sid); rememberSession(sid); };
    useEffect(() => { saveMessages(sessionId, messages); }, [sessionId, messages]);
    // 2026-12-11: 되살린 대화의 마지막이 답을 받지 못한 질문이면(보내는 중 끊김·새로고침) [다시 시도]를 보인다 — 저절로 보내지 않음
    useEffect(() => {
        const last = messages[messages.length - 1];
        if (last && last.role === 'user' && last.text && !busy) {
            setError('이 질문의 답을 받지 못했어요.');
            setFailed({ payload: { message: last.text }, text: last.text });
        }
        // 처음 화면을 열 때 한 번만
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);
    const [busy, setBusy] = useState(false);
    const [waitKind, setWaitKind] = useState<BusyKind>('shopping');
    const [opening, setOpening] = useState(OPENING_NEUTRAL);   // 기다리는 첫 문구 (2026-12-17)
    // 2026-11-16: 부족한 재료 장보기 칸 — 재료별 상품 (새 메시지를 쌓지 않는다)
    // 2026-11-22 (3-B): 브라우저에 두고 '내 보관함'과 같은 내용 — '새 대화'를 눌러도 남는다
    const [basket, setBasket] = useBasket();
    // 2026-11-20: 첫 화면 '오늘의 트렌드' 줄은 뺐다 — 트렌드 글은 위쪽 '트렌드 글' 메뉴에서 본다.
    const [error, setError] = useState('');
    // 2026-12-08 GPT 검토: 실패해도 대화 조건(서버 세션)은 그대로 — 같은 질문을 말풍선 없이 다시 보내는 '다시 시도'
    const [failed, setFailed] = useState<{ payload: SendPayload; text?: string } | null>(null);
    const [detail, setDetail] = useState<Candidate | null>(null);
    // 2026-12-17: 카드의 [이 상품 질문]으로 고른 상품 — 새 상품 목록이 나오거나 ×·새 대화를 누르면 풀린다
    const [about, setAbout] = useState<{ key: string; title: string } | null>(null);
    const [trendPost, setTrendPost] = useState<TrendPostRef | null>(null);
    const [purchasing, setPurchasing] = useState(false);
    const controller = useRef<AbortController | null>(null);
    const locked = useRef(false);
    // 레시피 대화 중에는 입력 안내를 레시피 질문으로 (첫 화면·쇼핑 대화는 그대로)
    const lastStage = [...messages].reverse().find(m => m.role === 'assistant')?.stage ?? '';
    const inRecipe = lastStage.startsWith('recipe');
    // 2026-12-16: 조리 상담은 상품 고르기 단계가 아니다 — '5/5 구매 연결' 대신 '조리 상담', 입력 안내도 조리 상태로
    const inCooking = /^(cooking_tip|cook_|guard_cook)/.test(lastStage);
    const playing = lastStage === 'guess';      // '내 마음을 맞춰봐' 놀이 중 (2026-12-17)
    // 2026-11-23 운영: 닭백숙에서 담은 '닭'이 같은 대화의 절임배추 질문 아래에도 펼쳐졌다 →
    // 상품째 펼치는 건 이 대화에서 담았고 지금 레시피 이야기 중일 때만. 그 밖에는 재료 이름과 보관함 링크 한 줄.
    // 2026-12-07 GPT 검토: 인절미 딸기 레시피 화면에 앞서 담은 '장어 통조림'을 펼치고 상품까지 찾았다 —
    // 이 대화에서 담았고(대화 표시 없는 옛 기록은 제외) 지금 보이는 레시피의 재료일 때만 펼친다
    const recipeNames = (() => {
        const last = [...messages].reverse().find(m => m.role === 'assistant' && (m.blocks ?? []).some(b => b.type === 'recipe_card'));
        const card = last?.blocks?.find(b => b.type === 'recipe_card');
        if (!card || card.type !== 'recipe_card') return new Set<string>();
        return new Set([...card.data.ingredients.map(i => i.name), ...card.data.extra_ingredients.map(i => i.name)].map(n => n.replace(/\s+/g, '')));
    })();
    const thisBasket = inRecipe
        ? basket.filter(e => e.sessionId === sessionId && recipeNames.has(e.ingredient.replace(/\s+/g, '')))
        : [];
    const header = useRef<HTMLElement>(null);
    const footer = useRef<HTMLElement>(null);
    const answer = useRef<HTMLElement>(null);

    const helping = HELP_STAGE.test(lastStage);  // 문의·도매 안내는 상품 고르기 단계가 아니다 (2026-12-29)
    // 대화 진행 상태로 현재 단계 추정: 입력 → 조건 확인 → 후보 비교 → 상품 판단 → 구매 연결
    const step: FlowStep = (() => {
        if (detail) return purchasing ? 5 : 4;
        if (!messages.length) return 1;
        if (busy) return 2;
        const assistantTurns = messages.filter(m => m.role === 'assistant').length;
        if (assistantTurns <= 1) return 3;
        if (assistantTurns === 2) return 4;
        return 5;
    })();

    // 사용자가 (응답을 기다리는 동안) 위로 올라가 읽고 있는지 — 스크롤할 때만 갱신
    const following = useRef(true);
    const autoUntil = useRef(0);   // 자동 스크롤(부드러운 이동) 중에 생기는 scroll 이벤트는 사용자 동작으로 보지 않는다
    const scrollToY = (top: number, smooth = true) => {
        autoUntil.current = Date.now() + 1000;
        window.scrollTo(smooth ? { top, behavior: 'smooth' } : { top });
    };
    useEffect(() => {
        const onScroll = () => {
            if (Date.now() < autoUntil.current) return;
            following.current = document.documentElement.scrollHeight - window.innerHeight - window.scrollY < 120;
        };
        // 휠·터치·스크롤 키는 사용자 동작 — 진행 중인 자동 스크롤보다 우선한다.
        // 입력창에서 누른 키(Enter 전송 포함)는 스크롤 동작이 아니므로 제외한다.
        const userMoved = () => { autoUntil.current = 0; };
        const SCROLL_KEYS = new Set(['PageUp', 'PageDown', 'ArrowUp', 'ArrowDown', 'Home', 'End', ' ']);
        const onKey = (e: KeyboardEvent) => {
            const el = e.target as HTMLElement | null;
            const editing = !!el && (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT' || el.isContentEditable);
            if (!editing && SCROLL_KEYS.has(e.key)) userMoved();
        };
        window.addEventListener('scroll', onScroll, { passive: true });
        window.addEventListener('wheel', userMoved, { passive: true });
        window.addEventListener('touchmove', userMoved, { passive: true });
        window.addEventListener('keydown', onKey);
        return () => {
            window.removeEventListener('scroll', onScroll);
            window.removeEventListener('wheel', userMoved);
            window.removeEventListener('touchmove', userMoved);
            window.removeEventListener('keydown', onKey);
        };
    }, []);

    // 자동 스크롤 — 문서(window) 스크롤 하나만 기준으로 삼는다.
    // · 첫 화면/새 대화: 맨 위
    // · 질문 전송·응답 대기·오류: 문서 맨 끝 (sticky 입력창은 문서 흐름 안에 있어 맨 끝이면 아무것도 가리지 않는다)
    // · 새 답변: 헤더~입력창 사이에 다 들어오면 맨 끝, 길면 답변 시작을 헤더 바로 아래에 맞춰 처음부터 읽게 한다
    // · 단, 기다리는 동안 사용자가 위로 올라가 읽고 있었으면 새 답변이 와도 위치를 옮기지 않는다
    useEffect(() => {
        if (!messages.length) { scrollToY(0, false); return; }
        const end = () => document.documentElement.scrollHeight - window.innerHeight;
        const last = messages[messages.length - 1];
        const el = answer.current;
        if (last.role === 'user') following.current = true;   // 방금 보낸 질문은 늘 보여 준다
        else if (!following.current) return;
        if (last.role === 'assistant' && !busy && !error && el) {
            const headerH = header.current?.offsetHeight ?? 0;
            const footerH = footer.current?.offsetHeight ?? 0;
            const rect = el.getBoundingClientRect();
            if (rect.height > window.innerHeight - headerH - footerH) {
                scrollToY(Math.min(rect.top + window.scrollY - headerH - 16, end()));
                return;
            }
        }
        scrollToY(end());
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [messages, busy, error]);
    useEffect(() => () => controller.current?.abort(), []);
    // '지금 뜨는 식품'에서 '추천 상품 보기'를 누르고 돌아왔을 때 — 그 상품을 한 번만 물어본다 (2026-10-31)
    useEffect(() => {
        let ask: string | null = null;
        let seenHot = 0;      // 2026-12-21: '지금 뜨는 식품' 입력창에서 물었으면 보이던 식품 수
        try {
            ask = sessionStorage.getItem(PENDING_ASK);
            seenHot = Number(sessionStorage.getItem(PENDING_HOT)) || 0;
            sessionStorage.removeItem(PENDING_ASK);
            sessionStorage.removeItem(PENDING_HOT);
        } catch { /* 저장소 막힘 */ }
        if (ask) void send({ message: ask, ...(seenHot > 0 ? { seen_hot: seenHot } : {}) });
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // 트렌드 글 페이지의 '이 주제 더 물어보기'(/?ask=…) — 입력창에 질문만 채워 둔다. 자동으로 보내지 않는다 (2026-11-17)
    useEffect(() => {
        try {
            const url = new URL(window.location.href);
            const ask = (url.searchParams.get('ask') || '').trim().slice(0, 80);
            if (!ask) return;
            // 2026-12-03 질문 칩·직접 입력(send=1)은 고객이 고른 질문이라 바로 보낸다. 그 밖엔 입력창에만 채워 둔다
            if (url.searchParams.get('send') === '1') void send({ message: ask });
            else setInput(ask);
            url.searchParams.delete('ask');
            url.searchParams.delete('send');
            window.history.replaceState(null, '', url.pathname + url.search + url.hash);
        } catch { /* 주소를 못 읽으면 그대로 */ }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // 브라우저 탭 제목: 첫 화면은 'AI 식품 추천', 세부 화면은 영어 화면명을 앞에 붙인다
    useEffect(() => {
        const last = [...messages].reverse().find(m => m.role === 'assistant');
        const asked = [...messages].reverse().find(m => m.role === 'user');
        document.title = pageTitle({ hasMessages: messages.length > 0, detailOpen: !!detail, purchasing, stage: last?.stage, blocks: last?.blocks,
                                     question: asked?.text });
    }, [messages, detail, purchasing]);

    // 자연어 메시지 · 칩 · 조건 선택(answers) 모두 이 함수로 서버에 보낸다
    async function send(payload: SendPayload, userText?: string, retry = false) {
        if (locked.current) return;
        if (!payload.message?.trim() && !payload.chip && !payload.answers) return;
        locked.current = true;
        setBusy(true);
        setError('');
        setFailed(null);
        // 2026-12-10: 요청 번호 — 다시 시도는 앞 번호 그대로 (서버가 같은 요청을 한 번만 처리하고 같은 답을 돌려줌)
        const req: SendPayload = retry && payload.message_id ? payload : { ...payload, message_id: newId() };
        // 첫 화면에서 보낸 질문은 손님이 볼 수 없는 지난 레시피에 이어 읽히지 않게 (2026-11-12 '4인분' → 지난 레시피 인분 답변)
        const fresh = messages.length === 0;
        const shown = userText ?? payload.message?.trim();
        if (shown && !retry) setMessages(prev => [...prev, { id: newId(), role: 'user', text: shown }]);
        // 2026-11-12: 레시피는 작성 + 다른 AI 검토로 30초를 넘길 수 있다 — 종류별 안내 문구와 기다리는 시간
        // 2026-12-07: 레시피 확인 질문('딸기를 감싼 떡인가요?')에 답하면 서버가 레시피를 새로 만든다 — 쇼핑(30초)이 아니라 레시피만큼 기다린다
        const kind = lastStage === 'recipe_ai_question' || lastStage === 'recipe_clarify'
            // 2026-12-21: 끼니 메뉴를 고르면('두부부침으로 할게'·'둘 다 할래') 서버가 레시피를 연다
            || (lastStage?.startsWith('meal_') && /할게|할래|하자|골라|정해/.test(shown || payload.message || ''))
            ? 'recipe' : busyKind(shown || payload.message || payload.chip);
        setWaitKind(kind);
        // '내 마음을 맞춰봐' 놀이 중의 짧은 답('바삭한 거')은 상품을 찾는 말이 아니다 (2026-12-17)
        const shortAnswer = playing && !/찾아|추천/.test(shown || payload.message || '');
        const first = payload.about || shortAnswer ? OPENING_NEUTRAL : openingFor(shown || payload.message || payload.chip);
        setOpening(first);
        const startedAt = Date.now();
        const current = new AbortController();
        controller.current = current;
        const timeout = window.setTimeout(() => current.abort('timeout'), BUSY_TIMEOUT_MS[kind]);
        try {
            await recordChain.current;   // 재료 행 기록이 남아 있으면 먼저 끝낸다 (기록 전 상태로 상품을 찾지 않게)
            const response = await sendChat({ session_id: sessionId, ...req, ...(fresh ? { fresh: true } : {}) }, current.signal);
            const hold = openingHold(kind, first, Date.now() - startedAt);
            if (hold > 0) await new Promise(done => window.setTimeout(done, hold));
            if (current.signal.aborted) return;
            setSessionId(response.session_id);
            setMessages(prev => [...prev, { id: newId(), role: 'assistant', blocks: response.blocks, stage: response.stage }]);
            if (response.blocks.some(b => b.type === 'product_list')) setAbout(null);
        } catch (e) {
            if (current.signal.reason !== 'cancelled') {
                // 2026-12-11 사용자: 'Failed to fetch'(영문 브라우저 오류)가 그대로 보였다 — 서버에 닿지 못한 경우는 우리 말로
                setError(current.signal.aborted ? TIMEOUT_MESSAGE[kind]
                    : e instanceof TypeError ? NETWORK_MESSAGE
                    : e instanceof Error ? e.message : '응답 오류');
                setFailed({ payload: req, text: shown });
            }
        } finally {
            clearTimeout(timeout);
            locked.current = false;
            setBusy(false);
            controller.current = null;
        }
    }

    // 2026-12-15 사용자 화면 영상: 레시피 카드 재료 행 버튼은 기록만 한다 — 말풍선·전체 잠금·화면 이동·상품 검색 없음.
    // 여러 번 빠르게 눌러도 서버 기록 순서가 꼬이지 않게 한 줄로 보낸다 (send 도 남은 기록을 기다린 뒤 보낸다)
    const recordChain = useRef<Promise<boolean>>(Promise.resolve(true));
    function record(payload: SendPayload, ingredient?: string): Promise<boolean> {
        const run = async (): Promise<boolean> => {
            try {
                const response = await sendChat({ session_id: sessionId, ...payload, record_only: true, message_id: newId() });
                setSessionId(response.session_id);
                if (ingredient) setBasket(prev => prev.filter(e => e.ingredient !== ingredient));
                // 기록 답(알림 한 줄)은 재료 행이 대신 보여 준다. 기록이 아닌 답(저장 실패·되묻기)만 대화에 붙인다
                const card = response.ingredient_card;
                if (card) setMessages(prev => patchIngredientCards(prev, card));
                if (response.stage === 'dish_unread') {      // 양을 읽지 못함 — 아무것도 기록하지 않았다
                    setError("양을 읽지 못했어요. '종이컵 반', '밥숟가락 하나', '한 줌', '300g'처럼 적어 주세요.");
                    return false;
                }
                setError('');
                if (!/^(recipe_(judgement|stock)|dish_(have|fix|exclude|update)$)/.test(response.stage ?? ''))
                    setMessages(prev => [...prev, { id: newId(), role: 'assistant', blocks: response.blocks, stage: response.stage }]);
                return true;
            } catch (e) {
                setError(e instanceof TypeError ? NETWORK_MESSAGE : '재료 상태를 기록하지 못했어요. 다시 눌러 주세요.');
                return false;
            }
        };
        const p = recordChain.current.then(run, run);
        recordChain.current = p;
        return p;
    }

    // 말풍선 없이 보내고 답을 장보기 칸에 담는다 ('부족해요'·'없어요'), cancel 이면 칸에서 뺀다 ('충분해요')
    async function shop(payload: SendPayload, ingredient: string, cancel = false) {
        if (locked.current) return;
        locked.current = true;
        setBusy(true);
        setError('');
        setWaitKind('shopping');
        setOpening(OPENING_NEUTRAL);
        const current = new AbortController();
        controller.current = current;
        const timeout = window.setTimeout(() => current.abort('timeout'), BUSY_TIMEOUT_MS.shopping);
        try {
            const response = await sendChat({ session_id: sessionId, ...payload }, current.signal);
            if (current.signal.aborted) return;
            setSessionId(response.session_id);
            if (cancel) {
                setBasket(prev => prev.filter(e => e.ingredient !== ingredient));
            } else if (response.panel) {
                const entry: PanelEntry = {
                    ingredient: response.panel.ingredient || ingredient,
                    mode: response.panel.mode,
                    blocks: response.blocks.filter(b => b.type !== 'notice'),
                    sessionId: response.session_id,
                };
                setBasket(prev => [...prev.filter(e => e.ingredient !== entry.ingredient), entry]);
            } else {
                // 장보기로 담지 못한 답(저장 실패·다시 확인 등)은 평소처럼 대화에 보인다
                setMessages(prev => [...prev, { id: newId(), role: 'assistant', blocks: response.blocks, stage: response.stage }]);
            }
        } catch (e) {
            if (current.signal.reason !== 'cancelled')
                setError(current.signal.aborted ? TIMEOUT_MESSAGE.shopping : e instanceof Error ? e.message : '응답 오류');
        } finally {
            clearTimeout(timeout);
            locked.current = false;
            setBusy(false);
            controller.current = null;
        }
    }

    function submit(value: string, card = false) {
        const text = value.trim();
        if (!text || locked.current) return;
        setInput('');
        void send({ message: text, ...(about ? { about: about.key } : {}), ...(card ? { card: true } : {}) }, text);
    }

    // 옆 칸 '물어본 것' — 그 질문을 머리줄 바로 아래로 (사용자가 옮긴 것으로 보아, 새 답이 와도 자리를 지킨다)
    const questions = useMemo(() => messages.flatMap(m => (m.role === 'user' && m.text ? [{ id: m.id, text: m.text }] : [])), [messages]);
    const goQuestion = (id: string) => {
        const el = [...document.querySelectorAll<HTMLElement>('[data-msg]')].find(x => x.dataset.msg === id);
        if (!el) return;
        autoUntil.current = 0;
        window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - (header.current?.offsetHeight ?? 0) - 16, behavior: 'smooth' });
    };

    const closeDetail = useCallback(() => { setDetail(null); setPurchasing(false); }, []);
    const closeTrendPost = useCallback(() => setTrendPost(null), []);

    // 블록 컴포넌트(칩·조건 선택·상품 카드)가 쓰는 동작
    const actions: ChatActionsValue = useMemo(() => ({
        send: (payload, userText) => void send(payload, userText),
        shop: (payload, ingredient, cancel) => void shop(payload, ingredient, cancel),
        record: (payload, ingredient) => record(payload, ingredient),
        basket: basket.map(e => e.ingredient),
        openDetail: c => {
            setDetail(c); setPurchasing(false);
            // 2026-11-23 최근 본 상품 — 서버가 정한 고정 이동 주소(/go/{세션}/k/{키})가 있을 때만 (이 브라우저에만)
            if (c.goPath && /^\/go\/[^/]+\/k\//.test(c.goPath)) rememberViewed({ key: c.goPath, title: c.title, image: c.image, href: c.goPath, pid: /쿠팡|coupang/i.test(c.mall || '') ? c.pid : null });
        },
        askAbout: c => {
            if (!c.cardKey) return;
            const key = c.cardKey;
            setAbout(prev => prev?.key === key ? null : { key, title: c.title.replace(/\[[^\]]*\]\s*/g, '').trim() || c.title });
            document.getElementById('prompt')?.focus({ preventScroll: true });
        },
        aboutKey: about?.key ?? null,
        openTrendPost: p => setTrendPost(p),
        busy,
        sessionId,
        askFeedback: signal => {
            if (!sessionId) return;
            void answerFeedbackSignal(sessionId, signal).then(r => {
                if (r.ask && r.block) setMessages(prev => [...prev, { id: newId(), role: 'assistant', blocks: [r.block!], stage: 'answer_feedback' }]);
            });
        },
    }), [busy, sessionId, basket, about]);

    // 2026-12-22: 첫 화면의 할 일은 질문 하나 — 입력창을 제목 바로 아래에 두고, 대화가 시작되면 예전처럼 화면 아래에 붙인다.
    // 2026-12-30 사용자: 개인정보·AI 기본법 고지는 입력창에 붙이지 않고 화면 맨 아래(SiteFooter) 한 곳에만 둔다.
    const home = messages.length === 0;
    const cardRow = useCardsSeen(examples, home);
    // 첫 질문을 보내면 입력창이 아래로 옮겨 가 커서가 풀린다 — PC에서는 이어서 바로 적을 수 있게 돌려준다 (휴대폰은 자판이 답을 가려 두지 않음)
    const wasHome = useRef(home);
    useEffect(() => {
        if (wasHome.current && !home && !mobile && document.activeElement === document.body) document.getElementById('prompt')?.focus({ preventScroll: true });
        wasHome.current = home;
    }, [home, mobile]);
    // 2026-12-22: 휴대폰 대화 중에는 한 줄 입력창 — 입력창과 안내 글이 화면 4분의 1을 넘게 차지해 상품 카드를 가렸다.
    // 쓰는 만큼 늘어난다. 나머지 안내(광고 고지·확인 안내·링크)는 지우지 않고 대화 끝에 둔다.
    const compact = mobile && !home;
    useLayoutEffect(() => {
        const el = promptBox.current;
        if (!el) return;
        el.style.height = '';
        if (compact) {
            el.style.height = 'auto';
            el.style.height = `${Math.min(el.scrollHeight, PROMPT_MAX)}px`;
        }
    }, [input, compact]);
    const hint = about ? ['예: 이거 사도 돼?', '예: 이거 사도 돼? · 양은 얼마나 돼? · 보관은?']
        : inCooking ? ['지금 상태나 궁금한 점', '지금 상태나 궁금한 점을 말해 주세요']
        : playing ? ['힌트나 음식 이름', '힌트나 음식 이름을 편하게 말해 주세요']
        : inRecipe ? ['재료나 만드는 방법', '재료나 만드는 방법을 물어보세요']
        : ['조건이나 궁금한 점', '어떤 상품을 찾으세요? 예산과 원하는 조건을 알려주세요.'];
    // 수수료를 받는다는 말은 접지 않는다 — 접는 것은 덧붙인 설명뿐이다 (2026-12-23)
    const affiliateFee = <>쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 제공받습니다.{hasConnect && ' 네이버 쇼핑커넥트 링크로 구매하셔도 수수료를 제공받습니다.'}</>;
    const affiliateMore = '수수료는 본 사이트 무료 운영에 쓰이며, 추천 순서에는 반영하지 않아요. 가격·배송·리뷰는 확인 시점에 따라 달라질 수 있어요.';
    const sendButton = busy ? (
        <button type="button" aria-label="응답 중단" className={ROUND} onClick={() => controller.current?.abort('cancelled')}><Square size={15} /></button>
    ) : (
        <button type="submit" className={home ? 'shrink-0 rounded-full bg-accent px-5 py-2.5 text-sm font-semibold text-onAccent transition hover:opacity-90 disabled:opacity-40' : ROUND} aria-label={home ? '물어보기 — 질문 보내기' : '질문 보내기'} disabled={!input.trim()}>{home ? '물어보기' : <ArrowUp size={18} />}</button>
    );
    const composer = (
                <form onSubmit={e => { e.preventDefault(); submit(input); }} className={`rounded-3xl border bg-surface ${compact ? 'px-3 py-1.5' : 'p-3'} ${home ? 'home-composer mt-6 border-ink3' : 'border-line'} shadow-[0_4px_24px_#00000006] transition focus-within:border-ink3 focus-within:shadow-[0_4px_24px_#0000000f]`}>
                    <label htmlFor="prompt" className="sr-only">쇼핑 질문</label>
                    {about && (
                        <div className="mb-1 flex items-center gap-2 rounded-xl bg-chip px-3 py-1.5 text-sm" role="status">
                            <span className="shrink-0 font-semibold text-ink2">묻는 상품</span>
                            <span className="min-w-0 flex-1 truncate text-ink">{about.title}</span>
                            <button type="button" onClick={() => setAbout(null)} aria-label="상품 고르기 풀기" className="grid h-7 w-7 shrink-0 place-items-center rounded-full text-ink2 hover:bg-surface">×</button>
                        </div>
                    )}
                    <div className={compact ? 'flex items-end gap-1' : undefined}>
                        <textarea id="prompt" ref={promptBox} value={input} onChange={e => setInput(e.target.value)} rows={compact ? 1 : 2} maxLength={4000} placeholder={hint[compact ? 0 : 1]}
                            className={`w-full bg-transparent px-2 leading-6 outline-none placeholder:text-ink3 ${compact ? 'min-w-0 flex-1 resize-none py-1.5 text-base' : 'max-h-40 min-h-14 resize-y py-1 text-sm'}`}
                            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(input); } }} />
                        {compact && sendButton}
                    </div>
                    {!compact && <div className="flex items-center justify-between px-1">
                        <span className="text-[11px] text-ink3">{!home && '추천 정보는 판매처에서 최종 확인해 주세요'}</span>
                        {sendButton}
                    </div>}
                </form>
    );

    return (
        <ChatActions.Provider value={actions}>
        <SavedProvider sessionId={sessionId}>
        <div className="min-h-dvh bg-paper text-ink">
            <header ref={header} className="sticky top-0 z-10 border-b border-line bg-paper/95 backdrop-blur">
                {/* B안 (2026-11-18): 한 줄 머리줄. 왼쪽 = 로고 (본문 제목 '식'자와 세로로 맞춤, 폭 900px)
                    · 가운데 = (대화 중에만) 진행 단계 "점 5개 + 2/5 조건 확인" · 오른쪽 = 메뉴 3개 | 관심 · 새 대화.
                    모바일은 메뉴가 아래 탭으로 간다. */}
                <div className="mx-auto flex h-[64px] w-full max-w-[900px] items-center gap-3 px-4 sm:px-8">
                    <Brand href="./" />
                    {/* 2026-11-23: 가운데 칸이 좁으면 진행 표시가 칸 밖으로 넘쳐 로고('AI 식품 추…')·메뉴를 덮었다 — 칸 안에서만 줄인다 */}
                    <div className="flex min-w-0 flex-1 justify-center overflow-hidden">
                        {messages.length > 0 && (inCooking || playing || helping
                            ? <span className="whitespace-nowrap rounded-full bg-chip px-3 py-1 text-xs font-semibold">{playing ? '음식 맞히기' : helping ? '문의' : '조리 상담'}</span>
                            : <FlowStepper step={step} compact />)}
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                        <SiteNav current="chat" />
                        <span className="mx-1 hidden h-5 w-px bg-line sm:block" aria-hidden />
                        <ShelfButton />
                        <button className="flex items-center gap-1 whitespace-nowrap rounded-lg p-2 text-xs hover:bg-chip" disabled={busy} onClick={() => { setMessages([]); setSessionId(null); setAbout(null); setError(''); setInput(''); closeDetail(); }}>
                            <Plus size={16} /><span className="hidden sm:inline">새 대화</span>
                        </button>
                    </div>
                </div>
            </header>

            <main className="mx-auto w-full max-w-[900px] px-4 pb-8 pt-8 sm:px-8">
                {!messages.length ? (
                    <section className="pb-12 pt-2 sm:pt-10">
                        <div className="mb-4 inline-flex items-center gap-1.5 text-sm font-semibold text-accent">
                            <Sparkles size={18} />더 쉬운 선택의 시작
                        </div>
                        <h1 className="text-[28px] font-semibold leading-[1.35] tracking-tight sm:text-4xl">
                            식품 구매, <span className="text-accent">무엇이든 물어보세요!</span>
                        </h1>
                        <p className="mt-3 text-sm leading-7 text-ink2 sm:text-base">
                            원하는 상품이나 만들고 싶은 요리를 말해 주세요.<br />중요한 조건을 확인하고, 비교하기 쉽게 정리해 드려요.
                        </p>
                        {composer}
                        {/* 제휴 수수료 고지 — 첫 화면 첫 부분 (공정위 추천·보증 심사지침, 쿠팡 파트너스 정책) */}
                        <p className="mt-3 px-1 text-[13px] leading-6 text-ink2">
                            <strong className="font-semibold text-ink">광고 · 제휴 링크 안내</strong>{' '}
                            이 사이트는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.
                            수수료는 본 사이트 운영과 무료 서비스 유지에 도움이 되며, 추천 순위에는 반영하지 않습니다.
                        </p>

                        {/* 예시 질문 (2026-12-24): PC 는 한 줄 네 칸, 휴대폰은 옆으로 넘긴다 — 아래 '지금 순위'가 더 빨리 보이게 */}
                        <h2 className="mt-9 text-lg font-semibold">{examplesDate ? `오늘 ${night ? '밤 ' : ''}${Number(examplesDate.slice(5, 7))}/${Number(examplesDate.slice(8, 10))}, ${night ? '야식으로 이런 건 어때요?' : '이런 걸 물어보세요'}` : '이런 걸 물어보세요'}</h2>
                        <p className="mt-0.5 text-[13px] text-ink2">누르면 바로 물어봐요</p>
                        <div ref={cardRow} className="-mx-4 mt-3 grid snap-x snap-mandatory auto-cols-[72%] grid-flow-col gap-3 overflow-x-auto scroll-px-4 px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:auto-cols-auto sm:grid-flow-row sm:grid-cols-2 sm:overflow-visible sm:p-0 md:grid-cols-4">
                            {examples.map(({ icon: Icon, ...item }) => (
                                <button key={item.text} type="button" disabled={busy} data-card={item.text} onClick={() => submit(item.text, true)} className="group flex min-w-0 snap-start flex-col overflow-hidden rounded-2xl border border-line bg-surface text-left transition hover:border-accent/50 hover:shadow-card">
                                    {item.photo ? (
                                        <span className="relative block w-full bg-chip">
                                            <img src={item.photo} alt="" loading="lazy" className="h-32 w-full object-cover" />
                                            <span className="absolute bottom-1.5 right-1.5 rounded-full bg-black/60 px-2 py-0.5 text-[11px] text-white">참고 이미지</span>
                                        </span>
                                    ) : (
                                        /* 2026-12-28 사용자: 매생이 카드에 생선 사진 — 맞는 사진이 없으면 다른 식품 사진 대신 이름만 글씨로 (갈래 그림도 해조류에 물고기가 나와 뺐다) */
                                        <span aria-hidden data-nophoto className="flex h-32 w-full items-center justify-center bg-accentSoft px-4 text-center text-accent">
                                            <span className="line-clamp-2 min-w-0 break-keep text-2xl font-bold leading-tight">{item.keyword ?? item.label}</span>
                                        </span>
                                    )}
                                    <span className="flex w-full flex-1 flex-col p-3.5">
                                        <span className="flex items-center gap-1 text-xs font-semibold text-accent"><Icon size={14} aria-hidden />{item.label}</span>
                                        <span className="mt-1.5 text-[15.5px] font-semibold leading-snug text-ink break-keep">{item.title ?? item.text}</span>
                                        <span className="mt-auto flex w-full items-end justify-between gap-2 pt-3 text-[13px] leading-snug text-ink2">
                                            <span className="break-keep">{item.note}</span>
                                            <ArrowRight size={15} aria-hidden className="shrink-0 transition group-hover:translate-x-0.5 group-hover:text-accent" />
                                        </span>
                                    </span>
                                </button>
                            ))}
                        </div>
                        {examplesDate && <p className="mt-3 text-right text-[11px] text-ink3">네이버 식품 키워드 순위를 참고해 매일 바꿔요</p>}
                        {/* 창 3-C (2026-11-22): 지금 순위 — 예시 질문 아래 */}
                        <RecentViewed variant="home" />
                        <HomeRankings view="home" busy={busy} onAsk={submit} sessionId={sessionId} />
                        <SiteFooter />
                    </section>
                ) : (
                    <div className="space-y-8">
                        {messages.map((message, i) => (
                            <section key={message.id} data-msg={message.id} ref={i === messages.length - 1 ? answer : undefined} className={message.role === 'user' ? 'flex justify-end' : 'min-w-0'} aria-label={message.role === 'user' ? '내 질문' : 'AI 응답'}>
                                {message.role === 'user' ? (
                                    <p className="max-w-[88%] whitespace-pre-wrap break-words rounded-3xl rounded-tr-md bg-accentSoft px-5 py-2.5 text-base leading-7">{message.text}</p>
                                ) : (
                                    <>
                                        <div className="mb-2 flex items-center gap-2 text-xs font-semibold text-ink2">{HELP_STAGE.test(message.stage ?? '')
                                            ? <><LifeBuoy size={16} className="text-accent" />문의 도우미</> : <><Sparkles size={16} className="text-accent" />AI 식품 추천</>}</div>
                                        <BlockRenderer blocks={message.blocks ?? []} latest={i === messages.length - 1} />
                                    </>
                                )}
                            </section>
                        ))}
                        {/* 2026-12-07 사용자: 지금 요리와 관계없는 보관함 재료(장어 통조림 등)는 대화에 한 줄도 보이지 않는다 — 내 보관함에서만 */}
                        <ShoppingPanel entries={thisBasket} busy={busy}
                            onDrop={name => setBasket(prev => prev.filter(e => e.ingredient !== name))}
                            onHave={name => void shop({ message: `${name} 충분해요` }, name, true)} />
                        <div role="status">{busy && <BusyStatus kind={waitKind} opening={opening} />}</div>
                    </div>
                )}
                {error && <div role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-sm text-red-700">
                    {error}
                    {failed && <>
                        <p className="mt-1 text-xs text-red-600">자동으로 다시 보내지 않아요. [다시 시도]를 누르면 같은 질문을 다시 보내요 — 앞 요청이 이미 끝났으면 그 답을 보여 드리고, 두 번 처리하지 않아요.</p>
                        <button type="button" disabled={busy} onClick={() => send(failed.payload, failed.text, true)}
                            className="mt-2 rounded-full border border-red-300 bg-surface px-3.5 py-1.5 text-sm font-semibold text-red-700 hover:bg-red-100">
                            다시 시도
                        </button>
                    </>}
                </div>}
                {/* 확인 안내·수수료 고지 다음, 화면 맨 아래에 약관·개인정보·AI 고지 링크 한 줄 (2026-12-30) */}
                {compact && <p className="pt-4 text-center text-[11px] leading-relaxed text-ink2">
                    추천 정보는 판매처에서 최종 확인해 주세요<br />{affiliateFee} {affiliateMore}</p>}
                {!home && <SiteFooter />}
            </main>

            {/* 모바일: 입력창을 아래 탭 바 위에 둔다 (2026-11-17) */}
            {!home && <footer ref={footer} style={{ bottom: mobile ? MOBILE_TAB_H : 0 }} className={`sticky bottom-0 mx-auto w-full max-w-[900px] bg-gradient-to-t from-paper via-paper to-paper/90 px-4 sm:px-8 ${compact ? 'pb-[calc(0.375rem+env(safe-area-inset-bottom))] pt-2' : 'pb-[max(1rem,env(safe-area-inset-bottom))] pt-4'}`}>
                {composer}
                {/* 첫 화면은 위쪽 '광고 · 제휴 링크 안내' 상자가 있으므로 생략. 대화 중에는 상품 링크가 보이므로 남긴다 (2026-11-18) */}
                {!compact && <details className="mt-2 text-center text-[11px] leading-relaxed text-ink2">
                        <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">{affiliateFee} <span className="whitespace-nowrap underline underline-offset-2">자세히 보기</span></summary>
                        <p className="mt-1">{affiliateMore}</p>
                    </details>}
            </footer>}

            {!home && <ChatRail questions={questions} onGo={goQuestion} />}

            <MobileTabBar current="chat" />
            {mobile && <div aria-hidden style={{ height: MOBILE_TAB_H }} />}
            {trendPost && <TrendPostPanel key={trendPost.id} post={trendPost} onClose={closeTrendPost} />}
            {detail && <ProductDetail key={detail.key} c={detail} sessionId={sessionId} purchasing={purchasing} onPurchasing={setPurchasing} onClose={closeDetail} />}
        </div>
        </SavedProvider>
        </ChatActions.Provider>
    );
}

// 2026-11-22 (3-B): 관심 상품 버튼을 '내 보관함' 사람 아이콘으로 합침 (관심 상품 수 표시)
function ShelfButton() {
    const { view } = useSaved();
    return <ShelfLink count={view.saved.length} />;
}
