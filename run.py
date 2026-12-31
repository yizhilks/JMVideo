"""One Uvicorn process owns the temporary file directory and in-memory sessions."""
import os,sys,logging,logging.handlers,threading,time,secrets
from server.main import app,ROOT,cfg
import uvicorn

def run(on_ready=None):
    os.chdir(ROOT)
    if '--open' in sys.argv:
        def open_page():
            import urllib.request, webbrowser
            host = '127.0.0.1' if cfg['host'] == '0.0.0.0' else cfg['host']
            url = f"http://{host}:{cfg['port']}/"
            for _ in range(60):
                try:
                    with urllib.request.urlopen(url+'api/health',timeout=1) as r:
                        if r.status == 200:
                            webbrowser.open(url)
                            break
                except OSError:
                    time.sleep(0.25)
        threading.Thread(target=open_page,daemon=True).start()
    logdir=ROOT/'logs'
    logdir.mkdir(exist_ok=True)
    lock=(logdir/'instance.lock').open('a+b')
    if os.name=='nt':
        import msvcrt
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            if sys.stdout:print('JM Video already running.')
            return
    handler=logging.handlers.RotatingFileHandler(logdir/'jm.log',maxBytes=524288,backupCount=2,encoding='utf8')
    logging.basicConfig(level=logging.INFO,handlers=[handler]+([logging.StreamHandler()] if sys.stderr else []))
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
    logging.info('JM Video | http://%s:%d | Ctrl+C to stop',cfg['host'],cfg['port'])
    config=uvicorn.Config(app,host=cfg['host'],port=int(cfg['port']),access_log=False,
        proxy_headers=True,forwarded_allow_ips='127.0.0.1',log_config=None,ws='none',http='h11',limit_concurrency=64,timeout_graceful_shutdown=5)
    class JmServer(uvicorn.Server):
        async def startup(self,sockets=None):
            await super().startup(sockets=sockets)
            if self.started and on_ready is not None:
                on_ready(self)
    server=JmServer(config)
    marker=logdir/'running'
    command=logdir/'stop'
    key=secrets.token_hex(12)
    marker.write_text(key,encoding='ascii')
    def watch():
        while not server.should_exit:
            try:
                if command.is_file() and command.read_text('ascii').strip()==key:
                    command.unlink(missing_ok=True)
                    server.should_exit=True
                    return
            except OSError:pass
            time.sleep(0.4)
    threading.Thread(target=watch,daemon=True).start()
    try:server.run()
    finally:
        marker.unlink(missing_ok=True)
        lock.close()
if __name__=='__main__':run()
