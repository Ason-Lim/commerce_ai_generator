// 가게 메뉴 (2026-12-29) — 가게 화면(/seller)과 인스타그램 화면(/seller/instagram)이 함께 쓴다.
// 켠 서비스의 메뉴만 그린다. 막는 일은 서버가 한다(app/services/seller/services.py). 그림은 Lucide(ISC).
(() => {
  const ICON = {
    "house": "<path d='M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8' /> <path d='M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z' />",
    "package": "<path d='M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z' /> <path d='M12 22V12' /> <polyline points='3.29 7 12 12 20.71 7' /> <path d='m7.5 4.27 9 5.15' />",
    "truck": "<path d='M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2' /> <path d='M15 18H9' /> <path d='M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14' /> <circle cx='17' cy='18' r='2' /> <circle cx='7' cy='18' r='2' />",
    "store": "<path d='M15 21v-5a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v5' /> <path d='M17.774 10.31a1.12 1.12 0 0 0-1.549 0 2.5 2.5 0 0 1-3.451 0 1.12 1.12 0 0 0-1.548 0 2.5 2.5 0 0 1-3.452 0 1.12 1.12 0 0 0-1.549 0 2.5 2.5 0 0 1-3.77-3.248l2.889-4.184A2 2 0 0 1 7 2h10a2 2 0 0 1 1.653.873l2.895 4.192a2.5 2.5 0 0 1-3.774 3.244' /> <path d='M4 10.95V19a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8.05' />",
    "inbox": "<polyline points='22 12 16 12 14 15 10 15 8 12 2 12' /> <path d='M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11' />",
    "tags": "<path d='M13.172 2a2 2 0 0 1 1.414.586l6.71 6.71a2.4 2.4 0 0 1 0 3.408l-4.592 4.592a2.4 2.4 0 0 1-3.408 0l-6.71-6.71A2 2 0 0 1 6 9.172V3a1 1 0 0 1 1-1z' /> <path d='M2 7v6.172a2 2 0 0 0 .586 1.414l6.71 6.71a2.4 2.4 0 0 0 3.191.193' /> <circle cx='10.5' cy='6.5' r='.5' fill='currentColor' />",
    "clapperboard": "<path d='m12.296 3.464 3.02 3.956' /> <path d='M20.2 6 3 11l-.9-2.4c-.3-1.1.3-2.2 1.3-2.5l13.5-4c1.1-.3 2.2.3 2.5 1.3z' /> <path d='M3 11h18v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z' /> <path d='m6.18 5.276 3.1 3.899' />",
    "send": "<path d='M10.03 15.76a3 3 0 0 0-1.8-1.8l-5.71-2.08a1 1 0 0 1 .1-1.8l17-7a1 1 0 0 1 1.3 1.3l-7 17a1 1 0 0 1-1.86-.04z' /> <path d='M20.7 3.3 9.34 14.66' />",
    "menu": "<path d='M4 5h16' /> <path d='M4 12h16' /> <path d='M4 19h16' />",
    "building-2": "<path d='M10 12h4' /> <path d='M10 8h4' /> <path d='M14 21v-3a2 2 0 0 0-4 0v3' /> <path d='M6 10H4a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-2' /> <path d='M6 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16' />",
    "receipt-text": "<path d='M13 16H8' /> <path d='M14 8H8' /> <path d='M16 12H8' /> <path d='M4 3a1 1 0 0 1 1-1 1.3 1.3 0 0 1 .7.2l.933.6a1.3 1.3 0 0 0 1.4 0l.934-.6a1.3 1.3 0 0 1 1.4 0l.933.6a1.3 1.3 0 0 0 1.4 0l.933-.6a1.3 1.3 0 0 1 1.4 0l.934.6a1.3 1.3 0 0 0 1.4 0l.933-.6A1.3 1.3 0 0 1 19 2a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1 1.3 1.3 0 0 1-.7-.2l-.933-.6a1.3 1.3 0 0 0-1.4 0l-.934.6a1.3 1.3 0 0 1-1.4 0l-.933-.6a1.3 1.3 0 0 0-1.4 0l-.933.6a1.3 1.3 0 0 1-1.4 0l-.934-.6a1.3 1.3 0 0 0-1.4 0l-.933.6a1.3 1.3 0 0 1-.7.2 1 1 0 0 1-1-1z' />",
    "circle-question-mark": "<circle cx='12' cy='12' r='10' /> <path d='M9 9.5a3 2.5 0 0 1 6 0c0 2-2 2-3 3.5' /> <path d='M12 17h.01' />",
    "chevron-right": "<path d='m9 18 6-6-6-6' />",
    "log-out": "<path d='m16 17 5-5-5-5' /> <path d='M21 12H9' /> <path d='M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4' />",
    "layout-grid": "<rect width='7' height='7' x='3' y='3' rx='1' /> <rect width='7' height='7' x='14' y='3' rx='1' /> <rect width='7' height='7' x='14' y='14' rx='1' /> <rect width='7' height='7' x='3' y='14' rx='1' />",
    "palette": "<path d='M12 22a1 1 0 0 1 0-20 10 9 0 0 1 10 9 5 5 0 0 1-5 5h-2.25a1.75 1.75 0 0 0-1.4 2.8l.3.4a1.75 1.75 0 0 1-1.4 2.8z' /> <circle cx='13.5' cy='6.5' r='.5' fill='currentColor' /> <circle cx='17.5' cy='10.5' r='.5' fill='currentColor' /> <circle cx='6.5' cy='12.5' r='.5' fill='currentColor' /> <circle cx='8.5' cy='7.5' r='.5' fill='currentColor' />"
  };
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const icon = (n, s = 22) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[n]}</svg>`;
  // v: 화면 이름 · t: 메뉴 글자 · d: 고르는 화면의 설명
  const PAGES = {
    today: {t: "오늘", i: "house", h: "/seller#td-h"},
    products: {t: "상품", i: "package", h: "/seller#pr-h", d: "올리기, 고치기, 판매 끄기", s: "shop"},
    orders: {t: "주문", i: "truck", h: "/seller#od-h", d: "주문 올리기, 발주서, 송장", s: "shop"},
    look: {t: "꾸미기와 공개", i: "palette", h: "/seller#sd-h", d: "미니숍 모양과 판매자 정보", s: "shop"},
    quotes: {t: "견적 요청", i: "inbox", h: "/seller#rq-h", d: "받은 요청에 답하기", s: "wholesale"},
    terms: {t: "도매 조건", i: "tags", h: "/seller#ws-h", d: "많이 살 때 단가와 배송", s: "wholesale"},
    make: {t: "만들기", i: "clapperboard", h: "/seller/instagram#reels", d: "사진과 영상으로 게시물, 릴스", s: "instagram"},
    send: {t: "올리기", i: "send", h: "/seller/instagram#how", d: "인스타그램에 올리기, 예약", s: "instagram"},
    info: {t: "업체 정보", i: "building-2", h: "/seller#me-h", d: "상호와 담당자 연락처"},
    use: {t: "이용 서비스", i: "layout-grid", h: "/seller#ot-h", d: "쓰는 서비스 보기, 더 쓰기"},
    fee: {t: "이용료", i: "receipt-text", h: "/seller#bl-h", d: "요금제와 청구 내역"},
    help: {t: "도움말과 문의", i: "circle-question-mark", h: "/seller#help-h", d: "사용법 묻기, 운영팀에 묻기"},
  };
  const HUBS = {
    "hub-shop": {t: "미니숍", i: "store", of: ["products", "orders", "look"]},
    "hub-ws": {t: "도매", i: "tags", of: ["quotes", "terms"]},
    "hub-ig": {t: "인스타", i: "clapperboard", of: ["make", "send"]},
    "hub-more": {t: "더보기", i: "menu", of: ["info", "use", "fee", "help"]},
  };
  const NAMES = {shop: "미니숍", wholesale: "도매 판매", instagram: "인스타그램"};
  const state = (me, s) => ((me.services || []).find((x) => x.id === s) || {state: "off"}).state;
  const on = (me, s) => state(me, s) !== "off";
  const own = (me, list) => list.filter((v) => !PAGES[v].s || on(me, PAGES[v].s));

  /** 휴대폰 아래 메뉴 — 다섯 칸까지. 서비스가 하나면 펼치고, 여럿이면 서비스 이름으로 묶는다. */
  function tabs(me){
    const shop = on(me, "shop"), ws = on(me, "wholesale"), ig = on(me, "instagram"), n = shop + ws + ig, out = ["today"];
    if (n === 1) out.push(...(shop ? ["products", "orders", "look"] : ws ? ["quotes", "terms"] : ["make", "send"]));
    else {
      if (shop && n === 2) out.push("products");
      if (shop) out.push("hub-shop");
      if (ws) out.push("hub-ws");
      if (ig) out.push("hub-ig");
    }
    return out.concat("hub-more");
  }
  const CSS = `
.gm-side{position:fixed;inset:0 auto 0 0;width:244px;background:#fff;border-right:1px solid #e6e4dd;padding:20px 12px;overflow:auto;display:none;z-index:5}
.gm-side b{display:block;font-size:20px;line-height:1.35;padding:0 12px 14px;overflow-wrap:anywhere}.gm-side p{margin:0;font-size:14px;color:#5d6068;padding:16px 12px 4px}
.gm-side a,.gm-side button{display:flex;gap:11px;align-items:center;width:100%;min-height:48px;padding:8px 12px;border:0;border-radius:12px;background:none;color:#3d4047;font:inherit;font-size:17px;font-weight:500;text-decoration:none;cursor:pointer;text-align:left}
.gm-side a:hover,.gm-side button:hover{background:#f7f6f2}.gm-side [aria-current]{background:#dff3ef;color:#0f766e;font-weight:700}
.gm-top{display:none;align-items:center;min-height:56px;padding:8px 16px;background:#fff;border-bottom:1px solid #e6e4dd;font-size:19px;font-weight:800;overflow-wrap:anywhere}
.gm-tabs{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid #e6e4dd;display:none;z-index:5;padding-bottom:env(safe-area-inset-bottom)}
.gm-tabs a{flex:1;min-width:0;min-height:66px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;font-size:14px;color:#3d4047;text-decoration:none;white-space:nowrap;letter-spacing:-.02em}.gm-tabs [aria-current]{color:#0f766e;font-weight:700}
.gm-side :focus-visible,.gm-tabs :focus-visible{outline:2px solid #0f766e;outline-offset:-2px}
.gm-bar{padding:11px 16px;font-size:16px;line-height:1.5;background:#fff4dc;color:#6f4700}
@media(min-width:960px){body.gm{padding-left:244px}.gm-side{display:block}}
@media(max-width:959px){body.gm{padding-bottom:calc(72px + env(safe-area-inset-bottom))}.gm-top,.gm-tabs{display:flex}}
@media print{.gm-side,.gm-top,.gm-tabs{display:none!important}body.gm{padding:0!important}}`;
  const put = (id, tag, cls, where) => { let e = document.getElementById(id); if (!e) { e = document.createElement(tag); e.id = id; e.className = cls; document.body[where](e); } return e; };

  /** me: /seller/api/me 의 seller · cur: 지금 화면 이름 */
  function draw(me, cur){
    if (!document.getElementById("gm-css")) { const s = document.createElement("style"); s.id = "gm-css"; s.textContent = CSS; document.head.appendChild(s); }
    document.body.classList.add("gm");
    const item = (v) => `<a href="${PAGES[v].h}"${v === cur ? ' aria-current="page"' : ""}>${icon(PAGES[v].i)}${PAGES[v].t}</a>`;
    const part = (t, list) => own(me, list).length ? `<p>${t}</p>` + own(me, list).map(item).join("") : "";
    const top = put("gm-top", "div", "gm-top", "prepend"); top.textContent = me.name;
    const bar = put("gm-bar", "div", "gm-bar", "prepend"), s = PAGES[cur] && PAGES[cur].s, st = s && state(me, s);
    bar.textContent = me.view_only ? "운영자가 보는 화면이에요. 보기만 되고 바꿀 수 없어요."
      : st === "paused" ? `${NAMES[s]} 서비스가 멈춰 있어요. 보기와 내려받기만 돼요.`
      : st === "trial" && s === "shop" ? "체험 중이에요. 만들고 저장할 수 있지만 손님에게는 아직 보이지 않아요." : "";
    bar.hidden = !bar.textContent; bar.style.display = bar.hidden ? "none" : "";
    const side = put("gm-side", "nav", "gm-side", "prepend"); side.setAttribute("aria-label", "가게 메뉴");
    side.innerHTML = `<b>${esc(me.name)}</b>${item("today")}${part("미니숍", HUBS["hub-shop"].of)}${part("도매 판매", HUBS["hub-ws"].of)}${part("인스타그램", HUBS["hub-ig"].of)}${part("가게", HUBS["hub-more"].of)}<button type="button" data-out>${icon("log-out")}나가기</button>`;
    const low = put("gm-tabs", "nav", "gm-tabs", "append"), list = tabs(me); low.setAttribute("aria-label", "가게 메뉴");
    const here = list.find((v) => v === cur) || list.find((v) => HUBS[v] && HUBS[v].of.includes(cur));
    low.innerHTML = list.map((v) => { const p = PAGES[v] || {...HUBS[v], h: "/seller#" + v}; return `<a href="${p.h}"${v === here ? ' aria-current="page"' : ""}>${icon(v === "look" ? "store" : p.i, 24)}${v === "look" ? "미니숍" : p.t}</a>`; }).join("");
    side.querySelector("[data-out]").onclick = out;
  }
  function out(){ try { sessionStorage.removeItem("tg_seller_code"); } catch (e) { /* 저장 안 되는 브라우저 */ } location.replace("/seller"); }
  async function load(key, cur){
    const r = await fetch("/seller/api/me", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({key})});
    const j = await r.json(); if (j.ok) draw(j.seller, cur); return j.ok ? j.seller : null;
  }
  window.GageMenu = {PAGES, HUBS, icon, own, tabs, state, on, draw, load, out};
})();
