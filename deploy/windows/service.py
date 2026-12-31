"""JMVideoCommunity Windows service. Uses the bundled Python runtime and the SCM."""
import ctypes as ct
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "JMVideoCommunity"
DWORD = ct.c_uint32
CALL = getattr(ct, "WINFUNCTYPE", ct.CFUNCTYPE)
MAIN = CALL(None, DWORD, ct.POINTER(ct.c_wchar_p))
CONTROL = CALL(DWORD, DWORD, DWORD, ct.c_void_p, ct.c_void_p)
STOPPED, STARTING, STOPPING, RUNNING = 1, 2, 3, 4

class Status(ct.Structure):
    _fields_ = [(k, DWORD) for k in ("kind", "state", "accept", "error", "specific", "checkpoint", "wait")]

class Entry(ct.Structure):
    _fields_ = [("name", ct.c_wchar_p), ("main", MAIN)]

def bind():
    api = ct.WinDLL("advapi32.dll", use_last_error=True)
    api.StartServiceCtrlDispatcherW.argtypes = [ct.POINTER(Entry)]
    api.StartServiceCtrlDispatcherW.restype = ct.c_int
    api.RegisterServiceCtrlHandlerExW.argtypes = [ct.c_wchar_p, CONTROL, ct.c_void_p]
    api.RegisterServiceCtrlHandlerExW.restype = ct.c_void_p
    api.SetServiceStatus.argtypes = [ct.c_void_p, ct.POINTER(Status)]
    api.SetServiceStatus.restype = ct.c_int
    return api

def note(reason):
    try:
        with (ROOT / "logs" / "backend-service.log").open("a", encoding="utf8") as log:
            log.write(time.strftime("%Y-%m-%d %H:%M:%S ") + reason + "\n")
    except OSError:
        pass

def launch(ready):
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    from run import cfg, run
    if cfg["host"] != "127.0.0.1":
        raise ValueError("Invalid service bind address")
    run(on_ready=ready)

def dispatch(api, start=launch):
    lock = threading.RLock()
    handle = None
    server = None
    state = 0

    def report(value, error=0):
        nonlocal state
        pending = value in (STARTING, STOPPING)
        status = Status(0x10, value, 5 if value == RUNNING else 0,
                        error, 0, int(pending), 45000 if pending else 0)
        state = value
        if not api.SetServiceStatus(handle, ct.byref(status)):
            raise ct.WinError(ct.get_last_error())

    def ready(instance):
        nonlocal server
        with lock:
            server = instance
            report(RUNNING)

    @CONTROL
    def control(code, event, data, context):
        if code == 4:  # interrogate
            return 0
        if code not in (1, 5):  # stop, shutdown
            return 120
        with lock:
            if state == RUNNING:
                server.should_exit = True
                try:
                    report(STOPPING)
                except OSError:
                    return 31
        return 0

    @MAIN
    def service_main(argc, argv):
        nonlocal handle
        handle = api.RegisterServiceCtrlHandlerExW(NAME, control, None)
        if not handle:
            note("Cannot register service control handler")
            return
        error = 1067
        try:
            with lock:
                report(STARTING)
            start(ready)
            if server is not None:
                error = 0
            else:
                note("No listener started. Check logs/jm.log and port 8080.")
        except BaseException as exc:
            note("Backend failed: " + type(exc).__name__ + " winerror=" + str(getattr(exc,"winerror",None)))
        finally:
            with lock:
                try:
                    report(STOPPED, error)
                except OSError:
                    pass

    table = (Entry * 2)()
    table[0] = Entry(NAME, service_main)
    if not api.StartServiceCtrlDispatcherW(table):
        raise ct.WinError(ct.get_last_error())

if __name__ == "__main__":
    windows = bind()
    if sys.argv[1:] == ["--check"]:
        sys.path.insert(0, str(ROOT))
        from server.settings import cfg
        if cfg['host'] != '127.0.0.1':
            raise SystemExit('Service mode requires host 127.0.0.1')
        assert ct.sizeof(Status) == 28 and ct.sizeof(Entry) == 16
        print("JM service interface OK")
    elif sys.argv[1:] == ["--service"]:
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf8")
        dispatch(windows)
    else:
        raise SystemExit("Use the JM-API installer.")
