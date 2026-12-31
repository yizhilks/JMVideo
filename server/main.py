import asyncio, os, re, secrets, shutil, time, logging, subprocess
from contextlib import asynccontextmanager
from urllib.parse import urljoin, quote
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from . import media, bili_engine

from collections import deque
from fastapi.middleware.cors import CORSMiddleware
from .settings import ROOT, VERSION, cfg

TEMP=ROOT/'temp'
MB=1024**2
LIMIT=cfg['max_file_mb']*MB
RESERVE=cfg['reserve_disk_mb']*MB
TTL=cfg['cleanup_minutes']*60
_exe=ROOT/'tools'/'ffmpeg.exe'
FFMPEG=str(_exe) if os.name=='nt' and _exe.is_file() else 'ffmpeg'
sessions,items,requests_by_ip,jobs,tickets={},{},{},{},{}
slots=asyncio.Semaphore(cfg['max_parallel_parse'])
relay=asyncio.Lock()
log=logging.getLogger('jm')
now=time.monotonic
token=lambda:secrets.token_urlsafe(24)
def fail(msg,status=400):
    raise HTTPException(status,msg)

def tidy():
    t=now()
    for table in (items,sessions,tickets):
        for k in list(table):
            if table[k]['until']<t:table.pop(k,None)
    for ip,arr in list(requests_by_ip.items()):
        if not arr or arr[-1]<t-60:requests_by_ip.pop(ip,None)
    for k,j in list(jobs.items()):
        if j['state'] in ('ready','error','cancelled') and t-j['updated']>TTL:
            shutil.rmtree(TEMP/k,ignore_errors=True)
            jobs.pop(k,None)

async def cleanloop():
    while True:
        tidy()
        await asyncio.sleep(30)

@asynccontextmanager
async def lifespan(app):
    TEMP.mkdir(exist_ok=True)
    for d in TEMP.iterdir():
        if re.fullmatch('jm_[a-f0-9]{32}',d.name) and d.is_dir():
            shutil.rmtree(d,ignore_errors=True)
    cleaner=asyncio.create_task(cleanloop())
    yield
    cleaner.cancel()
    for j in jobs.values():
        if j.get('task'):j['task'].cancel()

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
def rate_limited(ip):
    t = now()
    entries = requests_by_ip.get(ip)
    if entries is None:
        if len(requests_by_ip) >= 4096:
            return True
        entries = requests_by_ip[ip] = deque()
    while entries and entries[0] <= t - 60:
        entries.popleft()
    if len(entries) >= cfg['requests_per_minute']:
        return True
    entries.append(t)
    return False


@app.middleware('http')
async def guard(req, call_next):
    if req.url.path.startswith(('/api/', '/file/')):
        origin = req.headers.get('origin')
        if origin and origin != str(req.base_url).rstrip('/') and origin not in cfg['allowed_origins']:
            return JSONResponse({'detail': '不允许的页面来源'}, 403)
        if req.method != 'OPTIONS' and rate_limited(req.client.host if req.client else 'local'):
            return JSONResponse({'detail': '请求过于频繁，请稍后再试'}, 429, headers={'Retry-After': '60'})
    if req.method == 'POST':
        size = req.headers.get('content-length', '')
        if not size.isdecimal() or len(size) > 6 or int(size) > 16384:
            return JSONResponse({'detail': '请求大小不正确'}, 413)
    r = await call_next(req)
    if req.url.path.endswith('.js') and r.status_code == 200:
        r.headers['Content-Type'] = 'text/javascript; charset=utf-8'
    r.headers['X-Content-Type-Options'] = 'nosniff'
    r.headers['X-Frame-Options'] = 'DENY'
    r.headers['Referrer-Policy'] = 'no-referrer'
    r.headers['Cache-Control'] = 'no-store'
    return r


app.add_middleware(CORSMiddleware, allow_origins=cfg['allowed_origins'],
                   allow_methods=['GET', 'POST'], allow_headers=['Authorization', 'Content-Type'])


@app.get('/api/health')
async def health():
    return dict(service='JMVideo', version=VERSION, name=cfg['site_name'],
                batch=cfg['max_batch'], mbps=cfg['outbound_mbps'])


