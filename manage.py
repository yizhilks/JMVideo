from pathlib import Path
import subprocess,sys,time,os,json,urllib.request
base=Path(__file__).resolve().parent
os.chdir(base)
from server.settings import cfg
marker=base/'logs'/'running'
url='http://127.0.0.1:'+str(cfg['port'])+'/'
def alive():
    if not marker.exists():return False
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url,timeout=1) as r:
            return b'id="entry"' in r.read(8192)
    except Exception:return False

def stop():
    if not marker.is_file():
        print('JM Video is not running.')
        return
    (base/'logs'/'stop').write_bytes(marker.read_bytes())
    for _ in range(40):
        if not marker.exists():
            print('JM Video stopped.')
            return
        time.sleep(.25)
    if alive():raise SystemExit('Stop timed out. Check logs/jm.log.')
    print('No response. Check logs/jm.log.')

def start():
    if not alive():
        exe=base/'runtime'/'pythonw.exe'
        flags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP
        with (base/'logs'/'launch.log').open('ab') as log:
            subprocess.Popen([str(exe),str(base/'run.py')],cwd=base,creationflags=flags,
                stdin=subprocess.DEVNULL,stdout=log,stderr=log)
        for _ in range(50):
            if alive():break
            time.sleep(.3)
        else:raise SystemExit('Startup failed. See logs/launch.log and logs/jm.log.')
    print('JM Video running at '+url)

if __name__=='__main__':
    (base/'logs').mkdir(exist_ok=True)
    action=sys.argv[1]
    if action in ('stop','restart'):stop()
    if action in ('background','restart'):start()
