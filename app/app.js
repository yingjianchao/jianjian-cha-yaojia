const PROVINCES = ['北京','天津','河北','山西','内蒙古','辽宁','吉林','黑龙江','上海','江苏','浙江','安徽','福建','江西','山东','河南','湖北','湖南','广东','广西','海南','重庆','四川','贵州','云南','西藏','陕西','甘肃','青海','宁夏','新疆'];
const CHANNELS = ['医院','定点药店','互联网药店','公立医院','国家集采'];
const PTYPES = ['集采中选价','中选价','零售价','平台页面价','政府指导价'];
const PRICE_TYPE_HELP = {
  '集采中选价': '国家药品集中带量采购的中选价格。公立医院通常按此价零差率销售给患者；药店售价可能不同，不一定等于您在药店买到的价格。',
  '中选价': '药品集中采购中选价格，含义同「集采中选价」。',
  '零售价': '医疗机构或药店对外公示的实际销售价格，患者按此价购买。',
  '平台页面价': '互联网药店平台商品页面展示的价格，会随促销、多盒装等变化；处方药需凭处方购买。',
  '政府指导价': '政府制定的医疗服务项目价格标准，公立医疗机构按此执行；不同城市、医院等级可能不同。'
};
let rows = [];
let currentList = [];
let visibleLimit = 300;
const PAGE_SIZE = 300;
const OPTIONAL_COLS = ['code','city','captured_at','note'];
const visibleCols = new Set();
try {
  JSON.parse(localStorage.getItem('jjcyj_cols') || '[]').forEach(c => {
    if (OPTIONAL_COLS.includes(c)) visibleCols.add(c);
  });
} catch (e) {}

function $(id) { return document.getElementById(id); }
function fillSelect(sel, vals) { vals.forEach(v => { const o=document.createElement('option'); o.value=v; o.textContent=v; sel.appendChild(o); }); }
function showNotice(msg) { const n=$('notice'); n.textContent=msg; n.style.display='block'; }
function cell(row, key, cls) { const td=document.createElement('td'); if(cls) td.className=cls; td.textContent=row[key] ?? ''; return td; }

function drugNameCell(r) {
  const td = document.createElement('td');
  const n = document.createElement('div');
  if (r.wiki_url) {
    const a = document.createElement('a');
    a.href = r.wiki_url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.className = 'drug-link';
    a.textContent = r.name;
    a.title = r.wiki_direct
      ? ('维基百科：' + (r.wiki_title || r.name))
      : ('在维基百科搜索：' + (r.wiki_title || r.name));
    n.appendChild(a);
  } else {
    n.textContent = r.name;
  }
  td.appendChild(n);
  const m = document.createElement('div');
  m.className = 'muted';
  m.textContent = '通用名：' + (r.generic_name || '—');
  td.appendChild(m);
  return td;
}

