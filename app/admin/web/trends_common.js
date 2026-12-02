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
  if(pr.status!=="ok")return `<p class="note"><b>시세</b> ${esc(pr.why||"자료 없음")}</p>`;
  const w=760,h=150,p=30,n=series.length; if(!n)return"";
  const at=Object.fromEntries(pr.series);const vals=pr.series.map(v=>v[1]);const lo=Math.min(...vals),hi=Math.max(...vals);
  const x=i=>p+i*(w-2*p)/Math.max(n-1,1), y=v=>h-p-(v-lo)*(h-2*p)/((hi-lo)||1);
  let path="",cnt=0;series.forEach((s,i)=>{const v=at[s[0]];if(v==null)return;path+=(cnt?" L":" M")+`${x(i).toFixed(1)},${y(v).toFixed(1)}`;cnt++});
  if(!cnt)return `<p class="note"><b>시세</b> 이 기간에는 ${esc(pr.item)} 시세 관측이 없어요.</p>`;
  const inRange=pr.series.filter(v=>v[0]>=series[0][0]&&v[0]<=series[n-1][0]);const f=inRange[0],l=inRange[inRange.length-1];
  const pct=f&&l&&f[1]?((l[1]-f[1])*100/f[1]).toFixed(1):null;
  const won=v=>Number(v).toLocaleString()+"원";
  const grid=[hi,lo].map(v=>`<line x1="${p}" x2="${w-p}" y1="${y(v)}" y2="${y(v)}" stroke="#eef1f5"/><text x="2" y="${y(v)+4}" font-size="10" fill="#8494a5">${(v/1000).toFixed(v>=10000?0:1)}천</text>`).join("");
  return `<h4 style="margin:14px 0 4px">${esc(pr.cls_label)}가 흐름 <small class="note">${esc(pr.item)} ${esc(pr.kind)} ${esc(pr.rank)} (${esc(pr.unit)}) · ${esc(pr.source)}${pr.via?` · ${esc(pr.via)}로 연결`:""}</small></h4>
   <svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(pr.cls_label)}가 흐름">${grid}${dateTicks(series,x,p,h)}<path d="${path.trim()}" fill="none" stroke="#b45309" stroke-width="1.8"/></svg>
   <p class="note">주황 선 = 그날 ${esc(pr.cls_label)}가(관측일만 — 거래 없는 날은 건너뜀). ${f&&l?`이 기간 ${esc(f[0])} ${won(f[1])} → ${esc(l[0])} ${won(l[1])} (${pct>0?"+":""}${pct}%)`:""}. 위 순위 그래프와 날짜 축이 같아요 — 함께 움직여도 원인이라고 단정하지 않아요.${pr.note?` <b>${esc(pr.note)}</b>`:""}</p>`}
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
function surgeDetailHtml(it){ // 급상승 리포트 한 줄의 근거 (예전 '비교 분석' 칸 그대로)
  const b=it.blog||{}, g=it.google||{}, rk=it.rank_trend||{}, cr=it.cross||{parts:{}};
  return `<p class="k">① 데이터랩 검색량 (최근 60일, 이 키워드만 단독 조회한 상대 지수)</p>${it.series&&it.series.length?spark(it.series,it.onset):'<p class="note">지수 자료 없음</p>'}
   <div class="grid2" style="margin-top:12px">
    <div><p class="k">② 블로그 — 시작일 전후 제목 (본문은 가져오지 않음)</p>${TITLES(b.around_onset)}
      <p class="k">최근 글</p>${TITLES(b.latest)}
      <p class="note">${b.status==="ok"?`최근 ${b.posts}건이 ${b.span_days}일 동안 · 하루 ${b.per_day_recent}건(최근 7일) / ${b.per_day_before}건(그 전) · 단서 ${esc(Object.entries(b.clues||{}).map(([k,v])=>k+" "+v).join(", ")||"없음")}`:"블로그 결과 없음"}</p></div>
    <div><p class="k">③ 구글 트렌드 (rising 식품 검색어, 최근 14일)</p>${g.status==="ok"?`<ul class="list">${g.hits.map(h=>`<li>${esc(h.date)} · ${esc(h.query)} (${esc(h.type)} ${esc(h.value)})</li>`).join("")}</ul>`:`<p class="note">${g.status==="unavailable"?"구글 트렌드 데이터 미연결":"해당 없음"}</p>`}
      <p class="k">네이버 식품 키워드 순위 (빈 날은 순위 밖 또는 수집 없음)</p>
      <p class="mono">${(rk.series||[]).map(s=>`${s.date.slice(5)} ${s.rank??"·"}`).join("  ")||"없음"}</p>
      <p class="k">④ 교차 확인</p><p>${Object.entries(cr.parts||{}).map(([k,v])=>`<span class="pill ${v?"p-ok":"p-off"}">${esc(k)}</span>`).join(" ")||'<span class="note">없음</span>'}</p>
      ${it.cause?`<p class="k">계기 (${esc(it.cause.label||"AI 추정")})</p><p>${esc(it.cause.cause)}</p>`:""}
      ${it.ask?`<p class="note">고객 화면 링크: "${esc(it.ask)}"</p>`:""}</div>
   </div>`}
