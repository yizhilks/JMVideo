'use strict';
const el = id => document.getElementById(id);
const modal = el('modal'), content = el('content'), entry = el('entry'), input = el('url');
const fallback = new Map();
function read(key, empty = []) {
  if (fallback.has(key)) return fallback.get(key);
  try { return JSON.parse(localStorage.getItem('jm.'+key)) ?? empty; } catch { return empty; }
}
function write(key, data) {
  fallback.set(key, data);
  try { localStorage.setItem('jm.'+key, JSON.stringify(data)); } catch {}
}
function icon(name) {return '<svg aria-hidden="true"><use href="#'+name+'"/></svg>'}
function theme(dark) {
  document.documentElement.classList.toggle('dark',dark);
  el('theme').innerHTML = icon(dark?'sun':'moon');
  el('theme').title=dark?'切换浅色模式':'切换深色模式';
  el('theme').setAttribute('aria-label', el('theme').title);
  document.querySelector('meta[name="theme-color"]').content=dark?'#171717':'#ffffff';
}
theme(read('minimalDark',false));
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
const root=document.documentElement;
const themeButton=el('theme');
let stopReveal=()=>{};
let fadeTimer;

// Paint a disposable view of the new palette over the old one. A shadow
// root isolates copied SVG and form IDs from the real controls.
function revealTheme(dark){
  const box=themeButton.getBoundingClientRect();
  const x=box.left+box.width/2, y=box.top+box.height/2;
  const radius=Math.ceil(Math.hypot(Math.max(x,innerWidth-x),Math.max(y,innerHeight-y)));
  const overlay=document.createElement('div');
  overlay.id='palette';
  overlay.inert=true;

  const shadow=overlay.attachShadow({mode:'closed'});
  const styles=document.querySelector('link[rel="stylesheet"]').sheet;
  const sheet=new CSSStyleSheet();
  sheet.replaceSync(Array.from(styles.cssRules,r=>r.cssText).join('\n')+
    'main{animation:none!important}.page{transform:translateY(-'+window.scrollY+'px)}');
  shadow.adoptedStyleSheets=[sheet];
  const page=document.createElement('div');
  page.className=dark?'page dark':'page';
  for(const part of document.querySelectorAll('body > :is(svg,header,main,footer)')){
    page.append(part.cloneNode(true));
  }
  page.querySelector('#theme').innerHTML=icon(dark?'sun':'moon');
  shadow.append(page);
  document.body.append(overlay);
  const copy=page.querySelector('textarea');
  copy.scrollTop=input.scrollTop;
  copy.scrollLeft=input.scrollLeft;
  const circle=r=>'circle('+r+'px at '+x+'px '+y+'px)';
  const motion=overlay.animate([{clipPath:circle(0)},{clipPath:circle(radius)}],
    {duration:440,easing:'cubic-bezier(.3,0,.18,1)',fill:'both'});
  stopReveal=()=>{
    stopReveal=()=>{};
    motion.onfinish=null;
    overlay.remove();
    theme(dark);
  };
  motion.onfinish=stopReveal;
}
for(const event of ['pointerdown','keydown','scroll','resize','input']){
  window.addEventListener(event,()=>stopReveal(),{capture:true,passive:true});
}
themeButton.onclick=()=>{
  stopReveal();
  const dark=!root.classList.contains('dark');
  write('minimalDark',dark);
  if(reducedMotion.matches) return theme(dark);
  try{
    revealTheme(dark);
  }catch{
    el('palette')?.remove();
    root.classList.add('fade-theme');
    clearTimeout(fadeTimer);
    fadeTimer=setTimeout(()=>root.classList.remove('fade-theme'),270);
    theme(dark);
  }
};

