/* 트렌드 화면 공통 JS (2026-12-02 화면 나누기 1단계 — trends.html 에서 옮김, 키워드 상세 화면과 함께 씀) */
const $=s=>document.querySelector(s);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const href=u=>/^https?:\/\//.test(u||"")?esc(u):"#";
async function api(url,opt){const r=await fetch(url,opt);if(r.status===401){location.href="/admin/login?next="+encodeURIComponent(location.pathname+location.search);throw new Error("auth")}
  const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.detail||("HTTP "+r.status));return d}
const STATUS={surging:["급상승","p-err"],new:["새로 등장","p-hold"],rising:["상승","p-ok"]};
function spark(series,onset){ // 60-day line with the baseline window shaded and the onset marked
  const w=760,h=180,p=26,vals=series.map(x=>x.value),max=Math.max(...vals,1);
  const x=i=>p+i*(w-2*p)/Math.max(series.length-1,1), y=v=>h-p-v*(h-2*p)/max;
  const pts=vals.map((v,i)=>`${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const bs=series.length-35, be=series.length-8, oi=series.findIndex(s=>s.date===onset);
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="최근 60일 검색량 지수">
   <rect x="${x(bs)}" y="${p}" width="${x(be)-x(bs)}" height="${h-2*p}" fill="#eef3f8"/><text x="${x(bs)+4}" y="${p+12}" font-size="11" fill="#8494a5">평소 구간</text>
   ${oi>=0?`<line x1="${x(oi)}" x2="${x(oi)}" y1="${p}" y2="${h-p}" stroke="#b42318" stroke-dasharray="4 3"/><text x="${x(oi)+4}" y="${h-p-4}" font-size="11" fill="#b42318">시작 ${esc(onset.slice(5))}</text>`:""}
   <polyline fill="none" stroke="#1d5fa8" stroke-width="2" points="${pts}"/>
   <text x="${p}" y="${h-6}" font-size="11" fill="#8494a5">${esc(series[0].date.slice(5))}</text><text x="${w-p-34}" y="${h-6}" font-size="11" fill="#8494a5">${esc(series[series.length-1].date.slice(5))}</text></svg>`}
const SURGE_ST={surging:["급상승","p-err"],new:["새로 등장","p-hold"],rising:["상승","p-ok"],spike_faded:["한 번 튀고 꺼짐","p-off"],flat:["평소","p-off"]};
const pill=(m,k)=>{const v=m[k];return v?`<span class="pill ${v[1]}">${v[0]}</span>`:"—"};
const rk=r=>r==null?"500위 밖":`${r}위`;
function dateTicks(series,x,p,h){ // 2026-12-01 매달 옅은 세로선 · 분기 날짜 · 해 바뀌는 곳 연도 (순위·도매가 그래프가 같이 씀)
  const n=series.length;
  let tick=`<text x="${p}" y="${p-8}" font-size="11" font-weight="700" fill="#5b6b7b">${esc(series[0][0].slice(0,4))}년</text>`;
  series.forEach((s,i)=>{const d=s[0];if(d.slice(8)!=="01"&&i>0)return;if(i===0&&d.slice(8)!=="01")return;const m=+d.slice(5,7),yr=d.slice(0,4),xx=x(i).toFixed(1);
    if(i>0)tick+=m===1?`<line x1="${xx}" x2="${xx}" y1="${p-6}" y2="${h-p}" stroke="#c9d3de" stroke-width="1.2"/><text x="${(+xx+3).toFixed(1)}" y="${p-8}" font-size="11" font-weight="700" fill="#5b6b7b">${yr}년</text>`
      :`<line x1="${xx}" x2="${xx}" y1="${p}" y2="${h-p}" stroke="#f1f4f8"/>`;
    if(m%3===1)tick+=`<text x="${(+xx-14).toFixed(1)}" y="${h-8}" font-size="10.5" fill="#8494a5">${yr.slice(2)}.${d.slice(5,7)}</text>`});
  tick+=`<text x="${(x(n-1)-14).toFixed(1)}" y="${h-20}" font-size="10" fill="#b0bccb">${esc(series[n-1][0].slice(2).replaceAll("-","."))}</text>`;
  return tick}
function priceChart(series,pr){ // 2026-12-02 도매가 흐름 — 순위 그래프와 같은 날짜 축 (가격 관측일만 이어 그림)
  if(!pr)return"";
  if(pr.status!=="ok")return"";   // 2026-12-03 시세 숫자·없음 안내는 아래 '공공 시세' 칸 한 곳에서
  const w=760,h=150,p=30,n=series.length; if(!n)return"";
  const at=Object.fromEntries(pr.series);const vals=pr.series.map(v=>v[1]);const lo=Math.min(...vals),hi=Math.max(...vals);
  const x=i=>p+i*(w-2*p)/Math.max(n-1,1), y=v=>h-p-(v-lo)*(h-2*p)/((hi-lo)||1);
  let path="",cnt=0;series.forEach((s,i)=>{const v=at[s[0]];if(v==null)return;path+=(cnt?" L":" M")+`${x(i).toFixed(1)},${y(v).toFixed(1)}`;cnt++});
  if(!cnt)return"";
  const grid=[hi,lo].map(v=>`<line x1="${p}" x2="${w-p}" y1="${y(v)}" y2="${y(v)}" stroke="#eef1f5"/><text x="2" y="${y(v)+4}" font-size="10" fill="#8494a5">${(v/1000).toFixed(v>=10000?0:1)}천</text>`).join("");
  return `<h4 style="margin:14px 0 4px">${esc(pr.cls_label)}가 흐름 <small class="note">${esc(pr.item)} ${esc(pr.kind)} ${esc(pr.rank)} (${esc(pr.unit)}) · ${esc(pr.source)}${pr.via?` · ${esc(pr.via)}로 연결`:""}</small></h4>
   <svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(pr.cls_label)}가 흐름">${grid}${dateTicks(series,x,p,h)}<path d="${path.trim()}" fill="none" stroke="#b45309" stroke-width="1.8"/></svg>
   <p class="note">주황 선 = 그날 ${esc(pr.cls_label)}가(관측일만 — 거래 없는 날은 건너뜀). 위 순위 그래프와 날짜 축이 같아요 — 함께 움직여도 원인이라고 단정하지 않아요. 값과 4주 전·1년 전 대비, 참가격은 아래 <a href="#kw-price">공공 시세</a> 칸에서 봐요.${pr.note?` <b>${esc(pr.note)}</b>`:""}</p>`}
function rankChart(series,marks){ // 전체 기간 순위 (1위가 위) + 급상승 감지일 점
  const w=760,h=220,p=30,n=series.length; if(!n) return '<p class="note">순위 자료가 없어요.</p>';
  const x=i=>p+i*(w-2*p)/Math.max(n-1,1), y=r=>p+(Math.min(r,501)-1)*(h-2*p)/500;
  let path="",open=false; series.forEach((s,i)=>{if(s[1]==null){open=false;return} path+=(open?" L":" M")+`${x(i).toFixed(1)},${y(s[1]).toFixed(1)}`;open=true});
  const miss=series.map((s,i)=>s[2]==="missing"?`<rect x="${x(i)-1}" y="${p}" width="2" height="${h-2*p}" fill="#f1c0bb"/>`:"").join("");
  const idx=Object.fromEntries(series.map((s,i)=>[s[0],i]));
  const dots=(marks||[]).map(m=>idx[m.date]!=null&&series[idx[m.date]][1]!=null?`<circle cx="${x(idx[m.date])}" cy="${y(series[idx[m.date]][1])}" r="4" fill="#b42318"><title>${esc(m.date)} 급상승 ${m.ratio_peak}배 (${esc(m.status)})</title></circle>`:"").join("");
  const grid=[1,100,250,500].map(r=>`<line x1="${p}" x2="${w-p}" y1="${y(r)}" y2="${y(r)}" stroke="#eef1f5"/><text x="2" y="${y(r)+4}" font-size="10" fill="#8494a5">${r}위</text>`).join("");
  let tick=dateTicks(series,x,p,h);
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="식품 순위 전체 기간">${grid}${tick}${miss}<path d="${path.trim()}" fill="none" stroke="#1d5fa8" stroke-width="1.8"/>${dots}</svg>
   <p class="note">파란 선 = 그날 순위(위가 1위, 끊긴 곳 = 500위 밖) · 빨간 점 = 급상승 목록에 든 날 · 연한 빨간 띠 = 파일 없는 날</p>`}

// ── 화면 사이 이동 (2026-12-02 화면 나누기 1단계) ───────────────────────────
// 키워드 상세 주소: kw(필수) · date(급상승 리포트 날짜) · start·end(조회 기간 — end 가 기준일, 그 뒤 자료는 안 읽음)
function kwUrl(kw,o){const q=new URLSearchParams({kw});Object.entries(o||{}).forEach(([k,v])=>{if(v)q.set(k,v)});return "/admin/trends/keyword?"+q.toString()}
const TITLES=arr=>arr&&arr.length?`<ul class="list">${arr.map(p=>`<li><a href="${href(p.link)}" target="_blank" rel="noopener noreferrer nofollow">${esc(p.title)}</a> <small>${esc(p.date)} · ${esc(p.source)}</small></li>`).join("")}</ul>`:'<p class="note">없음</p>';
// 2026-12-24 이유 후보 — 뛴 날 앞뒤의 뉴스·유튜브·인스타그램 (관리자 화면에만)
function candText(c){if(!c)return"";const n=(c.rows||[]).length;
  return n?`<small><span class="pill p-hold">이유 후보 ${n}개</span></small>`:`<small class="note">${c.status==="gradual"?"하루에 뛴 날 없이 서서히 늘었어요":c.status==="none"?"날짜가 맞는 후보를 찾지 못했어요":c.status==="failed"?"이유 후보 검색이 안 됐어요":""}</small>`}
function surgeDetailHtml(it){ // 급상승 리포트 한 줄의 근거 (예전 '비교 분석' 칸 그대로)
  const b=it.blog||{}, g=it.google||{}, rk=it.rank_trend||{}, cr=it.cross||{parts:{}};
  return `<p class="k">① 데이터랩 검색량 (최근 60일, 이 키워드만 단독 조회한 상대 지수)</p>${it.series&&it.series.length?spark(it.series,it.onset):'<p class="note">지수 자료 없음</p>'}
   <div class="grid2" style="margin-top:12px">
    <div><p class="k">② 블로그 — 시작일 전후 제목 (본문은 가져오지 않음)</p>${b.status==="ok"&&!(b.around_onset||[]).length?'<p class="note">없음 — 네이버는 최신 글 100개까지만 줘서, 글이 많은 식품은 시작일 무렵 글이 안 보일 수 있어요.</p>':TITLES(b.around_onset)}
      <p class="k">최근 글</p>${TITLES(b.latest)}
      <p class="note">${b.status==="ok"?`최근 ${b.posts}건이 ${b.span_days}일 동안 · 하루 ${b.per_day_recent}건(최근 7일) / ${b.per_day_before}건(그 전) · 단서 ${esc(Object.entries(b.clues||{}).map(([k,v])=>k+" "+v).join(", ")||"없음")}`:b.status==="none"?"네이버가 주는 최신 글 100개의 제목에 이 이름이 든 글이 없어요 (글이 전혀 없다는 뜻은 아니에요).":"블로그 결과 없음"}</p></div>
    <div><p class="k">③ 구글 트렌드 (rising 식품 검색어, 최근 14일)</p>${g.status==="ok"?`<ul class="list">${g.hits.map(h=>`<li>${esc(h.date)} · ${esc(h.query)} (${esc(h.type)} ${esc(h.value)})</li>`).join("")}</ul>`:`<p class="note">${g.status==="unavailable"?"구글 트렌드 데이터 미연결":"해당 없음"}</p>`}
      <p class="k">네이버 식품 키워드 순위 (빈 날은 순위 밖 또는 수집 없음)</p>
      <p class="mono">${(rk.series||[]).map(s=>`${s.date.slice(5)} ${s.rank??"·"}`).join("  ")||"없음"}</p>
      <p class="k">④ 교차 확인</p><p>${Object.entries(cr.parts||{}).map(([k,v])=>`<span class="pill ${v?"p-ok":"p-off"}">${esc(k)}</span>`).join(" ")||'<span class="note">없음</span>'}</p>
      ${it.cause?`<p class="k">계기 (${esc(it.cause.label||"AI 추정")})</p><p>${esc(it.cause.cause)}</p>${(it.cause.basis||[]).length?`<p class="note">근거: ${it.cause.basis.map(esc).join(" · ")}. 확인된 원인이 아니라 추정이에요.</p>`:""}${it.season?`<p class="note">고객 화면에 '추정'으로 보이는 문장: ${esc(it.season.text)}</p>`:""}`:'<p class="k">계기</p><p class="note">추정할 근거를 찾지 못했어요.</p>'}
      ${it.ask?`<p class="note">고객 화면 링크: "${esc(it.ask)}"</p>`:""}</div>
   </div>`}

// ── 비교 바구니 (2026-12-02 화면 나누기 3단계) ───────────────────────────
// 표마다 [+비교] (data-cmp="키워드") — 누르면 이 탭 브라우저에 담고, 하나 이상이면 오른쪽 아래 작은 막대(접을 수 있음).
// 비교 화면 주소의 kw 가 바구니보다 먼저 (공유받은 주소는 그대로 열림).
const CMP_KEY="trends:compare", CMP_MAX=4;
function cmpGet(){try{return JSON.parse(localStorage.getItem(CMP_KEY)||"[]").filter(x=>typeof x==="string").slice(0,CMP_MAX)}catch(e){return[]}}
function cmpSet(a){try{localStorage.setItem(CMP_KEY,JSON.stringify(a.slice(0,CMP_MAX)))}catch(e){}cmpBar()}
function cmpAdd(kw){const a=cmpGet();if(a.includes(kw)){cmpBar(`'${kw}'은(는) 이미 담겨 있어요`);return}
  if(a.length>=CMP_MAX){cmpBar(`최대 ${CMP_MAX}개까지 — 하나를 빼고 담아 주세요`);return}a.push(kw);cmpSet(a);cmpBar(`'${kw}' 담음`)}
function cmpBtn(kw){return `<button type="button" class="cmp-add" data-cmp="${esc(kw)}" title="비교 바구니에 담기">+비교</button>`}
function cmpUrl(kws,o){const q=new URLSearchParams({kw:kws.join(",")});Object.entries(o||{}).forEach(([k,v])=>{if(v)q.set(k,v)});return "/admin/trends/compare?"+q.toString()}
function cmpBar(msg){let b=document.getElementById("cmp-bar");const a=cmpGet();
  if(!a.length&&!msg){if(b)b.remove();return}
  if(!b){b=document.createElement("div");b.id="cmp-bar";b.setAttribute("role","region");b.setAttribute("aria-label","비교 바구니");document.body.append(b)}
  let folded=false;try{folded=sessionStorage.getItem("trends:cmpfold")==="1"}catch(e){}
  b.className=folded?"fold":"";
  b.innerHTML=folded?`<button type="button" data-cmpfold="0">비교 ${a.length} ▴</button>`
    :`<b>비교 ${a.length}/${CMP_MAX}</b> ${a.map(k=>`<span class="chip">${esc(k)}<button type="button" data-cmpdel="${esc(k)}" aria-label="${esc(k)} 빼기">×</button></span>`).join(" ")}
      ${a.length>=2?`<a class="btn primary" href="${esc(cmpUrl(a))}">비교 보기</a>`:'<span class="note">하나 더 담으면 비교할 수 있어요</span>'}
      ${a.length?'<button type="button" class="btn" data-cmpclear>비우기</button>':""}<button type="button" class="btn" data-cmpfold="1" aria-label="접기">▾</button>
      ${msg?`<span class="note" id="cmp-msg">${esc(msg)}</span>`:""}`}
document.addEventListener("click",e=>{const t=e.target.closest("[data-cmp],[data-cmpdel],[data-cmpclear],[data-cmpfold]");if(!t)return;
  e.preventDefault();e.stopPropagation();   // 캡처 단계 — 표 행을 누른 것으로 치지 않음 (상세로 넘어가지 않게)
  if(t.dataset.cmp!=null)cmpAdd(t.dataset.cmp);
  else if(t.dataset.cmpdel!=null)cmpSet(cmpGet().filter(k=>k!==t.dataset.cmpdel));
  else if(t.hasAttribute("data-cmpclear"))cmpSet([]);
  else{try{sessionStorage.setItem("trends:cmpfold",t.dataset.cmpfold)}catch(_){}cmpBar()}},true);
document.addEventListener("DOMContentLoaded",()=>cmpBar());

// ── 여러 키워드 선 그래프 (비교 화면) — 같은 날짜 축, 지표마다 따로 ─────────────
const CMP_COLORS=["#1d5fa8","#b42318","#1f7a4a","#9a6200"];
function dayAxis(start,end){const out=[];let d=new Date(start+"T00:00:00Z");const e=new Date(end+"T00:00:00Z");
  while(d<=e){out.push([d.toISOString().slice(0,10)]);d=new Date(d.getTime()+864e5)}return out}
function multiChart(axis,lines,{kind,label}){ // lines: [{name, points:{date:value}}] · kind: "rank"(1위 위) | "index"(0~100)
  const w=760,h=220,p=30,n=axis.length;if(!n)return"";
  const x=i=>p+i*(w-2*p)/Math.max(n-1,1);
  const y=kind==="rank"?(r=>p+(Math.min(r,501)-1)*(h-2*p)/500):(v=>h-p-v*(h-2*p)/100);
  const grid=(kind==="rank"?[1,100,250,500]:[0,50,100]).map(v=>`<line x1="${p}" x2="${w-p}" y1="${y(v)}" y2="${y(v)}" stroke="#eef1f5"/><text x="2" y="${y(v)+4}" font-size="10" fill="#8494a5">${kind==="rank"?v+"위":v}</text>`).join("");
  const paths=lines.map((l,j)=>{let d="",open=false;axis.forEach((a,i)=>{const v=l.points[a[0]];if(v==null){open=false;return}d+=(open?" L":" M")+`${x(i).toFixed(1)},${y(v).toFixed(1)}`;open=true});
    return `<path d="${d.trim()}" fill="none" stroke="${CMP_COLORS[j%CMP_COLORS.length]}" stroke-width="1.8"><title>${esc(l.name)}</title></path>`}).join("");
  const legend=lines.map((l,j)=>`<span style="display:inline-flex;align-items:center;gap:4px;margin-right:12px"><i style="width:14px;height:3px;background:${CMP_COLORS[j%CMP_COLORS.length]};display:inline-block"></i>${esc(l.name)}</span>`).join("");
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}">${grid}${dateTicks(axis,x,p,h)}${paths}</svg><p class="note">${legend}</p>`}

// ── 시세 조회 (2026-12-03) — KAMIS 소매·도매 · 참가격 · 수산물을 한 칸에. 트렌드 › 시세 · 키워드 상세가 같이 쓴다 ──
const plWon=v=>v==null?"—":Math.round(v).toLocaleString("ko-KR")+"원";
const plPct=v=>v==null?'<span class="note">—</span>':`<b style="color:${v>0?"#b42318":v<0?"#1d5fa8":"inherit"}">${v>0?"+":""}${v}%</b>`;
function plSpark(series,w=180,h=30){
  const vals=(series||[]).map(s=>s[1]); if(vals.length<2) return '<span class="note">점 부족</span>';
  const lo=Math.min(...vals),hi=Math.max(...vals),n=vals.length,x=i=>2+i*(w-4)/(n-1),y=v=>hi===lo?h/2:2+(hi-v)*(h-4)/(hi-lo);
  const p=vals.map((v,i)=>`${i?"L":"M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="1년 시세 곡선"><path d="${p}" fill="none" stroke="#1d5fa8" stroke-width="1.5"/></svg>`}
function plTable(title,src,blk,{rank=true,extra=""}={}){
  const gs=(blk&&blk.groups)||[];
  const head=`<h3 style="margin:14px 0 6px">${title} <small class="note" style="font-weight:400">${esc(src)}${blk&&blk.item?` · 품목 ${esc(blk.item)}`:""}</small></h3>${extra}`;
  if(blk&&blk.error) return head+`<p class="note" style="color:#b42318">${esc(blk.error)}</p>`;
  if(!gs.length) return head+`<p class="note">${esc((blk&&blk.note)||"이 검색어에 맞는 자료가 없어요.")}</p>`;
  return head+`<div class="scroll"><table><thead><tr><th>품종·규격</th>${rank?"<th>등급</th>":""}<th>최근</th><th>4주 전 대비</th><th>1년 전 대비</th><th>1년 흐름</th><th>관측</th></tr></thead><tbody>${
    gs.map(g=>`<tr><td><b>${esc(g.kind)}</b>${g.source?`<br><small class="note">${esc(g.source)}</small>`:""}${g.unit?` <small class="note">${esc(g.unit)}</small>`:""}</td>${rank?`<td>${esc(g.rank||"")}</td>`:""}
      <td>${g.price==null?'<span class="note">받아 둔 값 없음</span>':`${plWon(g.price)}<br><small class="note">${esc(g.last)}${g.stores?` · 업소 ${g.stores}곳 중앙값`:""}</small>${g.dropped?`<br><small style="color:#b42318">${esc(g.dropped)}</small>`:""}`}</td>
      <td>${plPct(g.vs_m1)}${g.m1?`<br><small class="note">${plWon(g.m1)}</small>`:""}</td><td>${plPct(g.vs_y1)}${g.y1?`<br><small class="note">${plWon(g.y1)}</small>`:""}</td>
      <td>${plSpark(g.series)}</td><td><small class="note">${g.n||0}점${g.first?`<br>${esc(g.first)}~`:""}</small></td></tr>`).join("")}</tbody></table></div>${blk.more?`<p class="note">그 밖 ${blk.more}개 묶음은 줄였어요.</p>`:""}`}
function plCustomer(c){
  if(!c) return '<p class="note">고객 답에는 시세 칸이 붙지 않아요 (시세가 있는 품목이 아니거나 자료가 오래됐어요).</p>';
  const md=esc(c.md||"").replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").split("\n").filter(Boolean).map(l=>l.startsWith("- ")?`<li>${l.slice(2)}</li>`:`<p style="margin:4px 0">${l}</p>`).join("").replace(/(<li>.*<\/li>)/s,"<ul style='margin:4px 0 4px 18px'>$1</ul>");
  return `<div style="border:1px solid #d0d7e2;border-radius:10px;padding:10px 14px;background:#fafbfd">${md}${(c.notes||[]).length?`<p class="note" style="margin-top:6px">${c.notes.map(esc).join(" ")}</p>`:""}</div>`}
function plHtml(r){
  const cg=r.chamga||{};
  const cgBtns=`<p class="row" style="gap:6px"><button type="button" class="btn" data-pl-fetch="1">참가격 최근 조사 받기</button><button type="button" class="btn" data-pl-fetch="2">참가격 1년 받기 (조금 걸려요)</button><small class="note">격주 금요일 조사 · 받아 둔 조사일 ${cg.days??0}개 · ${cg.fresh?"신선식품":"이름이 겹치는 생필품"}</small></p>`;
  return `<h3 style="margin:6px 0">고객 답에 붙는 '요즘 시세'</h3>${plCustomer(r.customer)}
    ${plTable("KAMIS 소매","농산물유통정보 · 일별 소매 조사",r.kamis_retail)}
    ${plTable("KAMIS 도매","농산물유통정보 · 일별 도매 경락",r.kamis_wholesale)}
    ${plTable("참가격 소매","한국소비자원 · 업소별 조사 가격 중앙값",cg,{rank:false,extra:cgBtns})}
    ${(r.fish&&r.fish.groups||[]).length?plTable("수산물","해수부 산지 위판 · 노량진 경락",r.fish,{rank:false}):""}`}
async function mountPriceLookup(el,kw,fetch=0,asOf=""){
  if(!kw){el.innerHTML='<p class="note">검색어를 넣어 주세요.</p>';return}
  el.innerHTML=`<p class="note">${fetch?"참가격을 받는 중… (1년은 1분쯤 걸려요)":"불러오는 중…"}</p>`;
  const qs=new URLSearchParams({q:kw,fetch:String(fetch)}); if(asOf) qs.set("as_of",asOf);
  try{const r=await api("/admin/api/trends/prices/lookup?"+qs.toString());
    el.innerHTML=plHtml(r);
    el.querySelectorAll("[data-pl-fetch]").forEach(b=>b.addEventListener("click",()=>mountPriceLookup(el,kw,+b.dataset.plFetch,asOf)))}
  catch(e){el.innerHTML=`<div class="err">${esc(e.message)}</div>`}}
