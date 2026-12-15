"""One visible VOLT tray instance, bounded crash recovery for this session only."""
import ctypes, os, subprocess, sys, time, logging
from ctypes import wintypes
from pathlib import Path
from logging.handlers import RotatingFileHandler
from runtime_identity import RESOURCE_ROOT, open_data_directory, panel_command
BASE=open_data_directory()
kernel=ctypes.WinDLL('kernel32',use_last_error=True)
kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]; kernel.CreateMutexW.restype=wintypes.HANDLE
mutex=kernel.CreateMutexW(None,False,'Local\\KeppiVoltSupervisor06'); error=ctypes.get_last_error()
if not mutex: sys.exit(1)
if error==183: sys.exit(0)
logging.basicConfig(handlers=[RotatingFileHandler(BASE/'recovery.log',maxBytes=128000,backupCount=1,encoding='utf-8')],level=logging.INFO,format='%(asctime)s %(message)s')
heartbeat=BASE/'running.flag'; request=BASE/'stop.request'
def recovery_delay(failures):
    return (3,10,30)[failures-1] if 1<=failures<=3 else None
if request.exists(): request.unlink()
if '--startup' in sys.argv: time.sleep(4)
failures=0
while not request.exists():
    heartbeat.unlink(missing_ok=True)
    started=time.monotonic(); last_tick=time.time(); deadline=last_tick+60
    child=subprocess.Popen(panel_command(sys.executable,getattr(sys,'frozen',False),RESOURCE_ROOT/'volt_entry.py'),cwd=BASE,creationflags=subprocess.CREATE_NO_WINDOW)
    hung=False
    while child.poll() is None:
        time.sleep(2); now=time.time()
        if now-last_tick>12 or now<last_tick: deadline=now+45
        last_tick=now
        if request.exists():
            try: child.wait(timeout=12)
            except subprocess.TimeoutExpired: child.terminate(); child.wait(timeout=10)
            break
        try: deadline=max(deadline,heartbeat.stat().st_mtime+45)
        except OSError: pass
        if now>deadline:
            logging.warning('Interface sem sinal; reinício controlado'); hung=True
            child.terminate(); child.wait(timeout=10); break
    if request.exists() or (child.returncode==0 and not hung): break
    if time.monotonic()-started>600: failures=0
    failures+=1; delay=recovery_delay(failures)
    if delay is None: logging.error('Limite de recuperação atingido. Abra pelo menu Iniciar para diagnosticar.'); break
    logging.warning('Encerramento inesperado (%s); nova tentativa %s',child.returncode,failures)
    for _ in range(delay):
        if request.exists(): break
        time.sleep(1)
heartbeat.unlink(missing_ok=True)