// Give brief touchscreen taps the same feedback as a mouse press.
document.addEventListener('click',event=>{
  const control=event.target.closest('button,a.primary');
  if(!control || reducedMotion.matches || !control.animate) return;
  const small=control.matches('.primary') ? .976 : .94;
  control.animate([{scale:String(small)},{scale:'1.012',offset:.65},{scale:'1'}],
    {duration:195,easing:'cubic-bezier(.2,.7,.35,1)'});
});
function show(title,html){
  el('heading').textContent=title;
  content.innerHTML=html;
  if (!modal.open) modal.showModal();
  modal.scrollTop=0;
}
async function dismiss(after){
  if(!modal.open || modal.classList.contains('exiting')) return;
  content.querySelector('video')?.pause();
  if(!reducedMotion.matches && modal.getAnimations){
    modal.classList.add('exiting');
    const exit=modal.getAnimations().find(a=>a.animationName==='panel-out');
    // A background tab may stop advancing animation frames.
    if(exit) await Promise.race([
      exit.finished.catch(()=>{}),
      new Promise(resolve=>setTimeout(resolve,230))
    ]);
  }
  modal.close();
  modal.classList.remove('exiting');
  content.replaceChildren();
  after?.();
}
el('x').onclick=()=>dismiss();
modal.oncancel=e=>{e.preventDefault();dismiss()};
modal.onclick=e=>{
  if(e.target!==modal) return;
  const r=modal.getBoundingClientRect();
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom) dismiss();
};
function note(msg=''){el('message').textContent=msg;el('message').hidden=!msg}
let multi=false;
function switchMode(state){
  const changed=multi!==state;
  multi=state;
  entry.classList.toggle('multi',multi);
  el('single').setAttribute('aria-pressed',!multi);
  el('batch').setAttribute('aria-pressed',multi);
  input.placeholder=multi?'每行一条链接，支持混合粘贴':'粘贴视频链接或分享文案';
  el('go').querySelector('span').textContent=multi?'批量解析':'开始解析';
  if(changed && !reducedMotion.matches && input.animate){
    const offset=multi?'5px':'-5px';
    for(const part of [input, el('go').querySelector('span')]){
      part.animate([{opacity:.48,transform:'translateX('+offset+')'},{opacity:1,transform:'none'}],
        {duration:205,easing:'ease-out'});
    }
  }
  note();
}
el('single').onclick=()=>switchMode(false);
el('batch').onclick=()=>switchMode(true);
function refresh(){
  el('paste').textContent=input.value?'清空':'粘贴';
  note();
}
input.oninput=refresh;
el('paste').onclick=async()=>{
  if (input.value) {input.value='';refresh();input.focus();return}
  try{
    const val=await navigator.clipboard.readText();
    if (!val) throw Error();
    input.value=val.slice(0,input.maxLength);
    refresh();
  } catch {note('请长按输入框选择“粘贴”，或按 Ctrl / ⌘ + V。');input.focus()}
};
input.onkeydown=e=>{if(e.key==='Enter'&&(!multi||e.ctrlKey||e.metaKey)&&!e.isComposing){e.preventDefault();entry.requestSubmit()}};
function links(text){
  const found=new Map();
  const urls=text.match(/https?:\/\/[a-zA-Z0-9.:-]+[^\s，。！？、；【】（）《》“”"'<>]*/gi)||[];
  for(const line of text.split(/\r?\n/))if(/^BV[0-9A-Za-z]{10}$/.test(line.trim()))urls.push('https://www.bilibili.com/video/'+line.trim());
  for(const raw of urls){
    try{
      const url=new URL(raw);
      if(url.username||url.password||url.port) continue;
      const h=url.hostname,p=url.pathname;
      let id='', name='',path='';
      if(/^(?:(?:www|m)\.)?bilibili\.com$/.test(h) && (id=p.match(/^\/video\/(BV[a-zA-Z0-9]{10}|av\d+)(?:\/|$)/i))){
        name='哔哩哔哩';path='www.bilibili.com/video/'+id[1];
        const page=url.searchParams.get('p');
        if(page&&/^\d{1,4}$/.test(page))path+='?p='+page;
      }else if((h==='b23.tv'||h==='v.douyin.com')&&/^\/[\w-]+\/?$/.test(p)){
        name=h==='b23.tv'?'哔哩哔哩':'抖音';path=h+p.replace(/\/$/,'')+(h==='b23.tv'?'':'/');
      }else if(/^(?:(?:www|m)\.)?douyin\.com$/.test(h)&&(id=p.match(/^\/video\/(\d+)(?:\/|$)/))){
        name='抖音';path='www.douyin.com/video/'+id[1];
      }else if(h==='www.iesdouyin.com'&&(id=p.match(/^\/share\/video\/(\d+)(?:\/|$)/))){
        name='抖音';path='www.douyin.com/video/'+id[1];
      }
      if(name)found.set(path,{name,url:'https://'+path});
    }catch{}
  }
  return [...found.values()];
}
let sid='',prefs={},generation=0;
const results=el('results'),controllers=new Set(),tasks=[];
const wait=ms=>new Promise(done=>setTimeout(done,ms));
const bytes=n=>n? (n/1048576).toFixed(2)+' MB':'大小未知';
function add(parent,tag,text='',cls=''){
  const n=document.createElement(tag);n.textContent=text;n.className=cls;parent.append(n);return n
}
function btn(parent,text,click,cls=''){
  const n=add(parent,'button',text,cls);n.type='button';n.onclick=click;return n
}
const config = window.JM_CONFIG || {};
const apiOrigin = String(config.apiOrigin || '').replace(/\/+$/, '');
let pendingSession;
function setSiteName(name){
  document.title = document.querySelector('h1').textContent = name || 'JM视频解析';
}
setSiteName(config.siteName);
async function request(route, data, signal, key=''){
  const headers = {};
  if(data) headers['Content-Type']='application/json';
  if(key) headers.Authorization='Bearer '+key;
  let r;
  try{
    r=await fetch(apiOrigin+'/api/'+route,{method:data?'POST':'GET',cache:'no-store',
      credentials:'omit',headers,body:JSON.stringify(data),signal});
  }catch(err){
    if(signal?.aborted)throw err;
    throw Error('无法连接解析服务器，请检查网络和后端地址。')
  }
  if(r.status===401 && key===sid) sid='';
  let parsed;
  try{parsed=await r.json()}catch{throw Error('接口未返回有效数据，请检查后端地址。')}
  if(!r.ok)throw Error(parsed.detail||'请求失败');
  return parsed
}
async function session(){
  if(sid)return sid;
  if(!pendingSession){
    pendingSession=request('session',{}).then(data=>{
      prefs=data;
      sid=data.token;
      return sid
    }).finally(()=>{pendingSession=undefined})
  }
  return pendingSession
}
async function api(route,data,signal){
  const key=await session();
  return request(route,data,signal,key)
}
async function siteInfo(){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),9000);
  try{
    const data=await request('health',null,controller.signal);
    if(data.service!=='JMVideo'||data.version!=='1.1.0')throw Error();
    if(!sid)prefs=data;
    setSiteName(config.siteName||data.name);
  }catch{
    if(!sid&&!el('message').textContent) note('无法连接兼容的后端，请检查服务和 API 地址。')
  }finally{clearTimeout(timer)}
}
siteInfo();
window.addEventListener('pagehide',()=>{
  generation++;
  for(const c of controllers)c.abort();
  controllers.clear();
  el('go').disabled=false;
});
function storeHistory(x){
  write('history',[{name:x.title,time:Date.now(),url:x.source},...read('history').filter(i=>i.url!==x.source)].slice(0,30));
}
el('historyBtn').onclick=()=>{
  show('解析历史','<p>仅在本浏览器保留最近 30 条成功记录。</p>');
  const h=read('history');
  if(!h.length)add(content,'p','还没有解析记录');
  for(const i of h){
    const line=add(content,'div','','row'),left=add(line,'div',i.name);
    add(left,'small',new Date(i.time).toLocaleString('zh-CN'));
    btn(line,'填入',()=>dismiss(()=>{input.value=i.url;switchMode(false);refresh();input.focus()}));
  }
  if(h.length)btn(content,'清空记录',()=>{write('history',[]);el('historyBtn').click()}).id='clear'
};
el('downloads').onclick=()=>{
  show('下载管理','<p>当前页面的任务，已保存文件请在浏览器下载列表中查看。</p>');
  if(!tasks.length)add(content,'p','还没有下载任务');
  for(const t of tasks.slice().reverse()){
    const row=add(content,'div','','row'),title=add(row,'div',t.title);
    const status=add(title,'small',t.text);t.badge=status;
    btn(row,'查看',()=>dismiss(()=>t.box.scrollIntoView({block:'center'})));
  }
};
el('tips').onclick=()=>show('使用帮助 · 1.1.0','<h3>粘贴分享文案</h3><p>支持 B 站和抖音公开视频，也可以直接粘贴 BV 号。没有剪贴板权限时，请长按输入框粘贴。批量模式每行一条。</p><h3>下载视频</h3><p>选择画质，点击「服务器中转」并确认。服务器一次处理一项，完成后点击「下载成品」。</p><h3>保存封面</h3><p>在画质列表中选择「封面」，可直接下载，也可以确认后使用服务器中转。</p><h3>临时任务</h3><p>刷新页面会失去当前任务。下载完成前请保留本页。所有操作仅限已获授权的内容。</p>');
el('demo').onclick=()=>show('示例预览','<video src="assets/demo.mp4" controls playsinline poster="assets/demo.jpg"></video><h3>动态色卡 · 5 秒</h3><p>本地示例，仅用于检查浏览器播放和下载。</p><div class="actions"><a href="assets/demo.mp4" download>720p</a><a href="assets/demo480.mp4" download>480p</a><a href="assets/demo.jpg" download>封面</a></div>');
function newTask(x,box){
  const t={title:x.title,box,text:'准备下载',set(s){this.text=s;if(this.badge)this.badge.textContent=s}};
  tasks.push(t);return t
}
function save(href,name){
  const a=document.createElement('a');a.href=href;a.download=name;a.rel='noopener noreferrer';
  document.body.append(a);a.click();a.remove()
}
// A selector value must remain the original API index, including skipped audio rows.
function formatLabel(f){
  if(f.kind==='image')return '封面';
  const name=String(f.label||'').split('·')[0].trim();
  return name.replace(/^(\d+)[pP]$/,'$1P')||'MP4'
}
function addFormats(select,formats){
  const used=new Set();
  for(const kind of ['video','image']){
    formats.forEach((f,index)=>{
      if(f.kind!==kind)return;
      const label=formatLabel(f);
      if(used.has(label))return;
      used.add(label);
      select.add(new Option(label,String(index)))
    })
  }
}

