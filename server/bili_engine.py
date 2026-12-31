"""Anonymous Bilibili extraction and transfer. Private options stay on the server."""
import asyncio
import concurrent.futures
import os
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

from yt_dlp import YoutubeDL
from yt_dlp.extractor.bilibili import BiliBiliIE
from yt_dlp.networking import Request
from . import media

MB = 1024**2
AGENT = 'JMVideo/1.1.0'
POOL = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix='jm-bili')
SAFE_HEADERS = {'accept','accept-language','origin','referer','user-agent'}

class Restricted(media.Problem):
    pass

class Failure(Exception):
    """Never expose exception messages or URLs from network libraries."""

def label(exc):
    if isinstance(exc,Failure):
        return str(exc)
    status=getattr(exc,'status',None)
    if isinstance(status,int):return 'HTTP '+str(status)
    match=re.search(r'HTTP (?:Error )?([45][0-9]{2})\b',str(exc))
    if match:return 'HTTP '+match[1]
    return '网络或解析异常'

def address(url):
    clean=media.public_url(url)
    host=urlsplit(clean).hostname or ''
    if not clean or not (host.endswith(('.bilivideo.com','.bilivideo.cn','.bilicdn1.com','.hdslb.com'))
                         or re.fullmatch(r'upos-[a-zA-Z0-9_-]+\.akamaized\.net',host)):
        return ''
    return clean

def opts(**extra):
    return dict(quiet=True, no_warnings=True, noprogress=True, noplaylist=True,
                cachedir=False, logger=media.Silent(), socket_timeout=17, retries=1,
                extractor_retries=0, compat_opts={'no-certifi'}, http_headers={'User-Agent':AGENT},
                concurrent_fragment_downloads=1, continuedl=True, **extra)

class PublicVideo(BiliBiliIE):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.backups={}

    @classmethod
    def ie_key(cls):
        return BiliBiliIE.ie_key()

    def _search_json(self,*args,**kw):
        data=super()._search_json(*args,**kw)
        if isinstance(data,dict) and isinstance(data.get('videoData'),dict):
            video=data['videoData']
            if (video.get('rights') or {}).get('pay') or video.get('is_upower_exclusive'):
                raise Restricted('暂不支持付费或充电专属视频')
            self.parts=[str(p.get('part',''))[:90] for p in (video.get('pages') or []) if isinstance(p,dict)]
        return data

    def extract_formats(self,play_info):
        if not play_info:return []
        dash=play_info.get('dash') or {}
        for group in (dash.get('video'),dash.get('audio'),play_info.get('durl')):
            for track in group or ():
                urls=[u for u in media.track_links(track) if address(u)]
                if urls:self.backups[urls[0]]=urls[1:]
        return super().extract_formats(play_info)

def usable(f):
    return (not f.get('has_drm') and not f.get('fragments') and not f.get('manifest_url')
            and f.get('protocol','https') in ('http','https')
            and f.get('ext') in ('mp4','m4a') and address(f.get('url','')))