async def body(r):
    if r.headers.get('content-type', '').split(';')[0] != 'application/json':
        fail('需要 JSON 请求')
    try:
        data = await r.json()
    except ValueError:
        fail('无效请求')
    if not isinstance(data, dict):
        fail('无效请求')
    return data


def session_id(req):
    key = req.headers.get('authorization', '').removeprefix('Bearer ')
    if sessions.get(key, {}).get('until', 0) <= now():
        fail('临时会话已过期，请重新解析', 401)
    sessions[key]['until'] = now() + 3600
    return key


@app.post('/api/session')
async def new_session(req: Request):
    await body(req)
    tidy()
    if len(sessions) >= 512:
        fail('当前使用人数过多，请稍后重试', 429)
    sid = token()
    sessions[sid] = dict(until=now() + 3600)
    return dict(token=sid, batch=cfg['max_batch'], mbps=cfg['outbound_mbps'])


@app.post('/api/parse')
async def parse(req:Request):
    sid=session_id(req)
    data=await body(req)
    url=data.get('url')
    if not isinstance(url,str) or len(url)>2000:fail('地址无效')
    try:
        platform,link,_=media.canonical(url)
        timeout=cfg["parse_timeout_seconds"]
        if slots.locked():fail('解析通道正忙，请稍后重试',429)
        async with slots:
            result=await asyncio.wait_for(media.extract(url),timeout)
    except media.Problem as e:fail(str(e))
    except (asyncio.TimeoutError,media.httpx.TimeoutException):fail('平台响应超时，请稍后重试',504)
    except Exception as e:
        log.warning('extract: %s',type(e).__name__)
        fail('平台暂时不可用，请检查网络或换用完整链接',502)
    session_id(req)
    tidy()
    if len(items)>=500:items.pop(next(iter(items)))
    key=token()
    result['formats']=[f for f in result['formats'] if f['kind'] in ('video','image')]
    if not result['formats']:fail('无可用格式')
    items[key]=dict(owner=sid,until=now()+300,data=result)
    public=bili_engine.public(result)
    for f in public['formats']:
        if f['kind']!='image':
            for name in ('urls','alternates','selection'):
                f.pop(name,None)
    return dict(id=key,**public)

def room(incoming):
    used=sum(f.stat().st_size for f in TEMP.glob('jm_*/*') if f.is_file())
    if used+incoming>cfg['max_temp_mb']*MB or shutil.disk_usage(TEMP).free<RESERVE+incoming:
        raise media.Problem('临时空间不足，请稍后再试')

class SourceError(Exception):
    """A specific CDN failed. The next address must be for the same track."""

async def get_stream(c,url,path,j,ref):
    headers=media.track_headers(ref,j.get('kind'))
    for _ in range(5):
        url=media.media_url(url)
        async with c.stream('GET',url,headers=headers) as r:
            if r.is_redirect:
                if not r.headers.get('location'):raise SourceError('重定向缺少目标')
                url=urljoin(url,r.headers['location'])
                continue
            status=r.status_code
            if status not in (200,206):raise SourceError(f'HTTP {status}')
            kind=r.headers.get('content-type','').lower()
            if kind.startswith('text/') or 'json' in kind or 'xml' in kind:
                raise SourceError(f'HTTP {status}，返回了非媒体内容')
            length=r.headers.get('content-length','')
            size=int(length) if length.isdigit() else 0
            if status==206:
                m=re.fullmatch(r'bytes 0-([0-9]+)/([0-9]+)',r.headers.get('content-range',''),re.I)
                if not m or int(m[1])+1!=int(m[2]) or (size and size!=int(m[2])):
                    raise SourceError('HTTP 206，仅返回部分文件')
                size=int(m[2])
            if j['received']+size>LIMIT:raise media.Problem('超出单文件中转上限')
            room(size)
            next_check=0
            with path.open('wb') as out:
                async for chunk in r.aiter_bytes(128*1024):
                    if not next_check and chunk.lstrip().lower().startswith((b'<html',b'<!doctype',b'{"')):
                        raise SourceError('收到网页或错误信息')
                    j['received']+=len(chunk)
                    if j['received']>LIMIT:raise media.Problem('超出单文件中转上限')
                    if j['received']>=next_check:
                        room(min(4*MB,LIMIT-j['received']+len(chunk)))
                        next_check=j['received']+4*MB
                    out.write(chunk)
            actual=path.stat().st_size
            if actual==0 or (size and actual!=size):raise SourceError('文件为空或传输不完整')
            return
    raise SourceError('重定向过多')