class DownloadError extends Error {}
async function downloadCover(f,name,signal,update){
  if(f.kind!=='image')throw new DownloadError('直连下载仅支持封面。');
  const sources=[f.urls[0],...(f.alternates?.[0]||[])];
  let issue='读取失败';
  for(const src of sources){
    if(signal.aborted)return;
    const ctrl=new AbortController(),stop=()=>ctrl.abort();
    signal.addEventListener('abort',stop,{once:true});
    let timer;
    function tick(){
      clearTimeout(timer);
      timer=setTimeout(stop,18000)
    }
    try{
      tick();
      const r=await fetch(src,{signal:ctrl.signal,credentials:'omit',referrerPolicy:'no-referrer'});
      if(!r.ok)throw new DownloadError('HTTP '+r.status);
      if(/text\/|json|xml|multipart/i.test(r.headers.get('content-type')||''))throw new DownloadError('返回内容不是封面');
      const length=Number(r.headers.get('content-length')||0);
      if(r.status===206){
        const m=/^bytes 0-(\d+)\/(\d+)$/i.exec(r.headers.get('content-range')||'');
        if(!m||+m[1]+1!==+m[2]||(length&&length!==+m[2]))throw new DownloadError('封面不完整')
      }
      const limit=128*1048576;
      if(length>limit)throw new DownloadError('封面过大');
      const reader=r.body.getReader(),parts=[];
      let count=0;
      while(true){
        tick();
        const {value,done}=await reader.read();
        if(done)break;
        count+=value.byteLength;
        if(count>limit)throw new DownloadError('封面过大');
        parts.push(value);
        update('正在下载封面 · '+bytes(count),count,length)
      }
      clearTimeout(timer);
      if(!count||(length&&count!==length&&!r.headers.get('content-encoding')))throw new DownloadError('封面不完整');
      const blob=new Blob(parts,{type:'application/octet-stream'});
      if(/^\s*(?:<|[\[{])/i.test(await blob.slice(0,64).text()))throw new DownloadError('返回内容不是封面');
      if(signal.aborted)return;
      const url=URL.createObjectURL(blob);
      try{save(url,name)}finally{setTimeout(()=>URL.revokeObjectURL(url),60000)}
      return
    }catch(err){
      if(signal.aborted)return;
      issue=err instanceof DownloadError?err.message:ctrl.signal.aborted?'等待超时':'网络异常或浏览器限制'
    }finally{
      clearTimeout(timer);signal.removeEventListener('abort',stop);ctrl.abort()
    }
  }
  throw new DownloadError('封面直连失败（'+issue+'），可选择「服务器中转」。')
}
function transferTime(size,rate){
  const seconds=Math.ceil(size*8/(rate*1000000));
  return seconds<60?seconds+' 秒':Math.ceil(seconds/60)+' 分钟'
}
function render(box,x){
  storeHistory(x);box.replaceChildren();
  const head=add(box,'div','','summary');
  if(x.cover){
    const img=add(head,'img');img.alt='';img.referrerPolicy='no-referrer';
    img.onerror=()=>img.remove();img.src=x.cover;
  }
  const meta=add(head,'div');
  add(meta,'h3',x.title);
  add(meta,'p',[x.author,x.duration?Math.floor(x.duration/60)+':'+String(x.duration%60).padStart(2,'0'):''].filter(Boolean).join(' · '));
  const opts=add(box,'div','','actions format-options');
  if(x.parts.length>1){
    const pages=add(opts,'select');pages.ariaLabel='分 P';
    x.parts.forEach((s,i)=>pages.add(new Option('P'+(i+1)+' '+s,i+1)));
    pages.value=x.page;
    pages.onchange=()=>{const u=new URL(x.source);u.searchParams.set('p',pages.value);parseOne(box,u.href)};
  }
  const choose=add(opts,'select');choose.setAttribute('aria-label','下载格式');
  addFormats(choose,x.formats);
  if(!choose.options.length){
    opts.remove();
    add(box,'p','没有可下载的视频或封面。');
    btn(box,'重新解析',()=>parseOne(box,x.source),'minor');
    return
  }
  const format=()=>x.formats[Number(choose.value)];
  const buttons=add(opts,'div','','download-buttons');
  const direct=btn(buttons,'直连下载',()=>run(false),'primary');
  const relay=btn(buttons,'服务器中转',confirmRelay);
  const controls=add(box,'div','','actions result-tools');
  const retry=btn(controls,'重新解析',()=>parseOne(box,x.source));
  const cancel=btn(controls,'取消任务',()=>{});
  const fetchBtn=btn(controls,'下载成品',()=>{},'primary');
  cancel.hidden=fetchBtn.hidden=true;
  const msg=add(controls,'span','','format-size');
  const bar=add(box,'progress');bar.hidden=true;
  const status=add(box,'p');status.setAttribute('role','status');status.hidden=true;
  let job='',busy=false,task=null,lastKind=null;
  function update(text,n,total){
    status.hidden=false;
    status.textContent=text;
    task?.set(text);
    bar.hidden=n===undefined;
    if(total){bar.max=total;bar.value=n||0}else bar.removeAttribute('value')
  }
  function active(state){
    busy=state;
    for(const a of [...opts.querySelectorAll('button,select'),retry])a.disabled=state;
    cancel.hidden=!state
  }
  choose.onchange=()=>{
    const f=format(),cover=f.kind==='image';
    task=null;
    status.hidden=bar.hidden=fetchBtn.hidden=true;
    fetchBtn.onclick=null;
    msg.textContent=f.size?'约 '+bytes(f.size):'';
    if(lastKind!==f.kind){
      if(cover)buttons.prepend(direct);else direct.remove();
      relay.classList.toggle('primary',!cover);
      if(lastKind&&!reducedMotion.matches&&buttons.animate){
        buttons.getAnimations().forEach(a=>a.cancel());
        buttons.animate([{opacity:.25,transform:'translateY(3px)'},{opacity:1,transform:'none'}],
          {duration:180,easing:'ease-out'})
      }
      lastKind=f.kind
    }
  };
  choose.onchange();
  function confirmRelay(){
    if(busy)return;
    const f=format(),rate=Number(prefs.mbps);
    show('使用服务器中转？','');
    const estimate=f.size&&rate>0?'，按 '+rate+' Mbps 估算，传输约需 '+transferTime(f.size,rate):'';
    add(content,'p',formatLabel(f)+(f.size?' · 约 '+bytes(f.size):' · 文件大小未知')+estimate+'。');
    add(content,'p','中转会占用服务器带宽。请保持页面打开，完成后点击「下载成品」。');
    const actions=add(content,'div','','actions relay-confirm');
    btn(actions,'取消',()=>dismiss());
    btn(actions,'继续中转',()=>dismiss(()=>run(true)),'primary');
  }
  async function run(server){
    if(busy||(!server&&format().kind!=='image'))return;
    const gen=generation,c=new AbortController();
    const signal=c.signal;
    controllers.add(c);
    active(true);fetchBtn.hidden=true;job='';
    task=newTask({...x,title:x.title+' · '+formatLabel(format())+(server?' · 中转':' · 直连')},box);
    cancel.onclick=async()=>{
      if(job)await api('job/'+job+'/cancel',{}).catch(()=>{});
      c.abort()
    };
    try{
      const f=format();
      if(!server){
        const name=x.title.replace(/[\\/:*?"<>|]/g,'_').slice(0,64)+'-P'+x.page+'.'+f.ext;
        update('正在读取封面…',0);
        await downloadCover(f,name,signal,update);
        if(signal.aborted){update('已取消');return}
        update('已交给浏览器保存');return
      }
      update('正在创建中转任务…',0);
      const j=await api('relay',{id:x.id,index:Number(choose.value),confirm:true});
      job=j.id;
      if(signal.aborted){await api('job/'+job+'/cancel',{});update('已取消');return}
      while(gen===generation&&!signal.aborted){
        const status=await api('job/'+job,undefined,signal);
        if(status.state!=='working'){
          update(status.stage);
          if(status.state==='ready'){
            fetchBtn.hidden=false;
            fetchBtn.onclick=async()=>{
              if(busy||fetchBtn.disabled)return;
              fetchBtn.disabled=true;
              try{
                const t=await api('job/'+job+'/ticket',{});
                save(apiOrigin+'/file/'+encodeURIComponent(t.ticket),status.name);
                update('已交给浏览器，请在下载列表查看进度。下载结束前请勿退出。')
              }catch(e){update(e.message)}
              finally{fetchBtn.disabled=false}
            };
          }
          return
        }
        update(status.stage+' · '+bytes(status.received),status.received,status.total);
        await wait(1200)
      }
      update('已取消')
    }catch(err){
      update(signal.aborted?'已取消':server||err instanceof DownloadError?err.message:'封面保存失败，请检查浏览器下载权限。')
    }finally{
      controllers.delete(c);c.abort();active(false)
    }
  }
}
async function parseOne(box,url){
  const c=new AbortController();controllers.add(c);
  box.replaceChildren();
  const title=add(box,'p','正在解析 '+url);
  const stop=btn(box,'取消',()=>c.abort());
  try{
    const x=await api('parse',{url},c.signal);
    if(!c.signal.aborted)render(box,x)
  }catch(e){
    title.textContent=c.signal.aborted?'已取消':e.message;
    stop.textContent='重试';stop.onclick=()=>parseOne(box,url)
  }finally{controllers.delete(c)}
}
entry.onsubmit=async e=>{
  e.preventDefault();
  if(el('go').disabled)return;
  const list=links(input.value);
  if(!list.length){note('请粘贴哔哩哔哩或抖音的视频链接。');input.focus();return}
  if(!prefs.batch){
    try{await session()}catch(e){note(e.message);return}
    if(el('go').disabled)return;
  }
  if(list.length>prefs.batch){note('每批最多 '+prefs.batch+' 条链接。');return}
  if(!multi&&list.length>1){switchMode(true);note('已识别 '+list.length+' 条链接，请确认后批量解析。');return}
  const gen=generation;
  el('go').disabled=true;
  const jobs=list.map(v=>[add(results,'article','','result'),v.url]);
  results.prepend(...jobs.map(item=>item[0]));
  let n=0;
  async function worker(){
    while(jobs.length&&gen===generation){
      await parseOne(...jobs.shift());
      if(gen===generation)note('已处理 '+(++n)+' / '+list.length);
    }
  }
  await Promise.all([worker(),worker(),worker()]);
  if(gen===generation)el('go').disabled=false
};
