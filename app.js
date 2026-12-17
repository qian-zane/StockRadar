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
const levels=[
  [90,'critical','Critical','重大'],
  [80,'high','Important','重要'],
  [65,'medium','Watch','关注'],
  [0,'normal','Routine','一般']
];
function tier(score){return levels.find(([min])=>score>=min)}
function priorityButtons(){
  const selected=Number(form.elements.min.value);
  const buttons=levels.slice().reverse().map(([min,cls,en,cn])=>{
    const el=node('button',min?tr(en,cn)+' '+min+'+':tr('All','全部'),cls);
    el.type='button';
    el.setAttribute('aria-pressed',String(min===selected));
    el.onclick=()=>{form.elements.min.value=min;priorityButtons();form.requestSubmit()};
    return el;
  });
  $('#tiers').replaceChildren(...buttons);
}
function labels(){
  translationBar.hidden=!zh;
  document.documentElement.lang=zh?'zh':'en';
  $('#title').textContent=tr('Market news desk','美股快讯');
  $('#lang').textContent=tr('中文','English');
  $('#edit').textContent=tr('Watchlist','自选股');
  $('#health').textContent=tr('Source health','数据源状态');
  $('#note').textContent=tr('Scores reflect headline rules. Verify the original source. Hours follow New York weekdays, without holiday adjustments.','评分来自标题规则，请核实原文。时段按纽约工作日划分，未扣除休市日。');
  form.elements.q.placeholder=tr('Search headlines','搜索标题');
  priorityButtons();
  options('sort',[['recent',tr('Newest first','最新优先')],['priority',tr('Priority first','重要优先')]]);
  options('hours',[['0',tr('All news','全部新闻')],['1',tr('Live · 1h','快讯 · 1小时')],['0.25',tr('Live · 15m','快讯 · 15分钟')],['0.5',tr('Live · 30m','快讯 · 30分钟')],['4',tr('Live · 4h','快讯 · 4小时')],['24',tr('Live · 24h','快讯 · 24小时')]]);
  liveLabels();
  options('direction',[['',tr('All signals','全部方向')],['positive',tr('Potential +','潜在利好')],['negative',tr('Potential −','潜在利空')],['neutral',tr('Review','待核实')]]);
  $('#editor h2').textContent=tr('Custom symbols','自定义代码');
  $('#editor p').textContent=tr('Separate tickers with commas or spaces. Index and popular lists are managed separately.','用空格或逗号分隔。指数与热门名单单独管理。');
  $('#cancel').textContent=tr('Cancel','取消');$('#save').textContent=tr('Save','保存');
}
let paused=false, buffered=null, currentSlide='',seenIds=new Set(),newIds=new Set();
const hasTimeFilter=()=>form.elements.hours.value!=='0';
const pub=r=>r.received-r.lag;
function relative(r){
  const seconds=Math.max(0,Math.floor(Date.now()/1000-pub(r)));
  if(seconds<60)return tr('Just now','刚刚');
  if(seconds<3600)return Math.floor(seconds/60)+tr('m ago',' 分钟前');
  return Math.floor(seconds/3600)+tr('h ago',' 小时前');
}
function liveLabels(){
  $('#wire').hidden=false;
  $('#liveLabel').textContent=paused?tr('Ⅱ Paused','Ⅱ 已暂停'):tr('● Live','● 滚动快讯');
  $('#beat').textContent=!hasTimeFilter()?tr('All news · 5s checks','全部新闻 · 每5秒检查'):tr('Published time · 5s checks','按发布时间 · 每5秒检查');
  $('#pause').textContent=paused?tr('Resume','继续'):tr('Pause','暂停');
  $('#advance').title=tr('Next headline','下一条');
  $('#unread').hidden=!newIds.size;
  $('#unread').textContent=tr('Show new ','查看新消息 ')+(newIds.size>=1000?'999+':newIds.size);
  document.title=(newIds.size?'('+newIds.size+') ':'')+'StockRadar • '+tr('News desk','美股快讯');
}
function rotate(next=false){
  if(!data)return;
  const rows=data.events.slice(0,12);
  const pos=rows.findIndex(r=>r.id===currentSlide);
  const r=rows[pos<0?0:(pos+Number(next))%rows.length];
  const link=$('#headline');
  $('#advance').disabled=rows.length<2;
  if(!r){
    currentSlide='';link.removeAttribute('href');
    link.textContent=tr('No matching headlines','暂无匹配快讯');
    $('#rank').textContent=$('#age').textContent='';return;
  }
  const [,level,en,cn]=tier(r.score);
  $('#rank').className='priority '+level;
  $('#rank').textContent=tr(en,cn)+' '+r.score+' · '+r.ticker;
  $('#age').textContent=r.lag==null?tr('No timestamp','发布时间未知'):relative(r);
  const title=zh&&(r.translated||cache.get(r.title))||r.title;
  if(currentSlide!==r.id||link.textContent!==title){
    link.textContent=title;link.href=r.url;link.title=r.title;
    if(currentSlide!==r.id&&!matchMedia('(prefers-reduced-motion: reduce)').matches)
      link.animate([{opacity:0,transform:'translateY(8px)'},{opacity:1,transform:'none'}],{duration:320});
    currentSlide=r.id;
  }
}
function render(d,fresh=new Set(),keepList=false){
  liveLabels();rotate();
  const states=Object.entries(d.status), healthy=states.filter(([,x])=>x.ok).length;
  $('#session').textContent=tr(d.session.toUpperCase(),{pre:'盘前',regular:'盘中',post:'盘后',closed:'休市时段'}[d.session])+' · ET';
  $('#clock').textContent=tr('LAST SYNC','最近同步')+'  /  '+new Date().toLocaleTimeString();
  $('#cards').replaceChildren(...[ [tr('Symbols','监控代码'),d.watchlist.length],[tr('Received · 24h','24 小时入库'),d.total],[tr('Important + critical · 24h','24 小时重要及重大'),d.important],[tr('Healthy checks','检查正常'),healthy+' / '+states.length]].map(([k,v])=>{const n=node('div');n.append(node('small',k),node('b',v));return n}));
  options('source',[['',tr('All sources','全部来源')],...d.sources.map(v=>[v,v])]);
  $('#status').replaceChildren(...states.sort().map(([key,v])=>{
    const n=node('div','','row');n.title=new Date(v.time*1000).toLocaleString()+' '+(v.missing||[]).join(' ');
    n.append(node('span',key),node('span',v.ok?'● '+v.count+(v.ms!=null?' · '+v.ms+'ms':''):'! '+(v.code||v.error),v.ok?'good':'bad'));return n
  }));
  $('#notify').textContent='Telegram · '+(d.telegram?tr('Queued ','排队 ')+(d.delivery.queued||0)+tr(' / Failed ',' / 失败 ')+(d.delivery.failed||0):tr('Off','未配置'));
  if(keepList)return;
  pending.clear();
  const list=$('#list');list.replaceChildren();
  const priority=form.elements.sort.value==='priority';
  const pageOnly=priority&&d.sort!=='priority';
  $('#scope').textContent=pageOnly?tr('Current page sorted by score. Restart for full history.','当前仅按本页分数排序，重启服务后可对全部结果排序。'):tr('Priority reflects headline rules, not price forecasts.','分数表示阅读优先级，依据标题规则计算，与涨跌幅无关。');
  if(hasTimeFilter())$('#scope').textContent=tr('Only timestamped releases. Older and undated items stay in All news.','仅显示时段内发布的快讯。过期或缺少准确时间的消息可在「全部新闻」查看。')+(d.live?'':tr(' Restart for full coverage.',' 请重启服务以完整筛选。'));
  const rows=pageOnly?[...d.events].sort((a,b)=>b.score-a.score):d.events;
  for(const r of rows){
    const n=node('div','','event'),m=node('div','','meta'),a=node('a',r.title);
    a.href=r.url;a.target='_blank';a.rel='noopener noreferrer';
    const signal={positive:'潜在利好',negative:'潜在利空',neutral:'待核实'}[r.direction];
    const [,level,en,cn]=tier(r.score);
    n.classList.add(level);
    if(fresh.has(r.id)){
      n.classList.add('arrived');
      m.append(node('span',tr('NEW','新到'),'newtag'));
    }
    const badge=node('span',tr(en,cn)+' · '+r.score,'priority');
    badge.title=tr('Headline category: ','标题分类：')+tr(r.en,r.zh);
    const arrow={positive:'↗ ',negative:'↘ ',neutral:'◇ '}[r.direction];
    m.append(badge,node('b',r.ticker),node('span',tr(r.en,r.zh),'category'),
      node('span',arrow+tr(r.direction,signal),'signal '+r.direction),
      node('span',r.source),node('time',hasTimeFilter()?relative(r):tr('Received ','入库 ')+new Date(r.received*1000).toLocaleString()));
    n.append(m,a);
    if(zh) bilingual(a,r);
    n.append(node('small',tr('Published ','发布 ')+(r.published||'—')+'   ·   '+tr('Age at capture ','采集时距发布 ')+(r.lag==null?'—':Math.round(r.lag)+'s')));
    list.append(n)
  }
  if(!d.events.length)list.append(node('p',tr('No matching headlines. Check filters and source health.','暂无匹配快讯，请检查筛选条件及数据源状态。')));
  $('#prev').disabled=!offset;$('#next').disabled=!d.more;$('#page').textContent=offset/50+1;
}
function applyFeed(next,manual){
  const fresh=new Set();
  if(!manual&&data){
    for(const r of next.events)if(!seenIds.has(r.id))fresh.add(r.id);
  }
  const reading=$('#list').getBoundingClientRect().top<0;
  if(!manual&&(paused||document.hidden||reading||newIds.size)){
    $('#unread').classList.toggle('floating',reading);
    if(reading&&!paused&&!newIds.size&&!fresh.size)$('#clock').textContent=tr('Reading · feed held','阅读中 · 列表暂缓更新');
    buffered=next;
    for(const id of fresh)if(newIds.size<1000)newIds.add(id);
    liveLabels();return;
  }
  buffered=null;
  if(manual||fresh.size)currentSlide='';
  const unchanged=!manual&&data&&next.events.map(r=>r.id+r.translated).join()===data.events.map(r=>r.id+r.translated).join();
  data=next;
  seenIds=new Set(next.events.map(r=>r.id));
  if(unchanged){
    render(next,fresh,true);
    if(hasTimeFilter())document.querySelectorAll('#list time').forEach((t,i)=>{if(next.events[i])t.textContent=relative(next.events[i])});
    rotate();return;
  }
  render(next,fresh);
}
async function refresh(manual=true){
  if(manual){paused=false;buffered=null;newIds.clear();$('#unread').classList.remove('floating');liveLabels()}
  const id=++seq,p=new URLSearchParams(new FormData(form));
  p.set('offset',offset);
  if(hasTimeFilter()){
    p.set('live','1');p.set('since',Date.now()/1000-p.get('hours')*3600);
  }
  try{
    const res=await fetch('/api?'+p);
    if(!res.ok)throw Error();
    const next=await res.json();
    if(hasTimeFilter()&&!next.live){
      next.events=next.events.filter(r=>r.lag!=null&&pub(r)>=+p.get('since')&&pub(r)<=Date.now()/1000);
      if(p.get('sort')==='recent')next.events.sort((a,b)=>pub(b)-pub(a));
    }
    if(id===seq)applyFeed(next,manual);
  }catch{if(id===seq)$('#clock').textContent=tr('Update failed · check connection or ticker','更新失败，请检查连接或股票代码')}
}
function resume(){
  if(buffered&&!offset){data=buffered;currentSlide='';seenIds=new Set(data.events.map(r=>r.id));render(data,newIds)}
  paused=false;buffered=null;newIds.clear();offset=0;refresh();
}
$('#pause').onclick=()=>{if(paused)resume();else{paused=true;liveLabels()}};
$('#unread').onclick=()=>{resume();$('#wire').scrollIntoView({block:'start'})};
$('#advance').onclick=()=>rotate(true);
form.onsubmit=ev=>{ev.preventDefault();for(const el of form.querySelectorAll('input'))el.dataset.applied=el.value;offset=0;refresh()};
form.onchange=()=>form.requestSubmit();
form.elements.sort.onchange=()=>form.requestSubmit();
$('#prev').onclick=()=>{offset=Math.max(0,offset-50);refresh()};
$('#next').onclick=()=>{offset+=50;refresh()};
$('#lang').onclick=()=>{zh=!zh;localStorage.language=zh?'zh':'en';labels();if(data)render(data)};
$('#edit').onclick=()=>{if(data){$('textarea').value=data.custom.join(' ');dlg.showModal()}};
$('#cancel').onclick=()=>dlg.close();
$('#editor').onsubmit=async ev=>{
  ev.preventDefault();const list=$('textarea').value.split(/[\s,，]+/).filter(Boolean);
  const r=await fetch('/watch',{method:'POST',headers:{'X-Radar':'1'},body:JSON.stringify(list)});
  if(r.ok){dlg.close();refresh()}else alert(tr('Invalid symbol','代码格式错误'));
};
const translationBar=node('div','','translation-bar');
const translateButton=node('button','开启中文翻译');
const translationInfo=node('span','首次使用可能需要下载 Chrome 离线语言包');
translationBar.append(translateButton,translationInfo);
$('#title').after(translationBar);
const cache=new Map(),pending=new Map();
let translator=null,working=false;
const languages={sourceLanguage:'en',targetLanguage:'zh'};
function showChinese(a,title,text){
  a.replaceChildren(node('span',text),node('span',title,'original'));
  a.lastChild.lang='en';
}
function bilingual(a,r){
  const value=r.translated||cache.get(r.title);
  if(value)showChinese(a,r.title,value);
  else if(translator){
    pending.set(r.title,a);
    queueMicrotask(drainTranslations);
  }
}
async function drainTranslations(){
  if(working)return;
  working=true;
  try{
    while(pending.size){
      const [title,a]=pending.entries().next().value;
      pending.delete(title);
      if(!a.isConnected||!zh)continue;
      try{
        const text=cache.get(title)||await translator.translate(title);
        if(!text)continue;
        cache.set(title,text);
        if(cache.size>1200)cache.delete(cache.keys().next().value);
        if(a.isConnected&&zh)showChinese(a,title,text);
      }catch{translationInfo.textContent='部分标题翻译失败，已保留原文。'}
    }
  }finally{working=false}
}
async function startTranslation(){
  if(translator||translateButton.disabled)return;
  translateButton.disabled=true;
  translationInfo.textContent='正在加载本地英译中语言包…';
  try{
    translator=await Translator.create({...languages,monitor(m){
      m.addEventListener('downloadprogress',e=>{
        translationInfo.textContent='下载离线语言包 '+Math.round(e.loaded*100)+'%';
      });
    }});
    translateButton.hidden=true;
    translationInfo.textContent='中英对照已开启 · 本机翻译，仅供参考';
    localStorage.autoZh='1';
    if(data)render(data);
  }catch{
    translateButton.disabled=false;
    translationInfo.textContent='无法加载语言包，请重试或使用 Chrome 右键翻译。';
  }
}
translateButton.onclick=startTranslation;
async function checkTranslation(){
  try{
    if(!('Translator' in window)||await Translator.availability(languages)==='unavailable')throw Error();
    if(zh&&localStorage.autoZh==='1'&&await Translator.availability(languages)==='available')startTranslation();
  }catch{
    translateButton.hidden=true;
    translationInfo.textContent='当前浏览器不支持本地翻译，请使用 Chrome 右键翻译成中文。';
  }
}
labels();
checkTranslation();refresh();
setInterval(()=>{
  if(dlg.open||offset||form.contains(document.activeElement)&&document.activeElement.tagName==='INPUT'&&document.activeElement.value!==document.activeElement.dataset.applied)return;
  refresh(false);
},5000);
setInterval(()=>{
  if(!paused&&!document.hidden&&!$('#slide').matches(':hover,:focus-within')&&!matchMedia('(prefers-reduced-motion: reduce)').matches)rotate(true);
},7000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!paused&&!offset&&!newIds.size)refresh()});
