"""Run from the repository root with python tests/browser_smoke.py.
Only use bundled test media. No requests to video platforms.
"""
import asyncio
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import main, media

ASSETS = ROOT / 'frontend' / 'assets'
SHOTS = ROOT / 'docs' / 'screenshots'


async def fake_parse(url):
    bili = 'douyin' not in url
    rows = [media.format_item('720p' if bili else '原画质', 'video', 'mp4',
                              ['demo.mp4', 'silence.m4a'], (ASSETS/'demo.mp4').stat().st_size),
            media.format_item('480p', 'video', 'mp4', ['demo480.mp4']),
            media.format_item('封面', 'image', 'jpg', ['/assets/demo.jpg'])]
    return dict(title='动态色卡 · 画面测试', author='JMVideo', duration=5,
                cover='/assets/demo.jpg', parts=[], page=1, source=url, formats=rows)


async def fake_stream(client, url, path, job, ref):
    src = ROOT/'tests'/url if url == 'silence.m4a' else ASSETS/Path(url).name
    shutil.copyfile(src, path)
    job['received'] += path.stat().st_size


def check(browser, url, width, dark, name):
    context = browser.new_context(viewport={'width': width, 'height': 844},
                                  is_mobile=width < 600, has_touch=width < 600)
    page = context.new_page()
    errors = []
    requests = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: requests.append(r.url))
    page.set_default_timeout(8000)
    page.goto(url)
    expect(page.locator('#entry')).to_be_visible()
    expect(page.locator('input[type=password]')).to_have_count(0)
    if dark:
        page.click('#theme')
        expect(page.locator('html')).to_have_class('dark')
    page.fill('#url', 'BV0000000000' if width > 390 else 'https://www.douyin.com/video/123456789')
    page.click('#go')
    item = page.locator('.result').first
    item.locator('select').wait_for()
    expect(item.get_by_text('直连下载')).to_have_count(0)
    assert '音频' not in item.inner_text()
    page.mouse.move(0,0)
    page.wait_for_timeout(450)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    if name:
        page.screenshot(path=str(SHOTS/(name+'.png')), full_page=True, animations='disabled')
    item.get_by_text('服务器中转').click()
    page.locator('#modal').get_by_text('取消', exact=True).click()
    expect(page.locator('#modal')).not_to_be_visible()
    assert not any(x.endswith('/relay') for x in requests)
    item.get_by_text('服务器中转').click()
    page.get_by_text('继续中转').click()
    with page.expect_download() as d:
        item.get_by_text('下载成品').click()
    assert d.value.path().stat().st_size > 10000
    item.locator('select').select_option(label='封面')
    with page.expect_download() as cover:
        item.get_by_text('直连下载').click()
    assert cover.value.path().read_bytes() == (ASSETS/'demo.jpg').read_bytes()
    page.click('#batch')
    page.fill('#url', 'BV0000000000\nhttps://www.douyin.com/video/123456789')
    page.click('#go')
    expect(page.locator('#message')).to_have_text('已处理 2 / 2')
    assert not errors, errors
    context.close()
    print('PASS',width,dark)


if __name__ == '__main__':
    main.get_stream = fake_stream
    media.extract = fake_parse
    SHOTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        main.TEMP = Path(tmp)
        sock.bind(('127.0.0.1',0))
        url = f'http://127.0.0.1:{sock.getsockname()[1]}/'
        server = uvicorn.Server(uvicorn.Config(main.app, log_level='error'))
        thread = threading.Thread(target=server.run, kwargs={'sockets':[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started: break
                time.sleep(.05)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                for args in [(1200,False,'light'),(1200,True,'dark'),(390,False,'mobile'),(320,True,None)]:
                    check(browser,url,*args)
                browser.close()
        finally:
            server.should_exit=True
            thread.join(5)