async def get_track(c,f,index,dest,j,ref):
    label='音频' if index or f['kind']=='audio' else '封面' if f['kind']=='image' else '视频'
    candidates=[f['urls'][index]]
    alt=f.get('alternates',[])
    if index<len(alt):candidates+=alt[index][:2]
    before=j['received']
    failures=[]
    j['kind']=f['kind']
    for i,url in enumerate(candidates):
        source='主线路' if i==0 else f'备用线路 {i}'
        j['stage']=f'正在接收{label} · {source}'
        try:
            await get_stream(c,url,dest,j,ref)
            return
        except SourceError as exc:
            reason=str(exc)
        except media.httpx.TimeoutException:
            reason='连接超时'
        except media.httpx.HTTPError as exc:
            reason='网络连接失败 ('+type(exc).__name__+')'
        dest.unlink(missing_ok=True)
        j['received']=before
        failures.append(source+' '+reason)
        log.warning('Track %d CDN %d: %s',index,i,reason)
    if all(s.endswith(' HTTP 403') for s in failures):
        raise media.Problem(label+'获取失败：'+'，'.join(failures)+'。这些地址拒绝访问，请重新解析后重试。')
    raise media.Problem(label+'获取失败：'+'，'.join(failures)+'。可重新解析或选择其他画质。')