def build(data,ie,source,p):
    if data.get('is_live') or data.get('_type','video')!='video' or data.get('availability') in (
            'premium_only','subscriber_only','private','needs_auth'):
        raise Restricted('仅支持可公开访问的普通投稿')
    if ie.parts and p>len(ie.parts):raise Restricted('分 P 编号不存在')
    dur=float(data.get('duration') or 0)
    formats=[f for f in data.get('formats',[]) if usable(f)]
    aac=[f for f in formats if f.get('vcodec')=='none' and str(f.get('acodec')).startswith('mp4a')]
    audio=max(aac,key=lambda a:a.get('tbr') or 0,default=None)
    rows=[]

    def add(name,kind,tracks):
        streams=[]
        size=0
        for t in tracks:
            u=address(t['url'])
            h={k:v for k,v in (t.get('http_headers') or data.get('http_headers') or {}).items()
               if k.lower() in SAFE_HEADERS and isinstance(v,str) and not re.search('[\r\n]',v)}
            h['User-Agent']=AGENT
            h.setdefault('Referer',source)
            chunk=(t.get('downloader_options') or {}).get('http_chunk_size') or 4*MB
            size+=int(t.get('filesize') or t.get('filesize_approx') or (t.get('tbr') or 0)*125*dur)
            streams.append(dict(id=str(data.get('id','video')),format_id=str(t.get('format_id') or ''),
                 url=u,ext=t['ext'],protocol='https',http_headers=h,
                 downloader_options={'http_chunk_size':max(64*1024,min(10*MB,int(chunk)))},
                 filesize=t.get('filesize'),alternates=ie.backups.get(u,[])[:2]))
        row=media.format_item(name,kind,'mp4' if kind=='video' else 'm4a',[s['url'] for s in streams],size)
        row.update(alternates=[s['alternates'] for s in streams],engine='bili104',
                   _tracks=streams,selection=':'.join(s['format_id'] for s in streams))
        rows.append(row)

    seen=set()
    videos=sorted((f for f in formats if f.get('vcodec')!='none' and f.get('ext')=='mp4'),
        key=lambda v:(v.get('height') or 0,str(v.get('vcodec')).startswith('avc'),v.get('tbr') or 0),reverse=True)
    for v in videos:
        h=v.get('height') or 0
        pair=v.get('acodec')=='none'
        if (h,pair) in seen or (pair and not audio):continue
        seen.add((h,pair))
        add((str(int(h))+'p' if h else 'MP4')+(' · 音画合并' if pair else ' · 单文件'),
            'video',[v,audio] if pair else [v])
    if not rows:raise Failure('没有可用的免登录视频流')
    if audio:add('音频 · M4A','audio',[audio])
    return media.item(data.get('title'),data.get('uploader'),round(dur),data.get('thumbnail'),
                      ie.parts,p,source,rows)

def resolve(key,p):
    src=media.BILI+'video/'+key+'/'+(f'?p={p}' if p!=1 else '')
    ie=PublicVideo()
    with YoutubeDL(opts(format='bv[ext=mp4][height<=720]+ba[ext=m4a]/b[ext=mp4]/bv+ba/b'),auto_init=False) as y:
        y.add_info_extractor(ie)
        raw=y.extract_info(src,ie_key=ie.ie_key(),download=False,process=False)
        if not raw or raw.get('_type','video')!='video':raise Restricted('不支持合集、付费或直播链接')
        if not any(usable(f) for f in raw.get('formats') or []):raise Failure('没有可用的免登录视频流')
        info=y.process_ie_result(raw,download=False)
        return build(info,ie,src,p)

async def extract(key,p):
    return await asyncio.get_running_loop().run_in_executor(POOL,resolve,key,p)

def public(data):
    return {**data,'formats':[{k:v for k,v in f.items() if not k.startswith('_')} for f in data['formats']]}

class Refresh(media.Problem):
    pass

class Stop(Exception):
    pass

def check_bounds(response,requested,expected):
    headers=response.headers
    kind=headers.get('Content-Type','').lower()
    if kind.startswith(('text/','multipart/')) or 'json' in kind or 'xml' in kind:
        raise Failure('返回非媒体内容')
    if headers.get('Content-Encoding','identity').lower() not in ('','identity'):
        raise Failure('响应编码异常')
    length=headers.get('Content-Length')
    if length is not None and not re.fullmatch(r'[0-9]{1,15}',length):
        raise Failure('响应长度异常')
    if response.status==206:
        m=re.fullmatch(r'bytes ([0-9]{1,15})-([0-9]{1,15})/([0-9]{1,15})',
                       headers.get('Content-Range',''),re.I)
        req=re.fullmatch(r'bytes=([0-9]+)-([0-9]*)',requested,re.I)
        if not m or not req:raise Failure('缺少有效分块范围')
        first,last,total=map(int,m.groups())
        if (first!=int(req[1]) or last<first or last>=total or
            (req[2] and last!=min(int(req[2]),total-1)) or
            (length and int(length)!=last-first+1)):
            raise Failure('分块位置或长度不匹配')
    elif response.status==200 and length and 'Content-Range' not in headers:
        if requested and not requested.lower().startswith('bytes=0-'):
            raise Failure('来源不支持续传')
        total=int(length)
    else:raise Failure('HTTP '+str(response.status)+'，不能验证总长度')
    if total<=0 or (expected and total!=expected):raise Failure('文件大小发生变化')
    return total

def check_mp4(head):
    if len(head)<12 or head[4:8] not in (b'ftyp',b'styp',b'moov',b'free',b'sidx'):
        raise Failure('不是有效的 MP4 音视频')

