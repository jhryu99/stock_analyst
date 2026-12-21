const $ = (id) => document.getElementById(id);
const fmtNum = (value, digits = 2) => Number(value).toLocaleString('ko-KR', {maximumFractionDigits: digits});
const pctClass = (n) => Number(n) > 0 ? 'positive' : Number(n) < 0 ? 'negative' : 'neutral';
const dateText = (v) => { if (!v) return ''; const d = new Date(v); return Number.isNaN(d.getTime()) ? String(v) : d.toLocaleString('ko-KR', {dateStyle:'short', timeStyle:'short'}); };
function addText(el, text) { el.textContent = text == null ? '' : String(text); }
function makeFeedItem(row, fallbackKind) {
  const wrap = document.createElement('div'); wrap.className = 'feed-item';
  const a = document.createElement('a'); a.className = 'feed-title'; a.href = row.url || '#'; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = row.title || '제목 없음';
  const meta = document.createElement('div'); meta.className = 'feed-meta'; meta.textContent = `${row.publisher || fallbackKind} · ${dateText(row.published_at)}`;
  wrap.append(a, meta);
  if (row.text) { const desc = document.createElement('div'); desc.className = 'feed-desc'; desc.textContent = row.text.slice(0, 220); wrap.append(desc); }
  return wrap;
}
function renderMarket(rows) {
  const grid = $('market-grid'); grid.replaceChildren();
  if (!rows?.length) { grid.textContent = '수집된 시세가 없습니다. API 제공 상태를 확인하십시오.'; return; }
  rows.forEach(row => {
    const card = document.createElement('div'); card.className = 'market-card';
    const name = document.createElement('div'); name.className = 'market-name'; name.textContent = row.name;
    const value = document.createElement('div'); value.className = 'market-value'; value.textContent = fmtNum(row.value);
    const change = document.createElement('div'); change.className = `market-change ${pctClass(row.change_pct)}`; change.textContent = `${Number(row.change_pct) > 0 ? '+' : ''}${fmtNum(row.change_pct)}% (${Number(row.change) > 0 ? '+' : ''}${fmtNum(row.change)})`;
    card.append(name, value, change); grid.append(card);
  });
}
function renderWatchlist(rows) {
  const grid = $('watchlist-grid'); grid.replaceChildren();
  if (!rows?.length) { grid.textContent = '관심 종목 시세가 없습니다.'; return; }
  rows.forEach(row => {
    const card = document.createElement('div'); card.className = 'watch-card';
    const name = document.createElement('div'); name.className = 'watch-name'; name.textContent = row.name;
    const value = document.createElement('div'); value.className = 'watch-value'; value.textContent = fmtNum(row.value);
    const change = document.createElement('div'); change.className = `market-change ${pctClass(row.change_pct)}`; change.textContent = `${Number(row.change_pct) > 0 ? '+' : ''}${fmtNum(row.change_pct)}%`;
    const sym = document.createElement('div'); sym.className = 'watch-symbol'; sym.textContent = row.symbol;
    card.append(name, value, change, sym); grid.append(card);
  });
}

