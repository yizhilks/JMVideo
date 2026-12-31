"""Public video metadata. Only canonical platform routes are sent to extractors."""
import asyncio, os, subprocess, shutil
import json
import re
from urllib.parse import urlsplit, urljoin, parse_qs, urlencode
from contextlib import asynccontextmanager
import httpx

BILI = 'https://www.bilibili.com/'
DY = 'https://www.douyin.com/'
MEDIA = ('bilivideo.com','bilivideo.cn','hdslb.com','bilicdn1.com','biliimg.com',
         'douyinvod.com','douyinpic.com','byteimg.com','douyin.com','iesdouyin.com',
         'douyincdn.com','douyinstatic.com','pstatp.com','bytecdn.cn','ixigua.com',
         'bytedance.com','snssdk.com','zjcdn.com','amemv.com','byteicdn.com','bytevcloud.com')
class Problem(Exception):
    pass

def check_url(url):
    if not isinstance(url,str) or len(url)>12000 or re.search(r'[\s\\\x00-\x1f]',url):
        raise Problem('链接格式不正确')
    try:
        u=urlsplit(url)
        if u.scheme in ('http','https') and u.netloc==u.hostname and u.port is None:
            return u
    except ValueError:
        pass
    raise Problem('链接格式不正确')

def media_url(url):
    if not url:
        return ''
    if url.startswith('//'):
        url='https:'+url
    u=check_url(url)
    if (any(u.hostname==h or u.hostname.endswith('.'+h) for h in MEDIA)
            or re.fullmatch(r'upos-[\w-]+\.akamaized\.net',u.hostname)):
        return u._replace(scheme='https',fragment='').geturl()
    raise Problem('不支持该媒体来源')

def public_url(url):
    try:
        return media_url(url)
    except Problem:
        return ''

def canonical(url):
    u=check_url(url)
    if u.hostname in ('b23.tv','v.douyin.com') and re.fullmatch(r'/[\w-]{1,128}/?',u.path):
        return 'short','https://'+u.hostname+u.path,1
    if u.hostname in ('bilibili.com','www.bilibili.com','m.bilibili.com'):
        v=re.fullmatch(r'/video/(BV[0-9A-Za-z]{10}|av[0-9]{1,18})/?',u.path,re.I)
        if v:
            p=parse_qs(u.query).get('p',['1'])[0]
            if not re.fullmatch('[1-9][0-9]{0,3}',p):
                raise Problem('分 P 编号不正确')
            return 'bili',v[1],int(p)
    if u.hostname in ('www.douyin.com','douyin.com','m.douyin.com','www.iesdouyin.com','iesdouyin.com'):
        v=re.fullmatch(r'/(?:share/)?video/([0-9]{1,24})/?',u.path)
        if v:
            return 'dy',v[1],1
    raise Problem('只支持哔哩哔哩或抖音的单个视频链接')

@asynccontextmanager
async def client():
    async with httpx.AsyncClient(headers={'Accept-Encoding':'gzip, deflate'},
                timeout=httpx.Timeout(12,connect=6),follow_redirects=False) as c:
        yield c

async def resolve(c,url):
    for _ in range(4):
        platform,key,p=canonical(url)
        if platform!='short':
            return platform,key,p
        async with c.stream('GET',key) as r:
            if r.is_redirect and r.headers.get('location'):
                url=urljoin(key,r.headers['location'])
                continue
        break
    raise Problem('短链无法跳转，请粘贴视频详情页完整地址')

async def metadata(c,url,**kw):
    async with c.stream('GET',url,**kw) as r:
        r.raise_for_status()
        buf=bytearray()
        async for chunk in r.aiter_bytes():
            buf.extend(chunk)
            if len(buf)>6*1024**2:
                raise Problem('平台响应过大')
        if buf[:2]==bytes([31,139]):
            import zlib
            return zlib.decompressobj(31).decompress(buf,6*1024**2)
        return bytes(buf)

def format_item(label,kind,ext,urls,size=0):
    return dict(label=label,kind=kind,ext=ext,urls=urls,size=max(0,int(size or 0)))

def track_headers(ref,kind):
    headers={'Referer':ref,'Accept-Encoding':'identity','Accept':'video/*,audio/*,image/*,*/*;q=0.5'}
    # A complete byte range can legitimately be returned as HTTP 206.
    if kind!='image':headers['Range']='bytes=0-'
    return headers

def track_links(track):
    # Only reuse URLs explicitly supplied for this exact stream by the platform.
    links=[]
    for k in ('baseUrl','base_url','url','backupUrl','backup_url'):
        values=track.get(k) or []
        for value in values if isinstance(values,list) else [values]:
            url=public_url(value) if isinstance(value,str) else ''
            if url and url not in links:links.append(url)
    return links[:3]

def bili_format(label,kind,ext,tracks,size):
    groups=[track_links(t) for t in tracks]
    f=format_item(label,kind,ext,[g[0] for g in groups],size)
    f['alternates']=[g[1:] for g in groups]
    return f