async def mux(paths,target,audio=False):
    cmd=[FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-y']
    for src in paths:cmd+=['-protocol_whitelist','file','-f','mov','-i',str(src)]
    cmd+=['-map','0:a:0','-vn'] if audio else ['-map','0:v:0','-map','1:a:0']
    cmd+=['-c','copy',str(target)]
    await run_ffmpeg(cmd,'音视频封装失败，请尝试其他画质')

async def verify_output(path,audio=False,decode=False):
    cmd=[FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-xerror','-threads','1',
         '-protocol_whitelist','file','-f','mov','-i',str(path)]
    if not audio:cmd+=['-map','0:v:0']
    cmd+=['-map','0:a:0']
    if not decode:cmd+=['-c','copy']
    await run_ffmpeg(cmd+['-f','null','-'],'成品音视频校验失败，请更换画质')

async def run_ffmpeg(cmd,message):
    if not shutil.which(FFMPEG):
        raise media.Problem('缺少 FFmpeg，请按部署说明安装后重试')
    proc=await asyncio.create_subprocess_exec(*cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        if await asyncio.wait_for(proc.wait(),180):raise media.Problem(message)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()

async def work(j,f,ref):
    folder=TEMP/j['id']
    try:
        async with relay,asyncio.timeout(cfg['relay_timeout_seconds']):
            folder.mkdir(exist_ok=False)
            if f.get('_tracks'):
                paths=await bili_engine.download(f,folder,j,ref,LIMIT,room)
            else:
                paths=[]
                async with media.client() as c:
                    for i,url in enumerate(f['urls']):
                        dest=folder/f'in{i}'
                        await get_track(c,f,i,dest,j,ref)
                        paths.append(dest)
            if len(paths)==2 or f['kind']=='audio':
                j['stage']='封装音轨' if f['kind']=='audio' else '合并音视频'
                room(j['received']+8*MB)
                await mux(paths,j['path'],f['kind']=='audio')
                for p in paths:p.unlink()
            else:
                paths[0].replace(j['path'])
            j['total']=j['path'].stat().st_size
            if j['total']>LIMIT:raise media.Problem('成品超出单文件上限')
            if f.get('_tracks'):
                j['stage']='正在检查成品音轨和封装'
                await verify_output(j['path'],f['kind']=='audio')
            j.update(state='ready',stage='可以下载')
    except TimeoutError:
        j.update(state='error',stage='中转超时，请稍后重试')
    except asyncio.CancelledError:
        j.update(state='cancelled',stage='已取消')
    except Exception as e:
        log.warning('relay: %s',type(e).__name__)
        j.update(state='error',stage=str(e) if isinstance(e,media.Problem) else '中转失败，请重新解析或更换画质')
    finally:
        if j['state']!='ready':shutil.rmtree(folder,ignore_errors=True)
        j['updated']=now()

def owned(sid,key):
    j=jobs.get(key)
    if not j or j['owner']!=sid:fail('找不到该任务或任务已过期',404)
    return j

def info(j):
    return {k:j[k] for k in ('id','state','stage','name','received','total','sent')}

@app.post('/api/relay')
async def start(req:Request):
    sid=session_id(req)
    d=await body(req)
    if d.get('confirm') is not True:fail('请先确认服务器中转')
    obj=items.get(str(d.get('id')))
    if not obj or obj['owner']!=sid or obj['until']<=now():fail('请重新解析后再中转')
    data=obj['data']
    idx=d.get('index')
    if type(idx)!=int or not 0<=idx<len(data['formats']):fail('格式无效')
    f=data['formats'][idx]
    if f['size']>LIMIT:fail('文件超过中转上限')
    if len(jobs)>=512:fail('任务数量达到上限，请稍后再试',429)
    if relay.locked() or any(j['state'] in ('working','sending') for j in jobs.values()):
        fail('已有中转任务，请稍后再试',409)
    key='jm_'+secrets.token_hex(16)
    name=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',data['title'])[:64].strip() or 'JM'
    name+=f"-P{data['page']}."+f['ext']
    j=dict(id=key,owner=sid,state='working',stage='服务器接收中',path=TEMP/key/('out.'+f['ext']),
           name=name,total=f['size'],received=0,sent=0,updated=now())
    jobs[key]=j
    j['task']=asyncio.create_task(work(j,f,data['source']))
    return info(j)

@app.get('/api/job/{key}')
async def status(key:str,req:Request):return info(owned(session_id(req),key))

@app.post('/api/job/{key}/cancel')
async def cancel(key:str,req:Request):
    j=owned(session_id(req),key)
    if j['state']=='working':
        j['task'].cancel()
        j.update(state='cancelled',stage='已取消')
    elif j['state']=='sending':
        j['stop']=True
    elif j['state']=='ready':
        shutil.rmtree(TEMP/key,ignore_errors=True)
        j.update(state='cancelled',stage='已删除')
    return {'ok':True}

@app.post('/api/job/{key}/ticket')
async def ticket(key:str,req:Request):
    sid=session_id(req)
    j=owned(sid,key)
    if j['state']!='ready':fail('尚未准备完成')
    if relay.locked():fail('服务器正在中转，请稍后再试',409)
    for old,item in list(tickets.items()):
        if item['id']==key:tickets.pop(old,None)
    t=token()
    tickets[t]=dict(owner=sid,id=key,until=now()+60)
    return {'ticket':t}

@app.get('/file/{ticket}')
async def download(ticket:str):
    t=tickets.pop(ticket,None)
    if not t or t['until']<now() or sessions.get(t['owner'],{}).get('until',0)<now():fail('下载票据已失效',403)
    j=owned(t['owner'],t['id'])
    if relay.locked() or j['state']!='ready':fail('正在中转，请稍后重新下载',409)
    await relay.acquire()
    j.update(state='sending',stage='正在发送',stop=False,sent=0)
    async def stream():
        try:
            with j['path'].open('rb') as f:
                while chunk:=f.read(64*1024):
                    if j['stop']:return
                    yield chunk
                    j['sent']+=len(chunk)
                    await asyncio.sleep(0)
        finally:
            relay.release()
            j.update(state='ready',stage='已发送' if j['sent']==j['total'] else '传输中断，可重新下载',updated=now())
    return StreamingResponse(stream(),media_type='application/octet-stream',
        headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(j['name'],safe=''),
                 'Content-Length':str(j['total'])})

app.mount('/',StaticFiles(directory=ROOT/'frontend',html=True),name='web')