const DEFAULT_WATCH = ['005930.KS','000660.KS','NVDA','AAPL','SMH'];
let marketData = null;
let quoteRows = [];
function readWatch() {
  try { const v = JSON.parse(localStorage.getItem('pmi_watchlist') || 'null'); return Array.isArray(v) ? v : DEFAULT_WATCH; }
  catch { return DEFAULT_WATCH; }
}
function saveWatch(rows) { localStorage.setItem('pmi_watchlist', JSON.stringify(rows)); }
function cleanSymbol(raw) {
  let s = String(raw || '').trim().toUpperCase().replace(/\s+/g,'');
  if (/^\d{6}$/.test(s)) s += '.KS';
  return /^[A-Z0-9.^=-]{1,16}(\.KS|\.KQ)?$/.test(s) ? s : '';
}
function displaySymbol(s) { return s.replace(/\.KS$|\.KQ$/,''); }
function findQuote(symbol) { return quoteRows.find(q => String(q.symbol).toUpperCase() === symbol || String(q.symbol).toUpperCase() === displaySymbol(symbol)); }
function renderPersonalWatch() {
  const host = $('my-watchlist'); if (!host) return;
  host.replaceChildren();
  const list = readWatch();
  if (!list.length) { host.textContent = '관심 종목이 없습니다. 위 입력창에서 종목을 추가하십시오.'; return; }
  list.forEach(symbol => {
    const q = findQuote(symbol) || {};
    const card = document.createElement('button'); card.type='button'; card.className='watch-card personal-watch-card';
    const name = document.createElement('div'); name.className='watch-name'; name.textContent=q.name || displaySymbol(symbol);
    const val = document.createElement('div'); val.className='watch-value'; val.textContent=q.value == null ? '시세 확인 중' : fmtNum(q.value);
    const ch = document.createElement('div'); ch.className='market-change '+pctClass(q.change_pct); ch.textContent=q.change_pct == null ? '상세 보기' : `${Number(q.change_pct)>0?'+':''}${fmtNum(q.change_pct)}%`;
    const sym = document.createElement('div'); sym.className='watch-symbol'; sym.textContent=displaySymbol(symbol)+' · 상세 분석 열기';
    card.append(name,val,ch,sym); card.addEventListener('click',()=>showStockDetail(symbol)); host.append(card);
  });
}
function addSymbol(event) {
  event.preventDefault(); const input=$('symbol-input'); const symbol=cleanSymbol(input.value);
  if (!symbol) { input.setCustomValidity('종목코드 또는 티커 형식을 확인하십시오.'); input.reportValidity(); return; }
  input.setCustomValidity(''); const list=readWatch();
  if (!list.includes(symbol)) { list.unshift(symbol); saveWatch(list); }
  input.value=''; renderPersonalWatch(); showStockDetail(symbol);
}
function showStockDetail(symbol) {
  const panel=$('stock-detail'); if (!panel) return;
  const q=findQuote(symbol)||{}; const name=q.name||displaySymbol(symbol);
  panel.hidden=false; panel.replaceChildren();
  const head=document.createElement('div'); head.className='detail-head';
  const left=document.createElement('div');
  const eyebrow=document.createElement('div'); eyebrow.className='eyebrow'; eyebrow.textContent='STOCK INTELLIGENCE';
  const h=document.createElement('h2'); h.textContent=`${name} (${displaySymbol(symbol)})`;
  const price=document.createElement('div'); price.className='detail-price'; price.textContent=q.value==null?'시세 데이터 미제공':fmtNum(q.value);
  const change=document.createElement('div'); change.className='market-change '+pctClass(q.change_pct); change.textContent=q.change_pct==null?'가격 변동 데이터 확인 필요':`${Number(q.change_pct)>0?'+':''}${fmtNum(q.change_pct)}%`;
  left.append(eyebrow,h,price,change);
  const close=document.createElement('button'); close.className='secondary-button'; close.textContent='상세 닫기'; close.onclick=()=>{panel.hidden=true;};
  head.append(left,close); panel.append(head);
  const tabs=document.createElement('div'); tabs.className='detail-tabs';
  ['요약','차트','실적·일정','뉴스','손익 계산'].forEach((t,i)=>{const b=document.createElement('a');b.href=['#detail-summary','#detail-chart','#detail-events','#detail-news','#detail-pnl'][i];b.textContent=t;tabs.append(b);}); panel.append(tabs);
  const summary=document.createElement('div'); summary.id='detail-summary'; summary.className='detail-block';
  summary.innerHTML='<h3>종목 요약</h3><p>종목별 상세 리포트는 수집된 데이터가 연결되는 범위에서 표시됩니다. 현재 가격·뉴스·공시·AI 분석은 데이터 갱신 결과를 기준으로 하며, 제공되지 않은 항목은 임의로 생성하지 않습니다.</p>';
  const meta=document.createElement('div');meta.className='detail-metrics';
  [['현재가',q.value==null?'데이터 없음':fmtNum(q.value)],['등락률',q.change_pct==null?'데이터 없음':`${fmtNum(q.change_pct)}%`],['통화',symbol.endsWith('.KS')||symbol.endsWith('.KQ')?'KRW':'USD'],['데이터 기준',marketData?.generated_at?dateText(marketData.generated_at):'마지막 업데이트 확인 필요']].forEach(([k,v])=>{const box=document.createElement('div');box.className='metric-box';const a=document.createElement('span');a.textContent=k;const b=document.createElement('strong');b.textContent=v;box.append(a,b);meta.append(box);});summary.append(meta);panel.append(summary);
  const chart=document.createElement('div');chart.id='detail-chart';chart.className='detail-block';chart.innerHTML='<h3>가격 차트</h3><p>TradingView 차트 · 시세는 제공자 기준이며 지연될 수 있습니다.</p>';
  const frame=document.createElement('iframe');frame.className='chart-frame';frame.loading='lazy';frame.title=name+' 가격 차트';
  let tv=symbol; if(symbol.endsWith('.KS')) tv='KRX:'+displaySymbol(symbol); else if(symbol.endsWith('.KQ')) tv='KOSDAQ:'+displaySymbol(symbol);
  frame.src='https://s.tradingview.com/widgetembed/?frameElementId=tradingview_'+encodeURIComponent(symbol)+'&symbol='+encodeURIComponent(tv)+'&interval=D&hidesidetoolbar=1&symboledit=1&saveimage=0&toolbarbg=%23080d16&theme=dark&style=1&timezone=Asia%2FSeoul&withdateranges=1&hideideas=1'; chart.append(frame);panel.append(chart);
  const events=document.createElement('div');events.id='detail-events';events.className='detail-block';events.innerHTML='<h3>실적 · 공시 · 일정</h3><p>이 영역은 해당 종목으로 분류된 공시와 실적 발표 자료가 수집되면 표시됩니다.</p>';
  const relevant=(marketData?.filings||[]).concat(marketData?.broker_reports||[]).filter(x=>(x.title||'').toUpperCase().includes(displaySymbol(symbol))||(x.text||'').toUpperCase().includes(displaySymbol(symbol))).slice(0,6);
  relevant.forEach(x=>events.append(makeFeedItem(x,'관련 자료')));panel.append(events);
  const news=document.createElement('div');news.id='detail-news';news.className='detail-block';news.innerHTML='<h3>관련 뉴스</h3>';
  const items=(marketData?.news||[]).filter(x=>(x.title||'').toUpperCase().includes(displaySymbol(symbol))||(x.text||'').toUpperCase().includes(displaySymbol(symbol))).slice(0,8);
  if(items.length) items.forEach(x=>news.append(makeFeedItem(x,'뉴스'))); else {const p=document.createElement('p');p.textContent='현재 저장된 뉴스 중 종목명이 확인되는 항목이 없습니다.';news.append(p);} panel.append(news);
  const fundamentals=document.createElement('div');fundamentals.className='detail-block';fundamentals.innerHTML='<h3>기초자산 · 기업 정보</h3><p>기업 개요, ETF 구성 자산, 밸류에이션 및 재무지표는 신뢰할 수 있는 원천 데이터 연결 후 표시합니다. 확인되지 않은 수치나 구성 비중은 표시하지 않습니다.</p>';panel.append(fundamentals);
  const macro=document.createElement('div');macro.className='detail-block';macro.innerHTML='<h3>금리 · 거시경제 변수</h3><p>미국 기준금리, 국채금리, 물가 및 환율 변화 중 해당 종목에 영향을 줄 수 있는 변수는 일일 브리핑의 거시 모니터링과 함께 확인하십시오.</p>';panel.append(macro);
  const dividends=document.createElement('div');dividends.className='detail-block';dividends.innerHTML='<h3>배당 · 분배금</h3><p>배당락일, 지급일, 배당금 및 분배율은 공식 공시 또는 운용사 자료가 연결되면 표시합니다.</p>';panel.append(dividends);
  const pnl=document.createElement('div');pnl.id='detail-pnl';pnl.className='detail-block';pnl.innerHTML='<h3>내 손익 계산</h3><div class="pnl-inputs"><label>평균 매수가<input id="pnl-cost" type="number" min="0" step="any" placeholder="매수가"></label><label>보유 수량<input id="pnl-qty" type="number" min="0" step="any" placeholder="수량"></label></div><div id="pnl-result" class="pnl-result">매수가와 수량을 입력하면 손익을 계산합니다.</div><p class="detail-note">입력값은 이 기기의 브라우저에만 저장되지 않으며, 화면 계산에만 사용됩니다.</p>';
  pnl.querySelectorAll('input').forEach(el=>el.addEventListener('input',()=>{const c=Number($('pnl-cost').value),n=Number($('pnl-qty').value);$('pnl-result').textContent=(c>0&&n>0&&q.value!=null)?`평가금액 ${fmtNum(q.value*n)} · 손익 ${fmtNum((q.value-c)*n)} (${fmtNum((q.value/c-1)*100)}%)`:'매수가와 수량을 입력하면 손익을 계산합니다.';}));panel.append(pnl);
  panel.scrollIntoView({behavior:'smooth',block:'start'});
}