class Transfer(YoutubeDL):
    """Use yt-dlp's native HTTP downloader with per-track options and progress."""
    def urlopen(self,req):
        if self.stop.is_set():raise Stop()
        if not address(req.url):raise Failure('不受支持的媒体来源')
        r=super().urlopen(req)
        try:
            if not address(r.url):raise Failure('不受支持的重定向')
            self.size=check_bounds(r,req.headers.get('Range',''),self.size)
            if self.size>self.remaining:raise media.Problem('超出单文件中转上限')
            self.space(self.size if not self.checked else 0)
            self.checked=True
            return r
        except BaseException:
            r.close()
            raise

    def save_one(self,track,path,job,limit,space,stop,base):
        self.stop=stop
        self.remaining=limit-base
        self.size=track.get('filesize')
        self.checked=False
        self.space=space
        info={k:v for k,v in track.items() if k!='alternates'}
        hdr={**info['http_headers'],'Range':'bytes=0-65535','Accept-Encoding':'identity'}
        # A verified first block is the start of the partial file. HttpFD resumes it.
        with self.urlopen(Request(info['url'],headers=hdr)) as r:
            seed=r.read(min(65536,self.size))
            check_mp4(seed)
            if len(seed)!=min(65536,self.size):raise Failure('起始分块不完整')
            ranged=r.status==206
        if stop.is_set():raise Stop()
        if self.size==len(seed):
            path.write_bytes(seed)
        else:
            if ranged:
                Path(str(path)+'.part').write_bytes(seed)
                job['received']=base+len(seed)
            ok,_=self.dl(str(path),info)
            if not ok or not path.is_file():raise Failure('下载器未完成')
        if path.stat().st_size!=self.size:raise Failure('文件长度不完整')
        with path.open('rb') as f:check_mp4(f.read(32))
        job['received']=base+self.size

def receive(tracks,folder,job,limit,space,stop):
    paths=[]
    base=0
    for i,track in enumerate(tracks):
        name='声音' if track['ext']=='m4a' or i else '画面'
        path=folder/f'in{i}'
        failures=[]
        def progress(info):
            if stop.is_set():raise Stop()
            n=info.get('downloaded_bytes') or 0
            if base+n>limit:raise media.Problem('超出单文件中转上限')
            job['received']=base+n
        for num,url in enumerate(dict.fromkeys([track['url'],*track.get('alternates',())])):
            if stop.is_set():raise Stop()
            line='主线路' if not num else '备用 '+str(num)
            job['stage']='正在接收'+name+' · '+line
            try:
                with Transfer(opts(progress_hooks=[progress],max_filesize=limit-base),auto_init=False) as dl:
                    dl.save_one(dict(track,url=url),path,job,limit,space,stop,base)
                paths.append(path)
                base+=path.stat().st_size
                break
            except (Stop,media.Problem):raise
            except Exception as exc:
                failures.append(line+' '+label(exc))
                path.unlink(missing_ok=True)
                Path(str(path)+'.part').unlink(missing_ok=True)
                job['received']=base
        else:
            msg=name+'下载失败，'+'，'.join(failures)
            if failures and all(re.search(r'HTTP (?:403|404|410)$',f) for f in failures):
                raise Refresh(msg)
            raise media.Problem(msg)
    return paths

async def download(fmt,folder,job,source,limit,space):
    _,key,page=media.canonical(source)
    for attempt in (0,1):
        stop=threading.Event()
        job['received']=0
        future=asyncio.get_running_loop().run_in_executor(
            POOL,receive,fmt['_tracks'],folder,job,limit,space,stop)
        try:
            return await asyncio.shield(future)
        except asyncio.CancelledError:
            stop.set()
            # Do not delete a directory while Windows still has the partial file open.
            try:await asyncio.shield(future)
            except Exception:pass
            raise
        except Refresh as e:
            if attempt:raise
            job['stage']='正在重新获取原画质的地址'
            try:
                fresh=await extract(key,page)
            except Exception:raise media.Problem(str(e)+'，刷新地址失败') from None
            updated=next((f for f in fresh['formats'] if f.get('selection')==fmt.get('selection')
                          and f['kind']==fmt['kind'] and f.get('_tracks')),None)
            if not updated or (updated['urls']==fmt['urls'] and updated['alternates']==fmt['alternates']):
                raise media.Problem(str(e)+'，暂无新的可用地址')
            for path in folder.glob('in*'):path.unlink(missing_ok=True)
            fmt=updated
