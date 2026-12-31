"""Offline checks using generated, local media only. No network or real credentials."""
import asyncio, tempfile, unittest, shutil
from pathlib import Path
from unittest.mock import patch
import httpx
from server import media,main

TEST='https://www.bilibili.com/video/BV13t411i78D'
class Check(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=main.TEMP
        main.TEMP=Path(self.tmp.name)
        self.session=httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),base_url='http://jm')
        self.w=main.ROOT/'frontend'/'assets'
        self.key=await self.anonymous()
        self.h={'Authorization':'Bearer '+self.key}

    async def asyncTearDown(self):
        for table in (main.sessions,main.items,main.jobs,main.requests_by_ip,main.tickets):table.clear()
        await self.session.aclose()
        main.TEMP=self.old
        self.tmp.cleanup()

    async def anonymous(self):
        r=await self.session.post('/api/session',json={})
        self.assertEqual(r.status_code,200)
        self.assertNotIn('set-cookie',r.headers)
        return r.json()['token']

    async def test_anonymous(self):
        r=await self.session.get('/')
        self.assertIn('id="entry"',r.text)
        self.assertNotIn('type="password"',r.text)
        for path in ('/config.json','/config.example.json','/server/main.py','/run.py'):
            self.assertEqual((await self.session.get(path)).status_code,404)
        for path in ('/api/login','/api/logout'):
            self.assertIn((await self.session.post(path,json={})).status_code,(404,405))
        self.assertEqual((await self.session.get('/api/health')).json()['version'],'1.1.0')
        main.sessions[self.key]['until']=0
        self.assertEqual((await self.session.post('/api/parse',json={},headers=self.h)).status_code,401)

    async def test_limits(self):
        with patch.dict(main.cfg,requests_per_minute=2):
            await self.anonymous()
            self.assertEqual((await self.session.post('/api/session',json={})).status_code,429)
        with patch.object(main,'RESERVE',10**17):
            with self.assertRaises(media.Problem):main.room(10)

    async def test_origin(self):
        r=await self.session.post('/api/session',json={},headers={'Origin':'https://untrusted.invalid'})
        self.assertEqual(r.status_code,403)
        r=await self.session.post('/api/session',json={},headers={'Origin':'http://jm'})
        self.assertEqual(r.status_code,200)

    async def test_links(self):
        self.assertEqual(media.canonical(TEST+'?p=3'),('bili','BV13t411i78D',3))
        self.assertEqual(media.canonical('https://v.douyin.com/test/')[0],'short')
        self.assertEqual(media.canonical('https://www.iesdouyin.com/share/video/123/')[0],'dy')
        for url in ['https://localhost/','file:///C:/','https://b23.tv@127.0.0.1/test','https://b23.tv.evil.org/x']:
            with self.assertRaises(media.Problem):media.canonical(url)
            with self.assertRaises(media.Problem):media.media_url(url)
        d={'aweme_id':'123','video':{'play_addr':{'url_list':['https://v.douyinvod.com/a']},'duration':2500}}
        x=media.douyin_detail(d,'123')
        self.assertEqual([f['kind'] for f in x['formats']],['video','audio'])
        d['images']=['x']
        with self.assertRaises(media.Problem):media.douyin_detail(d,'123')

    async def test_ffmpeg(self):
        target=main.TEMP/'joined.mp4'
        audio=main.TEMP/'audio.m4a'
        await main.mux([self.w/'demo.mp4',main.ROOT/'tests'/'silence.m4a'],target)
        await main.mux([target],audio,True)
        self.assertGreater(target.stat().st_size,10000)
        self.assertGreater(audio.stat().st_size,1000)

    async def test_relay(self):
        f=media.format_item('MP4','video','mp4',['https://v.bilivideo.com/clip'])
        item=media.item('sample','me',5,'',[],1,TEST,[f])
        with patch.object(media,'extract',return_value=item):
            r=await self.session.post('/api/parse',json={'url':TEST},headers=self.h)
        self.assertNotIn('urls',r.json()['formats'][0])
        d={'id':r.json()['id'],'index':0}
        self.assertEqual((await self.session.post('/api/relay',json=d,headers=self.h)).status_code,400)
        d['confirm']=True
        h2={'Authorization':'Bearer '+await self.anonymous()}
        self.assertEqual((await self.session.post('/api/relay',json=d,headers=h2)).status_code,400)
        async def fake(c,url,path,j,ref):
            shutil.copyfile(self.w/'demo.mp4',path)
            j['received']=path.stat().st_size
        with patch.object(main,'get_stream',fake):
            r=await self.session.post('/api/relay',json=d,headers=self.h)
            key=r.json()['id']
            job=main.jobs[key]
            await job['task']
        self.assertEqual(job['state'],'ready')
        path='/api/job/'+key
        self.assertEqual((await self.session.get(path,headers=h2)).status_code,404)
        t=(await self.session.post(path+'/ticket',headers=self.h,json={})).json()['ticket']
        self.assertEqual((await self.session.get('/file/'+t)).content,(self.w/'demo.mp4').read_bytes())
        self.assertEqual((await self.session.get('/file/'+t)).status_code,403)
        job['updated']-=main.TTL+2
        main.tidy()
        self.assertFalse(job['path'].exists())

    async def test_cancel(self):
        key=main.token()
        main.items[key]=dict(owner=self.key,until=main.now()+300,data={'source':TEST,'page':1,'title':'x',
          'formats':[media.format_item('MP4','video','mp4',['https://v.bilivideo.com/clip'])]})
        async def slow(*a):await asyncio.sleep(10)
        with patch.object(main,'get_stream',slow):
            data={'id':key,'index':0,'confirm':True}
            r=await self.session.post('/api/relay',json=data,headers=self.h)
            k=r.json()['id']
            r=await self.session.post('/api/relay',json=data,headers=self.h)
            self.assertEqual(r.status_code,409)
            await self.session.post('/api/job/'+k+'/cancel',json={},headers=self.h)
            await asyncio.gather(main.jobs[k]['task'],return_exceptions=True)
        self.assertEqual(main.jobs[k]['state'],'cancelled')
        self.assertFalse(main.relay.locked())

    async def test_bili_mirrors(self):
        self.enterContext(patch.object(main.log,"warning"))
        v='https://v.bilivideo.com/v'
        a='https://a.bilivideo.com/a'
        f=media.bili_format('480p','video','mp4',[
            {'baseUrl':v,'backupUrl':[v,'http://localhost/x',v+'2']},
            {'base_url':a,'backup_url':[a+'2']}],0)
        self.assertEqual(f['urls'],[v,a])
        self.assertEqual(f['alternates'],[[v+'2'],[a+'2']])
        def handler(r):
            self.assertEqual(r.headers['Range'],'bytes=0-')
            if r.url.path.endswith('2'):
                return httpx.Response(206,content=b'bytes',headers={'Content-Range':'bytes 0-4/5'})
            return httpx.Response(567,html='<html>unavailable</html>')
        j={'received':0}
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            for i in (0,1):
                dest=main.TEMP/str(i)
                await main.get_track(c,f,i,dest,j,TEST)
                self.assertEqual(dest.read_bytes(),b'bytes')
        self.assertEqual(j['received'],10)

    async def test_error_message(self):
        self.enterContext(patch.object(main.log,"warning"))
        u='https://v.bilivideo.com/test?token=PrivateValue'
        f=dict(urls=[u,u],kind='video',alternates=[[],[u+'2']])
        def handler(r):
            if r.url.query.endswith(b'2'):return httpx.Response(403)
            return httpx.Response(567)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            with self.assertRaisesRegex(media.Problem,r'音频.*567.*403') as cm:
                await main.get_track(c,f,1,main.TEMP/'track',{'received':5},TEST)
            self.assertNotIn('PrivateValue',str(cm.exception))

    async def test_bad_body(self):
        for reply in (httpx.Response(200,html='<html>not media</html>'),
                      httpx.Response(206,headers={'Content-Range':'bytes 0-1/80'},content=b'xx')):
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:reply)) as c:
                with self.assertRaises(main.SourceError):
                    await main.get_stream(c,'https://v.bilivideo.com/a',main.TEMP/'part',{'received':0},TEST)
        for name in ('config.js','app.js'):
            r=await self.session.get('/'+name)
            self.assertEqual(r.status_code,200)
            self.assertTrue(r.headers.get('content-type','').startswith('text/javascript'))

    async def test_progressive_variants(self):
        for name in ['mp4720','mp4','flv720','mp4720-multi','untrusted']:
            valid=name in ('mp4720','mp4')
            async def fake(c,url,params,headers):
                clip={'url':'https://v.bilivideo.com/1.mp4','size':3912332,
                      'backup_url':['https://b.bilivideo.com/1.mp4']}
                if 'fnval' not in params:
                    data=dict(bvid='BV1Yh41197kh',cid=1,duration=16,title='sample')
                elif params['fnval']==16:
                    data=dict(dash=dict(video=[dict(height=480,baseUrl='https://v.bilivideo.com/1.m4s')],
                       audio=[dict(codecs='mp4a',baseUrl='https://v.bilivideo.com/2.m4s')]))
                else:
                    if name=='untrusted':clip={'url':'https://localhost/file.mp4'}
                    data=dict(format='mp4720' if name in ('mp4720-multi','untrusted') else name,
                              durl=[clip,clip] if name=='mp4720-multi' else [clip])
                return media.json.dumps(dict(code=0,data=data))
            with self.subTest(name=name),patch.object(media,'bili_public',fake):
                x=await media.bili(None,'BV1Yh41197kh',1)
                videos=[f for f in x['formats'] if f['kind']=='video']
                self.assertEqual([len(f['urls']) for f in videos],[1,2] if valid else [2])
                if valid:
                    self.assertEqual(videos[0]['size'],3912332)
                    self.assertEqual(videos[0]['alternates'],[['https://b.bilivideo.com/1.mp4']])