function updateColumns() {
  document.querySelectorAll('th[data-col]').forEach(th => {
    const col = th.dataset.col;
    th.classList.toggle('col-hidden', OPTIONAL_COLS.includes(col) && !visibleCols.has(col));
  });
  document.querySelectorAll('.col-toggle').forEach(btn => {
    const on = visibleCols.has(btn.dataset.col);
    btn.classList.toggle('active', on);
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
  try { localStorage.setItem('jjcyj_cols', JSON.stringify([...visibleCols])); } catch (e) {}
}

function renderProvinces() {
  const host=$('provGrid'); host.textContent='';
  PROVINCES.forEach(p => {
    const box=document.createElement('div'); box.className='prov';
    const b=document.createElement('b'); b.textContent=p; box.appendChild(b);
    const chips=document.createElement('div'); chips.className='chips';
    const hit=rows.filter(r => r.province===p);
    const ch=[...new Set(hit.map(r=>r.channel))];
    if(!ch.length){ const s=document.createElement('span'); s.className='chip empty'; s.textContent='暂无公开数据'; chips.appendChild(s); }
    else ch.forEach(c=>{ const s=document.createElement('span'); s.className='chip'; s.textContent=c; chips.appendChild(s); });
    box.appendChild(chips); host.appendChild(box);
  });
}

function renderTable() {
  const q=($('q').value||'').trim().toLowerCase();
  const pv=$('fProv').value, cv=$('fChannel').value, tv=$('fType').value;
  currentList=rows.filter(r=>{
    if(pv && r.province!==pv && !String(r.province).includes(pv)) return false;
    if(cv && r.channel!==cv) return false;
    if(tv && r.price_type!==tv) return false;
    if(!q) return true;
    return [r.name,r.generic_name,r.spec,r.manufacturer,r.province,r.city,r.channel,r.price_type,r.note].join(' ').toLowerCase().includes(q);
  }).sort((a,b)=>a.price-b.price || String(a.name).localeCompare(String(b.name),'zh-CN'));
  visibleLimit=PAGE_SIZE;
  $('empty').style.display=currentList.length?'none':'block';
  $('count').textContent='当前匹配 '+currentList.length+' 条 / 共收录 '+rows.length+' 条';
  paintRows();
}

function paintRows() {
  const tbody=$('tbody'); tbody.textContent='';
  currentList.slice(0,visibleLimit).forEach(r=>{
    const tr=document.createElement('tr');
    tr.appendChild(drugNameCell(r));
    if (visibleCols.has('code')) {
      const codeCell = document.createElement('td');
      codeCell.className = 'code';
      codeCell.textContent = r.code || '—';
      tr.appendChild(codeCell);
    }
    tr.appendChild(cell(r,'spec'));
    tr.appendChild(cell(r,'province'));
    if (visibleCols.has('city')) tr.appendChild(cell(r,'city'));
    tr.appendChild(cell(r,'channel'));
    const pt = cell(r,'price_type');
    const help = PRICE_TYPE_HELP[r.price_type];
    if (help) { pt.className = 'has-tip'; pt.setAttribute('data-tip', help); pt.title = help; }
    tr.appendChild(pt);
    const pc=document.createElement('td'); pc.className='price'; pc.textContent='¥'+Number(r.price).toFixed(2)+' / '+(r.unit||''); tr.appendChild(pc);
    const cs=document.createElement('td');
    if (r.source_url) {
      const a=document.createElement('a');
      a.href=r.source_url; a.target='_blank'; a.rel='noopener noreferrer';
      a.textContent=r.source||'来源链接'; cs.appendChild(a);
    } else { cs.textContent=r.source||''; }
    tr.appendChild(cs);
    if (visibleCols.has('captured_at')) tr.appendChild(cell(r,'captured_at'));
    if (visibleCols.has('note')) tr.appendChild(cell(r,'note'));
    tbody.appendChild(tr);
  });
  const btn=$('loadMore');
  if (btn) {
    btn.style.display = visibleLimit < currentList.length ? 'inline-block' : 'none';
    btn.textContent = '加载更多（已显示 '+Math.min(visibleLimit,currentList.length)+' / '+currentList.length+'）';
  }
}

fetch('data/prices.json')
  .then(r => { if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); })
  .then(d => {
    rows=d; $('loading').style.display='none';
    fillSelect($('fProv'),PROVINCES); fillSelect($('fChannel'),CHANNELS); fillSelect($('fType'),PTYPES);
    ['q','fProv','fChannel','fType'].forEach(id=>{ $(id).addEventListener('input',renderTable); $(id).addEventListener('change',renderTable); });
    const btn=$('loadMore');
    if (btn) btn.addEventListener('click',()=>{ visibleLimit+=PAGE_SIZE; paintRows(); });
    document.querySelectorAll('.col-toggle').forEach(b=>{
      b.addEventListener('click',()=>{
        const col=b.dataset.col;
        if (visibleCols.has(col)) visibleCols.delete(col); else visibleCols.add(col);
        updateColumns(); paintRows();
      });
    });
    updateColumns();
    renderProvinces(); renderTable();
  })
  .catch(err => { $('loading').style.display='none'; showNotice('价格数据加载失败：'+err.message); });
