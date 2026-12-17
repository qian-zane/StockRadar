'use strict';
const $=s=>document.querySelector(s), form=$('#filter'),dlg=$('dialog');
let zh=localStorage.language==='zh'||(!localStorage.language&&navigator.language.startsWith('zh')),offset=0,data,seq=0;
const tr=(en,cn)=>zh?cn:en;
function node(tag,text,cls=''){
  const n=document.createElement(tag);n.className=cls;n.textContent=text;return n
}
function options(name,items){
  const el=form.elements[name],old=el.value;
  el.replaceChildren(...items.map(([value,label])=>new Option(label,value)));
  if(items.some(([v])=>v===old))el.value=old;
}
function labels(){
  document.documentElement.lang=zh?'zh':'en';
  $('#title').textContent=tr('Market news desk','美股快讯');
  $('#lang').textContent=tr('中文','English');
  $('#edit').textContent=tr('Watchlist','自选股');
  $('#health').textContent=tr('Source health','数据源状态');
  $('#note').textContent=tr('Scores reflect headline rules. Verify the original source. Hours follow New York weekdays, without holiday adjustments.','评分来自标题规则，请核实原文。时段按纽约工作日划分，未扣除休市日。');
  form.elements.q.placeholder=tr('Search headlines','搜索标题');
  options('min',[['0',tr('All scores','全部评分')],['65','65+'],['80','80+'],['90','90+']]);
  options('hours',[['0',tr('History','全部历史')],['1','1h'],['24','24h'],['168','7d']]);
  options('direction',[['',tr('All signals','全部方向')],['positive',tr('Potential +','潜在利好')],['negative',tr('Potential −','潜在利空')],['neutral',tr('Review','待核实')]]);
  $('#editor h2').textContent=tr('Custom symbols','自定义代码');
  $('#editor p').textContent=tr('Separate tickers with commas or spaces. Index and popular lists are managed separately.','用空格或逗号分隔。指数与热门名单单独管理。');
  $('#cancel').textContent=tr('Cancel','取消');$('#save').textContent=tr('Save','保存');
}
function render(d){
  const states=Object.entries(d.status), healthy=states.filter(([,x])=>x.ok).length;
  $('#session').textContent=tr(d.session.toUpperCase(),{pre:'盘前',regular:'盘中',post:'盘后',closed:'休市时段'}[d.session])+' · ET';
  $('#clock').textContent=tr('LAST SYNC','最近同步')+'  /  '+new Date().toLocaleTimeString();
  $('#cards').replaceChildren(...[ [tr('Symbols','监控代码'),d.watchlist.length],[tr('Received · 24h','24 小时入库'),d.total],[tr('Score ≥ 80 · 24h','24 小时高分'),d.important],[tr('Healthy checks','检查正常'),healthy+' / '+states.length]].map(([k,v])=>{const n=node('div');n.append(node('small',k),node('b',v));return n}));
  options('source',[['',tr('All sources','全部来源')],...d.sources.map(v=>[v,v])]);
  $('#status').replaceChildren(...states.sort().map(([key,v])=>{
    const n=node('div','','row');n.title=new Date(v.time*1000).toLocaleString()+' '+(v.missing||[]).join(' ');
    n.append(node('span',key),node('span',v.ok?'● '+v.count+(v.ms!=null?' · '+v.ms+'ms':''):'! '+(v.code||v.error),v.ok?'good':'bad'));return n
  }));
  $('#notify').textContent='Telegram · '+(d.telegram?tr('Queued ','排队 ')+(d.delivery.queued||0)+tr(' / Failed ',' / 失败 ')+(d.delivery.failed||0):tr('Off','未配置'));
  const list=$('#list');list.replaceChildren();
  for(const r of d.events){
    const n=node('div','','event'),m=node('div','','meta'),a=node('a',r.title);
    a.href=r.url;a.target='_blank';a.rel='noopener noreferrer';
    const signal={positive:'潜在利好',negative:'潜在利空',neutral:'待核实'}[r.direction];
    m.append(node('b',r.ticker),node('span',r.source),node('span',r.score+' / '+tr(r.en,r.zh)),node('span',tr(r.direction,signal),r.direction),node('time',new Date(r.received*1000).toLocaleString()));
    n.append(m,a);if(zh&&r.translated)n.append(node('p',r.translated));
    n.append(node('small',tr('Published ','发布 ')+(r.published||'—')+'   ·   '+tr('Age at capture ','采集时距发布 ')+(r.lag==null?'—':Math.round(r.lag)+'s')));
    list.append(n)
  }
  if(!d.events.length)list.append(node('p',tr('No matching headlines. Check filters and source health.','暂无匹配快讯，请检查筛选条件及数据源状态。')));
  $('#prev').disabled=!offset;$('#next').disabled=!d.more;$('#page').textContent=offset/50+1;
}
async function refresh(){
  const id=++seq,p=new URLSearchParams(new FormData(form));
  p.set('offset',offset);if(+p.get('hours'))p.set('since',Date.now()/1000-p.get('hours')*3600);
  try{const res=await fetch('/api?'+p);if(!res.ok)throw Error();const next=await res.json();if(id===seq){data=next;render(data)}}
  catch{if(id===seq)$('#clock').textContent=tr('Update failed · check connection or ticker','更新失败，请检查连接或股票代码')}
}
form.onsubmit=ev=>{ev.preventDefault();offset=0;refresh()};
form.onchange=()=>form.requestSubmit();
$('#prev').onclick=()=>{offset-=50;refresh()};$('#next').onclick=()=>{offset+=50;refresh()};
$('#lang').onclick=()=>{zh=!zh;localStorage.language=zh?'zh':'en';labels();if(data)render(data)};
$('#edit').onclick=()=>{if(data){$('textarea').value=data.custom.join(' ');dlg.showModal()}};
$('#cancel').onclick=()=>dlg.close();
$('#editor').onsubmit=async ev=>{
  ev.preventDefault();const list=$('textarea').value.split(/[\s,，]+/).filter(Boolean);
  const r=await fetch('/watch',{method:'POST',headers:{'X-Radar':'1'},body:JSON.stringify(list)});
  if(r.ok){dlg.close();refresh()}else alert(tr('Invalid symbol','代码格式错误'));
};
labels();refresh();setInterval(()=>{if(!dlg.open&&!form.contains(document.activeElement))refresh()},10000);