function renderList(id, rows, kind) {
  const el = $(id); el.replaceChildren();
  if (!rows?.length) { el.textContent = '수집된 항목이 없습니다. 수집원 설정 또는 API 키를 확인하십시오.'; return; }
  rows.forEach(row => el.append(makeFeedItem(row, kind)));
}
function renderReport(data) {
  const report = data.report || {};
  addText($('headline'), report.headline || '오늘의 시장 브리핑');
  addText($('executive-summary'), report.executive_summary || '분석 요약이 아직 생성되지 않았습니다.');
  addText($('market-overview'), report.market_overview || '분석 내용이 없습니다.');
  addText($('generated-at'), `최종 업데이트: ${dateText(data.generated_at)}`);
  addText($('market-date'), data.date || '-');
  const themes = $('key-themes'); themes.replaceChildren();
  (report.key_themes || []).forEach(t => {
    const box = document.createElement('div'); box.className = 'theme';
    const h = document.createElement('h3'); h.textContent = t.title || '핵심 테마';
    const p = document.createElement('p'); p.textContent = t.analysis || '';
    box.append(h, p); themes.append(box);
  });
  const v = data.verification || {};
  addText($('verified-count'), v.verified_count ?? 0); addText($('review-count'), v.review_count ?? 0); addText($('conflict-count'), v.conflict_count ?? 0);
  const badge = $('verification-badge'); badge.textContent = `검증 완료 ${v.verified_count ?? 0}건 · 추가 확인 ${v.review_count ?? 0}건`;
  const list = $('verification-list'); list.replaceChildren();
  const sourceMap = new Map((data.sources || []).map(source => [source.id, source]));
  (v.verifications || []).slice(0, 6).forEach(item => {
    const div = document.createElement('div'); div.className = 'verification-item ' + (item.status === 'verified' ? 'ok' : item.status === 'conflict' ? 'conflict' : '');
    const label = document.createElement('div');
    label.textContent = `${item.status === 'verified' ? '검증 완료' : item.status === 'conflict' ? '정보 상충' : '추가 확인'} · ${item.statement}`;
    div.append(label);
    (item.evidence_ids || []).slice(0, 3).forEach(id => {
      const source = sourceMap.get(id); if (!source?.url) return;
      const a = document.createElement('a'); a.href = source.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
      a.textContent = `근거: ${source.publisher || source.title || id}`; a.className = 'evidence-link'; div.append(a);
    });
    list.append(div);
  });
  const next = $('next-session'); next.replaceChildren();
  (report.next_session_plan || []).forEach(t => { const li = document.createElement('li'); li.textContent = t; next.append(li); });
  const macro = $('macro-watch'); macro.replaceChildren();
  (report.macro_watch || []).forEach(item => {
    const div = document.createElement('div'); div.className = 'macro-item';
    const head = document.createElement('strong'); head.textContent = `${item.item || '변수'} · ${item.direction || 'uncertain'}`;
    const desc = document.createElement('p'); desc.textContent = item.why_it_matters || '';
    div.append(head, desc); macro.append(div);
  });
  const risks = $('risk-list'); risks.replaceChildren();
  (report.risk_checklist || []).forEach(t => { const li = document.createElement('li'); li.textContent = t; risks.append(li); });
  const notes = $('watchlist-notes'); notes.replaceChildren();
  (report.watchlist_notes || []).forEach(item => {
    const div = document.createElement('div'); div.className = 'watch-note';
    const strong = document.createElement('strong'); strong.textContent = item.name || '종목';
    const span = document.createElement('span'); span.textContent = item.view || '';
    div.append(strong, span); notes.append(div);
  });
  addText($('disclaimer'), data.disclaimer || report.limitations || '');
}
function renderAgents(rows) {
  const grid = $('agent-status'); grid.replaceChildren();
  (rows || []).forEach(row => {
    const card = document.createElement('div'); card.className = 'agent-card';
    const name = document.createElement('div'); name.className = 'agent-name'; name.textContent = row.agent;
    const detail = document.createElement('div'); detail.className = 'agent-detail'; detail.textContent = row.detail || '';
    const state = document.createElement('div'); state.className = `agent-state ${row.status}`; state.textContent = String(row.status || 'unknown').toUpperCase();
    card.append(name, detail, state); grid.append(card);
  });
}
async function boot() {
  try {
    const response = await fetch('./data/latest.json?ts=' + Date.now(), {cache:'no-store'});
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    marketData=data; quoteRows=(data.market?.watchlist || []).concat(data.market?.quotes || []); renderReport(data); renderMarket(data.market?.quotes || []); renderWatchlist(data.market?.watchlist || []); renderPersonalWatch();
    renderList('news-list', data.news, '뉴스'); renderList('filing-list', data.filings, '공시');
    renderList('research-list', data.broker_reports, '증권사 리포트'); renderAgents(data.agent_status || []);
  } catch (err) {
    addText($('headline'), '데이터를 불러오지 못했습니다.');
    addText($('executive-summary'), `배포된 data/latest.json을 확인하십시오. (${err.message})`);
  }
}
$('add-symbol-form')?.addEventListener('submit', addSymbol);
boot();