def item(title,author,duration,cover,parts,page,source,formats):
    if not formats:
        raise Problem('没有可用的免登录视频流')
    cover=public_url(cover)
    if cover:
        suffix=urlsplit(cover).path.lower().split('.')[-1]
        if suffix not in ('png','webp','jpg','jpeg','avif'): suffix='jpg'
        formats.append(format_item('封面','image',suffix,[cover]))
    return dict(title=str(title or '未命名作品')[:140],author=str(author or '')[:80],
        duration=int(duration or 0),cover=cover,parts=parts,page=page,source=source,formats=formats)

async def bili_public(c,url,params,headers):
    # Use the OS HTTPS client for these small public JSON responses when available.
    curl=(os.path.join(os.environ['SystemRoot'],'System32','curl.exe') if os.name=='nt' else shutil.which('curl'))
    if curl and os.path.isfile(curl):
        args=[curl,'-q','--silent','--fail','--max-time','12','--max-filesize','6291456']
        if headers:args+=['-H','Referer: '+BILI]
        proc=await asyncio.create_subprocess_exec(*args,url+'?'+urlencode(params),
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            raw,_=await proc.communicate()
            if proc.returncode==0 and raw and len(raw)<=6291456:return raw
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
    return await metadata(c,url,params=params,headers=headers)

async def bili(c,key,p):
    async def api(path,**args):
        raw=await bili_public(c,'https://api.bilibili.com/x/'+path,params=args,headers={} if path=='web-interface/view' else {'Referer':BILI})
        resp=json.loads(raw)
        if resp.get('code')!=0 or not resp.get('data'):
            raise Problem('B 站未提供游客播放信息，视频可能已下架、需要登录或暂时限流')
        return resp['data']
    try:
        data=await api('web-interface/view',**({'bvid':key} if key[:2].lower()=='bv' else {'aid':key[2:]}))
    except (httpx.HTTPError,ValueError):
        # Some regions only expose metadata in the public watch page.
        page=(await metadata(c,BILI+'video/'+key+'/')).decode('utf-8','replace')
        marker=re.search(r'window\.__INITIAL_STATE__\s*=\s*',page)
        if not marker:raise Problem('B 站未提供公开详情，请稍后重试')
        state,_=json.JSONDecoder().raw_decode(page[marker.end():])
        data=state['videoData']

    pages=data.get('pages') or [{'cid':data['cid'],'part':data.get('title','')}]
    if p>len(pages):
        raise Problem('该分 P 不存在')
    part=pages[p-1]
    if data.get('rights',{}).get('pay') or data.get('is_upower_exclusive'):
        raise Problem('暂不支持付费内容')
    bv=data['bvid']
    dur=int(part.get('duration') or data['duration'])
    async def play(mode):
        return await api('player/playurl',bvid=bv,cid=part['cid'],qn=80 if mode==16 else 64,
                         fnval=mode,**({'fourk':1} if mode==16 else {}))
    dash,mp=await asyncio.gather(play(16),play(1),return_exceptions=True)
    tracks=dash.get('dash',{}) if isinstance(dash,dict) else {}
    formats=[]
    if isinstance(mp,dict) and mp.get('format') in ('mp4','mp4720') and len(mp.get('durl') or [])==1:
        f=mp['durl'][0]
        if track_links(f):
            formats.append(bili_format('MP4 · 单文件（无需合并）','video','mp4',[f],f.get('size')))
    def link(f):
        return bool(track_links(f))
    audios=[a for a in tracks.get('audio') or [] if link(a) and str(a.get('codecs','')).startswith('mp4a')]
    audio=max(audios,key=lambda a:a.get('bandwidth',0),default=None)
    if audio:
        seen=set()
        videos=sorted(tracks.get('video') or [],key=lambda v:(-v.get('height',0),not v.get('codecs','').startswith('avc')))
        for v in videos:
            h=v.get('height')
            if not h or h in seen or not link(v):continue
            seen.add(h)
            size=dur*(v.get('bandwidth',0)+audio.get('bandwidth',0))/8
            formats.append(bili_format(f'{h}p · 音画合并','video','mp4',[v,audio],size))
        formats.append(bili_format('音频 · M4A','audio','m4a',[audio],dur*audio.get('bandwidth',0)/8))
    if not formats or not any(f['kind']=='video' for f in formats):
        raise Problem('B 站暂未提供可访问的视频流')
    return item(data['title'],data.get('owner',{}).get('name'),dur,data.get('pic'),
        [str(x.get('part',''))[:90] for x in pages],p,BILI+'video/'+bv+'?p='+str(p),formats)

def first_url(obj):
    for u in (obj or {}).get('url_list',[]):
        if url:=public_url(u):
            return url
    return ''

def douyin_detail(data,key):
    if str(data.get('aweme_id'))!=key or data.get('images') or not data.get('video'):
        raise Problem('只支持抖音视频，不支持图文')
    v=data['video']
    fmt=[]
    seen=set()
    for info in [v]+(v.get('bit_rate') or []):
        addr=info.get('play_addr') or {}
        urls=track_links({'url':addr.get('url_list')})
        url=urls[0] if urls else ''
        if not url or url in seen:continue
        seen.add(url)
        label='原画质' if info is v else str(info.get('gear_name') or '可用画质')[:28]
        fmt.append(format_item(label+' · MP4','video','mp4',[url],addr.get('data_size')))
        fmt[-1]['alternates']=[urls[1:]]
    if fmt:
        fmt.append(format_item('提取原音轨 · M4A','audio','m4a',fmt[0]['urls'],fmt[0]['size']))
        fmt[-1]['alternates']=fmt[0]['alternates']
    return item(data.get('desc'),data.get('author',{}).get('nickname'),
          (v.get('duration') or 0)/1000,first_url(v.get('cover')),[],1,DY+'video/'+key,fmt)

async def douyin(c,key):
    # Inspect only public share-page data. Never run platform scripts.
    try:
        html=(await metadata(c,'https://www.iesdouyin.com/share/video/'+key+'/',
           headers={'User-Agent':'Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/123.0 Mobile Safari/537.36'})).decode('utf8','replace')
        marker=re.search(r'window\._ROUTER_DATA\s*=\s*',html)
        if marker:
            state,_=json.JSONDecoder().raw_decode(html[marker.end():])
            for block in state.get('loaderData',{}).values():
                for entry in (block or {}).get('videoInfoRes',{}).get('item_list',[]):
                    if str(entry.get('aweme_id'))==key:
                        return douyin_detail(entry,key)
    except (httpx.HTTPError,ValueError,TypeError,AttributeError,KeyError):
        pass
    try:
        raw=await metadata(c,DY+'aweme/v1/web/aweme/detail/',params={'aweme_id':key},headers={'Referer':DY})
        detail=json.loads(raw).get('aweme_detail')
        if detail:
            return douyin_detail(detail,key)
    except (httpx.HTTPError,ValueError,AttributeError):
        pass
    raise Problem('抖音未返回公开播放信息，可能需要登录或验证。请换用公开视频或稍后重试')

def fallback(platform,key,p):
    # Use only the named extractor on a canonical video URL, never the generic downloader.
    from yt_dlp import YoutubeDL
    from yt_dlp.extractor.bilibili import BiliBiliIE
    from yt_dlp.extractor.tiktok import DouyinIE
    is_b=platform=='bili'
    src=BILI+'video/'+key+'?p='+str(p) if is_b else DY+'video/'+key
    ie=BiliBiliIE if is_b else DouyinIE
    with YoutubeDL({'quiet':True,'no_warnings':True,'noplaylist':True,'cachedir':False,
                    'socket_timeout':6,'retries':0,'extractor_retries':0,
                    'logger':Silent()},auto_init=False) as ydl:
        ydl.add_info_extractor(ie())
        data=ydl.extract_info(src,download=False,ie_key=ie.ie_key(),process=False)
    if data.get('is_live') or data.get('_type','video')!='video':
        raise Problem('只支持普通视频')
    candidates=[f for f in data.get('formats',[]) if not f.get('has_drm') and
                f.get('ext') in ('mp4','m4a') and not f.get('fragments') and
                f.get('protocol','https') in ('https','http') and public_url(f.get('url'))]
    audio=next((f for f in reversed(candidates) if f.get('vcodec')=='none'),None)
    formats=[]
    for f in reversed(candidates):
        if f.get('vcodec')=='none' or f.get('ext')!='mp4':continue
        urls=[media_url(f['url'])]
        if f.get('acodec')=='none':
            if not audio:continue
            urls.append(media_url(audio['url']))
        label=str(f['height'])+'p' if f.get('height') else 'MP4'
        if any(t['label']==label for t in formats):continue
        formats.append(format_item(label,'video','mp4',urls,f.get('filesize')))
    if formats:
        urls=[media_url(audio['url'])] if audio else formats[0]['urls'][:1]
        formats.append(format_item('原音轨 · M4A','audio','m4a',urls))
    return item(data.get('title'),data.get('uploader'),data.get('duration'),data.get('thumbnail'),[],p,src,formats)

class Silent:
    def debug(self,*args,**kwargs):pass
    warning=error=debug

async def extract(url):
    async with client() as c:
        platform,key,p=await resolve(c,url)
        if platform=='bili':
            from . import bili_engine
            try:
                return await bili_engine.extract(key,p)
            except bili_engine.Restricted:
                raise
            except Exception as exc:
                # Keep the original public metadata path for extractor incompatibilities.
                reason=bili_engine.label(exc)
        try:
            return await (bili(c,key,p) if platform=='bili' else douyin(c,key))
        except (Problem,httpx.HTTPError,KeyError,TypeError,ValueError,AttributeError) as e:
            if isinstance(e,Problem) and any(s in str(e) for s in ('图文','付费','不存在')):raise
            problem=str(e) if isinstance(e,Problem) else '平台请求失败，请检查服务器网络或稍后再试'
    if platform=="bili":raise Problem("解析失败，"+reason+"。"+problem)
    try:
        return await asyncio.to_thread(fallback,platform,key,p)
    except Exception:
        raise Problem(problem) from None
