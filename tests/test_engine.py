"""Offline tests for the Bilibili engine. No platform requests, media URLs or secrets required."""
import asyncio
import tempfile
import unittest
import threading
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from server import bili_engine as b,media,main

SOURCE='https://www.bilibili.com/video/BV1Yh41197kh/'
V='https://v.bilivideo.com/v'
A='https://v.bilivideo.com/a'

def build():
    ie=SimpleNamespace(parts=['part'],backups={V:[V+'2'],A:[A+'2']})
    data={'duration':15,'title':'test','formats':[
        dict(format_id='1',url=V,ext='mp4',height=720,vcodec='avc1',acodec='none',
             http_headers={'Referer':SOURCE,'Cookie':'SECRET'},downloader_options={'http_chunk_size':99999999}),
        dict(format_id='2',url=A,ext='m4a',vcodec='none',acodec='mp4a.40.2',tbr=128),
        dict(format_id='3',url=V+'3',ext='mp4',height=1080,has_drm=True),
        dict(format_id='4',url='https://localhost/foo',ext='mp4',height=1440)]}
    return b.build(data,ie,SOURCE,1)

class Engine(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.f=build()['formats'][0]

    def test_private_tracks(self):
        row=self.f
        self.assertEqual(row['urls'],[V,A])
        self.assertEqual(row['alternates'],[[V+'2'],[A+'2']])
        self.assertNotIn('SECRET',str(row))
        self.assertEqual(row['_tracks'][0]['downloader_options']['http_chunk_size'],10*b.MB)
        public=b.public(build())
        self.assertNotIn('_tracks',str(public))
        self.assertNotIn('User-Agent',str(public))
        self.assertEqual(len(public['formats']),2)
        self.assertFalse(b.address('https://v.bilivideo.com.example.org/'))
        self.assertFalse(b.address('https://v.douyinvod.com/file'))

    def test_ranges(self):
        response=SimpleNamespace(status=206,headers={'Content-Range':'bytes 16-31/32','Content-Length':'16'})
        self.assertEqual(b.check_bounds(response,'bytes=16-98',32),32)
        for request,total in [('bytes=0-31',32),('bytes=16-23',32),('bytes=16-31',33)]:
            with self.assertRaises(b.Failure):b.check_bounds(response,request,total)
        response.headers={'Content-Length':'32'}
        response.status=200
        self.assertEqual(b.check_bounds(response,'bytes=0-15',None),32)
        with self.assertRaises(b.Failure):b.check_bounds(response,'bytes=16-31',32)
        response.headers['Content-Type']='text/html'
        with self.assertRaises(b.Failure):b.check_bounds(response,'bytes=0-31',32)
        with self.assertRaises(b.Failure):b.check_mp4(b'error message')
        self.assertEqual(b.label(ValueError('HTTP Error 403 secret')),'HTTP 403')

    def test_backup(self):
        calls=[]
        def save(dl,track,path,job,limit,space,stop,base):
            calls.append(track['url'])
            if track['url']==V:raise b.Failure('HTTP 403')
            path.write_bytes(b'file')
            job['received']=base+4
        job={}
        with patch.object(b.Transfer,'save_one',save):
            paths=b.receive(self.f['_tracks'],self.folder,job,100,lambda x:None,threading.Event())
        self.assertEqual(calls,[V,V+'2',A])
        self.assertEqual(len(paths),2)
        self.assertEqual(job['received'],8)

    async def test_refresh_once(self):
        fresh=build()
        fresh['formats'][0]['urls'][0]=V+'new'
        fresh['formats'][0]['_tracks'][0]['url']=V+'new'
        with patch.object(b,'receive',side_effect=[b.Refresh('HTTP 403'),['ok']]) as rx,\
             patch.object(b,'extract',return_value=fresh) as refresh:
            result=await b.download(self.f,self.folder,{},SOURCE,100,lambda x:None)
            self.assertEqual(result,['ok'])
            self.assertEqual(rx.call_args.args[0][0]['url'],V+'new')
            refresh.assert_awaited_once_with('BV1Yh41197kh',1)

    async def test_no_quality_change(self):
        fresh=build()
        fresh['formats'][0]['selection']='other'
        with patch.object(b,'receive',side_effect=b.Refresh('HTTP 403')) as rx,\
             patch.object(b,'extract',return_value=fresh):
            with self.assertRaises(media.Problem):
                await b.download(self.f,self.folder,{},SOURCE,100,lambda x:None)
            self.assertEqual(rx.call_count,1)

    async def test_cancel_transfer(self):
        started=threading.Event()
        ended=threading.Event()
        def receive(tracks,folder,job,limit,space,stop):
            started.set()
            if stop.wait(3):ended.set()
            raise b.Stop()
        with patch.object(b,'receive',receive):
            task=asyncio.create_task(b.download(self.f,self.folder,{},SOURCE,100,lambda x:None))
            self.assertTrue(await asyncio.to_thread(started.wait,2))
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):await task
            self.assertTrue(ended.is_set())

    async def test_output(self):
        w=main.ROOT/'frontend'/'assets'
        path=self.folder/'test.mp4'
        await main.mux([w/'demo.mp4',main.ROOT/'tests'/'silence.m4a'],path)
        await main.verify_output(path)
        await main.verify_output(main.ROOT/'tests'/'silence.m4a',audio=True)
        with self.assertRaises(media.Problem):await main.verify_output(main.ROOT/'tests'/'silence.m4a')

    def test_douyin(self):
        u='https://v.douyinvod.com/video'
        info={'aweme_id':'123','video':{'play_addr':{'url_list':[u,u,'https://localhost/',u+'2',u+'3',u+'4']}}}
        for f in media.douyin_detail(info,'123')['formats']:
            self.assertEqual(f['urls'],[u])
            self.assertEqual(f['alternates'],[[u+'2',u+'3']])
