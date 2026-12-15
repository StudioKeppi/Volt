import asyncio, ctypes, logging, os, sys, threading, time, winreg, queue, json
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from pathlib import Path
import tkinter as tk
from tkinter import ttk
import re
import webbrowser
from collections import deque
from PIL import Image, ImageDraw
import pystray
from bleak import BleakScanner, BleakClient
from runtime_identity import RESOURCE_ROOT, open_data_directory, STARTUP_NAME, startup_matches, VERSION
BASE=open_data_directory()
logging.basicConfig(handlers=[RotatingFileHandler(BASE/'diagnostico.log',maxBytes=512000,backupCount=1,encoding='utf-8')],level=logging.INFO,format='%(asctime)s %(message)s')
kernel=ctypes.WinDLL('kernel32',use_last_error=True)
kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]; kernel.CreateMutexW.restype=wintypes.HANDLE
mutex=kernel.CreateMutexW(None,False,'Local\\KeppiVoltV1'); mutex_error=ctypes.get_last_error()
if not mutex: raise OSError('Não foi possível criar o bloqueio de instância')
if mutex_error==183: sys.exit(0)
if '--startup' in sys.argv: time.sleep(4)
# Only packaged, independently reviewed providers may be imported.
NAMES=['Logitech G903','JBL Quantum 910','JBL Flip 7']
state=[(None,None,'Aguardando leitura') for _ in NAMES]; lock=threading.Lock(); stop=threading.Event(); refresh=threading.Event(); show=threading.Event(); reset_ble=threading.Event(); diag_request=threading.Event(); alerts=[set() for _ in NAMES]; previous=[None]*3
SERVICE='65786365-6c70-6f69-6e74-2e636f6d0000'
notifications=queue.Queue(maxsize=32)
last_read=[None]*3
resume=threading.Event(); mouse_refresh=threading.Event(); panel_open=threading.Event()
settings_path=BASE/'settings.json'
cache_path=BASE/'battery-cache.json'
def load_cache():
    try:
        raw=json.loads(cache_path.read_text(encoding='utf-8'))
        return [valid_cache(raw.get(str(i))) for i in range(3)]
    except (OSError,ValueError,AttributeError): return [None]*3
def valid_cache(x):
    if not isinstance(x,list) or len(x)!=2: return None
    v,t=x
    return (v,t) if type(v) is int and 0<=v<=100 and type(t) in (int,float) and 0<t<=time.time()+60 else None
def save_cache():
    try:
        tmp=cache_path.with_suffix('.tmp'); tmp.write_text(json.dumps({str(i):x for i,x in enumerate(cache) if x is not None}),encoding='utf-8'); tmp.replace(cache_path)
    except OSError: logging.exception('Cache de bateria')
cache=load_cache()
for i,x in enumerate(cache):
    if x is not None: state[i]=(x[0],None,'Última leitura / aguardando'); last_read[i]=x[1]
def load_settings():
    try:
        data=json.loads(settings_path.read_text(encoding='utf-8'))
        a=data.get('alerts'); e=data.get('endpoints')
        return {'alerts':a if isinstance(a,list) and len(a)==3 and all(type(v) is bool for v in a) else [True]*3,'endpoints':{str(k):v for k,v in e.items() if k in ('1','2') and isinstance(v,str)} if isinstance(e,dict) else {},'favorite_dpi': data.get('favorite_dpi') if type(data.get('favorite_dpi')) is int and 50<=data['favorite_dpi']<=30000 else None}
    except (OSError,ValueError,AttributeError): return {'alerts':[True]*3,'endpoints':{},'favorite_dpi':None}
settings=load_settings()
def save_settings():
    try:
        temp=settings_path.with_suffix('.tmp'); temp.write_text(json.dumps(settings),encoding='utf-8'); temp.replace(settings_path)
    except OSError: logging.exception('Preferências')
def reading_age(ts,now):
    if ts is None: return 'sem leitura'
    seconds=max(0,int(now-ts))
    if seconds<60:return 'agora' if seconds<10 else f'há {seconds}s'
    if seconds<3600:return f'há {seconds//60} min'
    return f'há {seconds//3600} h'
def panel_refresh():
    panel_open.set(); mouse_refresh.set(); dpi_wake.set(); audio_wake.set(); refresh.set()
def on_resume():
    resume.set(); dpi_wake.set(); refresh.set(); audio_wake.set()
    if panel_open.is_set(): mouse_refresh.set()

dpi_commands=queue.Queue(maxsize=1); dpi_wake=threading.Event(); dpi_state=(None,(), 'Aguardando mouse')
class AudioCommands:
    """Keep the latest pending slider position per endpoint, without reordering mute."""
    def __init__(self,maxsize=32):
        self.items=deque(); self.lock=threading.Lock(); self.maxsize=maxsize
    def put_nowait(self,item):
        id_,op=item
        with self.lock:
            if isinstance(op,tuple) and op[0]=='set':
                for j in range(len(self.items)-1,-1,-1):
                    old_id,old_op=self.items[j]
                    if old_id!=id_: continue
                    if isinstance(old_op,tuple) and old_op[0]=='set':
                        self.items[j]=item; return
                    break
            if len(self.items)>=self.maxsize: raise queue.Full
            self.items.append(item)
    def get_nowait(self):
        with self.lock:
            if not self.items: raise queue.Empty
            return self.items.popleft()
    def empty(self):
        with self.lock: return not self.items

audio_commands=AudioCommands(); audio_results=queue.Queue(maxsize=4); audio_wake=threading.Event()

def dpi_values(reply):
    if not reply or reply[0]!=0: return ()
    words=[int.from_bytes(bytes(reply[i:i+2]),'big') for i in range(1,len(reply)-1,2)]
    out=set(); last=None; step=None
    for v in words:
        if v==0: break
        if v&0xe000==0xe000:
            if last is None or step is not None or not v&0x1fff: return ()
            step=v&0x1fff; continue
        if not 50<=v<=30000: return ()
        if step is not None:
            if v<last: return ()
            out.update(range(last,v+1,step)); step=None
        out.add(v); last=v
    return tuple(sorted(out)) if step is None else ()

def read_dpi(ch,slot,target=None):
    feature=ch.request(slot,0,0,(0x22,0x01))
    if not feature or not feature[0]: return None,(), 'DPI não suportado'
    f=feature[0]; values=dpi_values(ch.request(slot,f,1,(0,)))
    def current():
        r=ch.request(slot,f,2,(0,))
        if not r or len(r)<3 or r[0]!=0: return None
        v=int.from_bytes(bytes(r[1:3]),'big')
        if v==0 and len(r)>=5: v=int.from_bytes(bytes(r[3:5]),'big')
        return v if 50<=v<=30000 else None
    old=current()
    if target is None: return old,values,'DPI atual' if old is not None else 'DPI indisponível'
    if old is None or target not in values: return old,values,'DPI não permitido'
    ack=ch.request(slot,f,3,(0,target>>8,target&255))
    actual=current()
    return actual,values,'DPI aplicado' if ack is not None and actual==target else 'Alteração não confirmada'

def audio_kind(name):
    name=re.sub(r'[^a-z0-9]+',' ',str(name).lower())
    if 'quantum' in name and '910' in name: return 1
    if re.search(r'\bflip\s*7\b',name): return 2
    return None

def apply_volume(vol,op):
    if op=='mute': vol.SetMute(not bool(vol.GetMute()),None)
    elif type(op) is int and op in (-5,5):
        value=round(vol.GetMasterVolumeLevelScalar()*100)
        vol.SetMasterVolumeLevelScalar(max(0,min(100,value+op))/100,None)
    elif isinstance(op,tuple) and len(op)==2 and op[0]=='set' and type(op[1]) is int and 0<=op[1]<=100:
        vol.SetMasterVolumeLevelScalar(op[1]/100,None)
    else: raise ValueError('Operação de áudio inválida')

def publish_audio(items,msg):
    try: audio_results.put_nowait((items,msg))
    except queue.Full:
        try: audio_results.get_nowait()
        except queue.Empty: pass
        try: audio_results.put_nowait((items,msg))
        except queue.Full: pass

def audio_loop():
    # Dedicated COM thread. Only active render endpoints; no microphone or default-output changes.
    try:
        import comtypes
        from pycaw.pycaw import AudioUtilities
        comtypes.CoInitialize()
    except Exception:
        logging.exception('Core Audio import'); publish_audio([], 'Áudio indisponível'); return
    endpoints={}; refreshed=-float('inf')
    try:
        while not stop.is_set():
            audio_wake.clear()
            if not panel_open.is_set() and audio_commands.empty():
                refreshed=-float('inf'); audio_wake.wait(5); continue
            try:
                now=time.monotonic()
                if now-refreshed>=2:
                    devices=AudioUtilities.GetAllDevices(data_flow=0,device_state=1)
                    endpoints={d.id:d for d in devices if audio_kind(d.FriendlyName) is not None}
                    refreshed=now
                while True:
                    try: id_,op=audio_commands.get_nowait()
                    except queue.Empty: break
                    d=endpoints.get(id_)
                    if d is None: continue
                    try:
                        vol=d.EndpointVolume
                        apply_volume(vol,op)
                    except Exception: refreshed=-float('inf'); logging.exception('Volume')
                result=[]
                for id_,d in endpoints.items():
                    try:
                        v=d.EndpointVolume; result.append((audio_kind(d.FriendlyName),id_,d.FriendlyName,round(v.GetMasterVolumeLevelScalar()*100),bool(v.GetMute())))
                    except Exception: logging.exception('Leitura de volume')
                publish_audio(result,'')
            except Exception: refreshed=-float('inf'); endpoints={}; logging.exception('Core Audio'); publish_audio([], 'Áudio indisponível')
            if audio_commands.empty(): audio_wake.wait(2)
    finally:
        try: comtypes.CoUninitialize()
        except Exception: pass

def normalize(x):
    level, charging, status=x
    if type(level) is not int or not 0<=level<=100: level=None
    if type(charging) is not bool: charging=None
    return level,charging,status

class FlipParser:
    def __init__(self): self.buf=bytearray(); self.identity=None
    def feed(self,data):
        self.buf.extend(data)
        if len(self.buf)>4096: self.buf.clear(); return []
        result=[]
        while len(self.buf)>=3:
            if self.buf[0]!=0xaa: del self.buf[0]; continue
            h=4 if self.buf[1] in (0x92,0x96,0x97,0x98,0x99) else 3
            if len(self.buf)<h: break
            n=int.from_bytes(self.buf[2:h],'big')
            if n>2048: del self.buf[0]; continue
            if len(self.buf)<h+n: break
            cmd=self.buf[1]; p=bytes(self.buf[h:h+n]); del self.buf[:h+n]
            if cmd==0x12 and len(p)==8 and p[:2]==b'\x00\x48' and any(p[2:]): self.identity=p[2:].hex()
            if cmd==0x12 and len(p)==3 and p[:2]==b'\x00\x44' and (p[2]&127)<=100:
                result.append((p[2]&127,bool(p[2]&128),'Bluetooth'))
        return result

async def flip():
    binding=BASE/'flip7.identity'
    if reset_ble.is_set():
        binding.unlink(missing_ok=True); reset_ble.clear()
        with lock:
            cache[2]=None; last_read[2]=None; state[2]=(None,None,'Aguardando leitura'); save_cache()
    bound=binding.read_text(encoding='ascii').strip() if binding.exists() else ''
    devices=await BleakScanner.discover(timeout=5,return_adv=True)
    candidates=[]
    for dev,adv in devices.values():
        data=adv.manufacturer_data.get(0x57,b'')
        if data[:2]==b'\x07\x21' or 'flip 7' in ((adv.local_name or '')+' '+(dev.name or '')).lower(): candidates.append(dev)
    if not candidates: return None,None,'Não encontrada'
    if not bound and len(candidates)!=1: return None,None,'Mais de uma Flip 7'
    for dev in candidates[:5]:
        try:
            async with BleakClient(dev,timeout=12) as client:
                event=asyncio.Event(); result=[]; parser=FlipParser()
                def received(_,data):
                    result.extend(parser.feed(data))
                    if result and parser.identity: event.set()
                await client.start_notify(SERVICE[:-4]+'0001',received)
                ch=client.services.get_characteristic(SERVICE[:-4]+'0002')
                if ch is None: continue
                await client.write_gatt_char(ch,b'\xaa\x11\x00',response='write' in ch.properties)
                try: await asyncio.wait_for(event.wait(),6)
                except TimeoutError: pass
                if not result: continue
                if bound and parser.identity!=bound: continue
                if parser.identity and not bound: binding.write_text(parser.identity,encoding='ascii')
                if not parser.identity: return result[-1][0],result[-1][1],'Bluetooth / sem vínculo estável'
                return result[-1]
        except Exception: logging.exception('Conexão Flip 7')
    return None,None,'Sem resposta da Flip 7 vinculada'
def notify(message):
    try: notifications.put_nowait(message)
    except queue.Full: logging.warning('Fila de notificações cheia')
def setstate(i,x):
    x=normalize(x)
    level,charging,status=x
    stale=status.startswith('Última') or level is None
    with lock:
        if stale:
            if cache[i] is not None:
                state[i]=(cache[i][0],None,'Última leitura / '+status.removeprefix('Última leitura / '))
            else: state[i]=(level,None,status)
        else:
            now=time.time()
            # The headset reports events; repeated cached provider values are not new measurements.
            if i!=1 or cache[i] is None or cache[i][0]!=level or not state[i] or state[i][0]!=level:
                last_read[i]=now; cache[i]=(level,now); save_cache()
            state[i]=x
    if stale: return
    if not settings['alerts'][i]:
        previous[i]=level; return
    if charging is True or level>25: alerts[i].clear()
    if charging is not True:
        threshold=10 if level<=10 else 20 if level<=20 else None
        if threshold and threshold not in alerts[i]:
            alerts[i].update([20,10] if threshold==10 else [20]); notify(f'{NAMES[i]}: {level}% de bateria. Conecte o carregador.')
    if level==100 and charging is not None and previous[i] is not None and previous[i]<100: notify(NAMES[i]+': carga completa.')
    previous[i]=level

def hid_loop(i):
    global dpi_state
    try:
        if i==0:
            from providers.logitech import LogitechProvider, _Channel, hidlist, LOGITECH_VID
            class MouseProvider(LogitechProvider):
                def _read(self,ch,pid,idx,instance,multi):
                    st=super()._read(ch,pid,idx,instance,multi)
                    if st and st.online and re.search(r'\bg903\b',st.name,re.I): self.targets.append((pid,instance,idx,multi,self._ids.get((pid,instance,idx),(None,None,None))[2]))
                    return st
            p=MouseProvider(); p.targets=[]
            def update_dpi(target):
                global dpi_state
                groups=p._collections(hidlist.enumerate(LOGITECH_VID))
                targets=list(dict.fromkeys(p.targets))
                # Merge cable and receiver only if the mouse reports the same nonempty unit ID.
                if len(targets)>1 and all(t[4] and t[4]==targets[0][4] for t in targets):
                    targets=[next((t for t in targets if t[2]==0xff),targets[0])]
                if len(targets)!=1:
                    dpi_state=(None,(), 'Mouse não identificado de forma única'); return
                pid,inst,idx,multi,unit=targets[0]; paths=groups.get((pid,inst),{})
                if 2 not in paths: dpi_state=(None,(),'Mouse desconectado'); return
                ch=_Channel(paths.get(1),paths[2],paths.get(3))
                try:
                    st=LogitechProvider._read(p,ch,pid,idx,inst,multi)
                    if st and st.online and re.search(r'\bg903\b',st.name,re.I):
                        if target is not None:
                            name,kind,fresh_unit=ch.identity(idx)
                            if not re.search(r'\bg903\b',name or '',re.I) or (unit and unit!=fresh_unit):
                                dpi_state=(None,(),'Identidade do mouse não confirmada'); return
                        dpi_state=read_dpi(ch,idx,target)
                    else: dpi_state=(None,(),'Mouse não identificado')
                finally: ch.close()
        else:
            from providers.jbl import JblProvider
            p=JblProvider()
    except Exception:
        logging.exception('HaloBattery'); setstate(i,(None,None,'Leitor não carregado')); return
    while not stop.is_set():
        try:
            if i==1 and resume.is_set():
                for reader in list(p._readers.values()): reader.stop()
                p=JblProvider(); resume.clear()
            if i==0: p.targets=[]
            items=p.poll(); matches=[s for s in items if ('g903' if i==0 else '910') in s.name.lower()]
            if not matches: setstate(i,(None,None,'Sem evento / receptor' if i==1 else 'Não encontrado'))
            else:
                s=max(matches,key=lambda s: (s.online,not getattr(s,'polling_stale',False),s.level is not None))
                charge=s.charging if i==0 and getattr(s,'charging_known',True) else None
                stale=not s.online or getattr(s,'polling_stale',False)
                approx=getattr(s,'approx','')
                status='Última leitura / inativo' if stale or (approx and not approx.startswith('about ')) else 'Estimativa' if approx else 'USB / receptor'
                if i==1 and status=='USB / receptor' and s.level is not None: status='USB / último evento'
                setstate(i,(s.level,charge,status))
            if i==0:
                try: target=dpi_commands.get_nowait()
                except queue.Empty: target=None
                requested=mouse_refresh.is_set(); mouse_refresh.clear()
                if target is not None or requested:
                    try: update_dpi(target)
                    except Exception: logging.exception('DPI'); dpi_state=(None,(),'DPI indisponível')
                elif not matches: dpi_state=(None,(),'Mouse desconectado')
        except Exception:
            logging.exception(NAMES[i]); setstate(i,(None,None,'Falha de leitura'))
            if i==0:
                dpi_state=(None,(),'DPI indisponível')
                try: dpi_commands.get_nowait()
                except queue.Empty: pass
        if i==0: dpi_wake.wait(15); dpi_wake.clear()
        else: stop.wait(5)
def ble_loop():
    while not stop.is_set():
        try: setstate(2,asyncio.run(asyncio.wait_for(flip(),timeout=90)))
        except Exception: logging.exception('Flip 7'); setstate(2,(None,None,'Bluetooth indisponível'))
        refresh.wait(30); refresh.clear()
def picture():
    im=Image.new('RGBA',(64,64)); d=ImageDraw.Draw(im)
    with lock: levels=list(state)
    for i,(v,c,s) in enumerate(levels):
        x=5+i*19; stale=v is None or s.startswith('Última') or s=='USB / último evento'
        color='#a6aeba' if stale else '#65d5a2' if c else '#ef6464' if v<=20 else '#e7e7e7'
        height=max(18,int(46*(v or 0)/100)) if stale else max(5,int(46*v/100))
        d.rounded_rectangle((x,55-height,x+13,55),radius=3,fill=color)
    return im
def nearest_dpi(values,target):
    return min(values,key=lambda v:(abs(v-target),v)) if values else None

def battery_status(level,charging,status,age):
    """Explain missing data without asserting that an unresponsive device is powered off."""
    cached=status.startswith('Última') or status=='USB / último evento'
    reason=status.removeprefix('Última leitura / ')
    if reason in ('Não encontrada','Não encontrado'):
        title='Offline / não detectado'
    elif reason=='inativo': title='Inativo / sem resposta'
    elif reason=='Sem evento / receptor': title='Sem evento do receptor'
    elif reason=='USB / último evento': title='Bateria por evento USB'
    elif reason in ('aguardando','Aguardando leitura'): title='Aguardando leitura'
    elif reason=='Bluetooth indisponível': title='Bluetooth indisponível'
    elif reason=='Sem resposta da Flip 7 vinculada': title='Flip 7 sem resposta'
    elif reason=='Mais de uma Flip 7': title='Mais de uma Flip 7 detectada'
    elif reason in ('Falha de leitura','Leitor não carregado'): title=reason
    elif cached: title='Leitura desatualizada'
    elif level is None: title='Bateria indisponível'
    elif charging: title='Carregando'
    elif reason=='Estimativa': title='Conectado / estimativa'
    else: title='Conectado'
    detail=('Última leitura · '+age) if cached and level is not None else ('Sem leitura de bateria' if level is None else 'Leitura · '+age)
    return title,detail,cached or level is None

def tooltip(current):
    parts=[]
    for n,(v,c,st) in zip(('G903','Quantum 910','Flip 7'),current):
        reason=st.removeprefix('Última leitura / ')
        if reason in ('Não encontrada','Não encontrado'): tag='offline'
        elif reason=='inativo': tag='inativo'
        elif reason=='Sem evento / receptor' or st=='USB / último evento': tag='evento USB'
        elif reason in ('Bluetooth indisponível','Sem resposta da Flip 7 vinculada','Falha de leitura','Leitor não carregado','Mais de uma Flip 7'): tag='sem resposta'
        elif st.startswith('Última'): tag='últ.'
        elif v is None: tag='sem leitura'
        else: tag=''
        value=f'{v}%'+(' últ.' if st.startswith('Última') and tag!='últ.' else '') if v is not None else '—'
        parts.append(f'{n}: {value}'+(f' ({tag})' if tag else ''))
    return 'VOLT | '+' / '.join(parts)

def configure_windows_identity():
    if sys.platform != 'win32': return
    try:
        fn=ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        fn.argtypes=[wintypes.LPCWSTR]; fn.restype=ctypes.c_long
        if fn('Keppi.Volt.DeviceControl') != 0: logging.warning('AppUserModelID não aplicado')
    except Exception: logging.exception('Identidade VOLT')

configure_windows_identity()
root=tk.Tk(); root.withdraw(); root.title('KEPPI VOLT'); root.overrideredirect(True); root.attributes('-topmost',True); root.resizable(False,False)
root.report_callback_exception=lambda *args: logging.error('Interface',exc_info=args)
if sys.platform=='win32':
    try: root.attributes('-toolwindow',True)
    except tk.TclError: logging.exception('Atributo toolwindow')
    try:
        root.iconbitmap(default=str(RESOURCE_ROOT/'volt.ico')); root.iconbitmap(str(RESOURCE_ROOT/'volt.ico'))
    except tk.TclError: logging.exception('Ícone da janela')
else:
    try: root.iconphoto(True, __import__('PIL.ImageTk',fromlist=['PhotoImage']).PhotoImage(picture()))
    except Exception: logging.exception('Ícone de teste')

def tool_window_style(ex):
    # WS_EX_TOOLWINDOW, never WS_EX_APPWINDOW. Preserve all unrelated flags.
    return (ex | 0x80) & ~0x40000

def apply_tray_window_style():
    if sys.platform!='win32': return
    try:
        u=ctypes.windll.user32
        u.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]; u.GetAncestor.restype=wintypes.HWND
        u.GetWindowLongW.argtypes=[wintypes.HWND,ctypes.c_int]; u.GetWindowLongW.restype=ctypes.c_long
        u.SetWindowLongW.argtypes=[wintypes.HWND,ctypes.c_int,ctypes.c_long]; u.SetWindowLongW.restype=ctypes.c_long
        u.SetWindowPos.argtypes=[wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT]; u.SetWindowPos.restype=wintypes.BOOL
        hwnd=u.GetAncestor(root.winfo_id(),2) or root.winfo_id()
        ex=u.GetWindowLongW(hwnd,-20); desired=tool_window_style(ex)
        if desired!=ex:
            u.SetWindowLongW(hwnd,-20,desired)
            u.SetWindowPos(hwnd,None,0,0,0,0,0x37) # FRAMECHANGED, no move/size/activation
        if u.GetWindowLongW(hwnd,-20) & 0x40080 != 0x80:
            logging.warning('Estilo da janela VOLT não confirmado')
    except Exception: logging.exception('Estilo da bandeja')

font=('Segoe UI',10); small=('Segoe UI',9); bold=('Segoe UI Semibold',11); accent='#8ab7f8'
def dark_theme():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k: return not bool(winreg.QueryValueEx(k,'AppsUseLightTheme')[0])
    except OSError: return True
DARK=dark_theme()
BG,FG,MUTED,PANEL,TRACK,BORDER=('#101722','#edf3fc','#a9b8cb','#1b2737','#36475e','#40536b') if DARK else ('#eaf0f7','#182b44','#52677e','#ffffff','#c8d5e5','#bacbe0')
if not DARK: accent='#245ca1'
root.configure(bg=BORDER)
frame=tk.Frame(root,bg=BG,padx=14,pady=12); frame.pack(fill='both',expand=True,padx=1,pady=1)
style=ttk.Style(root); style.theme_use('clam'); style.configure('Volt.TCombobox',fieldbackground=PANEL,background=PANEL,foreground=FG,arrowcolor=FG,bordercolor=TRACK,lightcolor=PANEL,darkcolor=PANEL); style.map('Volt.TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',FG)])
def label(parent,text='',fg=None,size=10,weight=False,**kw):
    return tk.Label(parent,text=text,bg=parent.cget('bg'),fg=fg or FG,font=('Segoe UI Semibold' if weight else 'Segoe UI',size),**kw)
def flat(parent,text,command):
    return tk.Button(parent,text=text,command=command,bg=parent.cget('bg'),fg=FG,activebackground=TRACK,activeforeground=FG,relief='flat',bd=0,highlightthickness=0,font=small,padx=7,pady=3,cursor='hand2')
def github_link(parent):
    link=label(parent,'github.com/StudioKeppi',fg=accent,size=10,weight=True,cursor='hand2',takefocus=1)
    link.configure(font=('Segoe UI Semibold',10,'underline'),padx=0,pady=2)
    link.bind('<Enter>',lambda _e:link.configure(fg=FG))
    link.bind('<Leave>',lambda _e:link.configure(fg=accent))
    def open_profile(_event=None):
        try: webbrowser.open('https://github.com/StudioKeppi')
        except Exception: logging.exception('GitHub')
    link.bind('<Button-1>',open_profile); link.bind('<Return>',open_profile)
    return link
class Slider(tk.Canvas):
    def __init__(self,parent,command,live=False):
        super().__init__(parent,width=200,height=25,bg=PANEL,highlightthickness=0,takefocus=1,cursor='hand2'); self.command=command; self.v=0; self.max=100; self.min=0; self.dragging=False; self.enabled=False; self.preview=lambda v:None; self.live=live; self.last_sent=None; self.last_sent_at=-float('inf')
        self.bind('<Configure>',lambda e:self.draw()); self.bind('<Button-1>',self.press); self.bind('<B1-Motion>',self.move); self.bind('<ButtonRelease-1>',self.release); self.bind('<Left>',lambda e:self.key(-1)); self.bind('<Right>',lambda e:self.key(1))
    def draw(self):
        self.delete('all'); w=max(24,self.winfo_width()); end=w-10; x=10+(end-10)*(self.v-self.min)/max(1,self.max-self.min); x=max(10,min(end,x)); col=accent if self.enabled else MUTED
        self.create_line(10,12,end,12,fill=TRACK,width=5,capstyle='round'); self.create_line(10,12,x,12,fill=col,width=5,capstyle='round'); self.create_oval(x-6,6,x+6,18,fill=FG if self.enabled else MUTED,outline='')
    def configure_range(self,low,high,enabled): self.min=low; self.max=max(low+1,high); self.enabled=enabled; self.v=max(low,min(self.max,self.v)); self.draw()
    def set(self,v):
        if not self.dragging: self.v=max(self.min,min(self.max,v)); self.draw()
    def send_live(self,force=False):
        if not self.live or not self.enabled: return
        now=time.monotonic()
        if force or (self.v!=self.last_sent and now-self.last_sent_at>=0.06):
            self.command(self.v); self.last_sent=self.v; self.last_sent_at=now
    def move(self,e):
        if not self.enabled:return
        self.v=round(self.min+max(0,min(1,(e.x-10)/max(1,self.winfo_width()-20)))*(self.max-self.min)); self.preview(self.v); self.draw(); self.send_live()
    def press(self,e):
        if self.enabled: self.focus_set(); self.dragging=True; self.last_sent_at=-float('inf'); self.move(e)
    def release(self,e):
        if self.dragging:
            self.move(e); self.dragging=False
            if self.live: self.send_live(force=True)
            else: self.command(self.v)
    def key(self,delta):
        if self.enabled: self.set(self.v+delta*max(1,round((self.max-self.min)/100))); self.preview(self.v); self.command(self.v)

focus_job=None
def hide_panel():
    global focus_job
    panel_open.clear()
    if focus_job is not None:
        root.after_cancel(focus_job); focus_job=None
    close_settings(); root.withdraw()

def escape_panel(_event=None):
    if settings_page.winfo_ismapped(): close_settings()
    else: hide_panel()

root.protocol('WM_DELETE_WINDOW',hide_panel); root.bind('<Escape>',escape_panel)
head=tk.Frame(frame,bg=BG); head.pack(fill='x',pady=(0,10)); label(head,'V O L T',size=20,weight=True).pack(side='left'); flat(head,'✕',hide_panel).pack(side='right'); gear_button=flat(head,'⚙',lambda:open_settings()); gear_button.pack(side='right'); label(frame,'SEUS DISPOSITIVOS',fg=MUTED,size=8,weight=True).pack(anchor='w',pady=(0,6))
rows=[]; audio_widgets={}; cards=[]
for i,n in enumerate(NAMES):
    card=tk.Frame(frame,bg=PANEL,padx=12,pady=9); card.pack(fill='x',pady=(0,7)); cards.append(card)
    top=tk.Frame(card,bg=PANEL); top.pack(fill='x'); label(top,n,size=11,weight=True).pack(side='left'); percent=label(top,'—',size=17,weight=True); percent.pack(side='right')
    status=label(card,'Aguardando leitura\nSem leitura de bateria',fg=MUTED,size=9,anchor='w',justify='left',height=2); status.pack(fill='x'); bar=tk.Canvas(card,width=280,height=7,bg=PANEL,highlightthickness=0); bar.pack(fill='x',pady=(5,7)); rows.append((percent,status,bar))
    line=tk.Frame(card,bg=PANEL); line.pack(fill='x')
    if i==0:
        label(line,'DPI',fg=MUTED,size=9).pack(side='left'); dpi_label=label(line,'—',size=9,weight=True); dpi_label.pack(side='right')
        dpi_slider=Slider(card,lambda v:choose_dpi(v)); dpi_slider.pack(fill='x'); dpi_slider.preview=lambda v:dpi_label.configure(text=str(nearest_dpi(dpi_state[1],v) or '—')+' DPI')
        favline=tk.Frame(card,bg=PANEL); favline.pack(fill='x'); fav_button=flat(favline,'☆ Salvar favorito',lambda:save_favorite()); fav_button.pack(side='left'); apply_button=flat(favline,'Aplicar favorito',lambda:apply_favorite()); apply_button.pack(side='right')
    else:
        label(line,'Volume',fg=MUTED,size=9).pack(side='left'); lab=label(line,'—',size=9,weight=True); lab.pack(side='right'); button=flat(line,'Mudo',lambda i=i:change_audio(i,'mute')); button.pack(side='right',padx=4); button.configure(state='disabled')
        scale=Slider(card,lambda v,i=i:change_audio(i,('set',v)),live=True); scale.pack(fill='x'); scale.preview=lambda v,l=lab:l.configure(text=f'{v}%')
        box=ttk.Combobox(card,width=30,state='disabled',style='Volt.TCombobox'); box.bind('<<ComboboxSelected>>',lambda _,i=i:remember_audio(i)); audio_widgets[i]=[box,lab,button,[],scale]

def choose_dpi(v):
    target=nearest_dpi(dpi_state[1],v)
    if target is None or dpi_state[0] is None:return
    if target==dpi_state[0]: dpi_label.configure(text=f'{target} DPI'); dpi_slider.set(target); return
    try: dpi_commands.put_nowait(target); dpi_label.configure(text=f'{target} DPI · …'); dpi_wake.set()
    except queue.Full: pass

def update_favorite():
    v=settings.get('favorite_dpi'); fav_button.configure(text=f'★ {v} DPI · salvar' if v is not None else '☆ Salvar favorito',state='normal' if dpi_state[0] is not None else 'disabled'); apply_button.configure(state='normal' if v in dpi_state[1] and dpi_state[0] is not None else 'disabled')
def save_favorite():
    if dpi_state[0] is not None: settings['favorite_dpi']=dpi_state[0]; save_settings(); update_favorite()
def apply_favorite():
    v=settings.get('favorite_dpi')
    if v in dpi_state[1]: choose_dpi(v)
def change_audio(i,op):
    box,lab,button,entries,scale=audio_widgets[i]; j=box.current()
    if not 0<=j<len(entries):return
    try: audio_commands.put_nowait((entries[j][1],op)); audio_wake.set()
    except queue.Full: pass

def remember_audio(i):
    box,lab,button,entries,scale=audio_widgets[i]; j=box.current()
    if 0<=j<len(entries): settings['endpoints'][str(i)]=entries[j][1]; save_settings()
    update_audio_widgets(i)
def update_audio_widgets(i):
    box,lab,button,entries,scale=audio_widgets[i]; j=box.current(); valid=0<=j<len(entries)
    scale.configure_range(0,100,valid); button.configure(state='normal' if valid else 'disabled')
    if valid:
        lab.configure(text=f'{entries[j][3]}%'); button.configure(text='Ativar som' if entries[j][4] else 'Mudo'); scale.set(entries[j][3])
    else: lab.configure(text='—'); button.configure(text='Mudo')
def show_audio(items):
    for i,(box,lab,button,old,scale) in audio_widgets.items():
        j=box.current(); prev=settings['endpoints'].get(str(i)) or (old[j][1] if 0<=j<len(old) else None)
        entries=[x for x in items if x[0]==i]; audio_widgets[i][3]=entries
        if [(x[1],x[2]) for x in old]!=[(x[1],x[2]) for x in entries] or (entries and box.current()<0):
            box.configure(values=[x[2] for x in entries],state='readonly' if entries else 'disabled'); match=next((j for j,x in enumerate(entries) if x[1]==prev),None)
            if match is None and len(entries)==1: match=0
            if match is None and i==1:
                games=[j for j,x in enumerate(entries) if 'game' in x[2].lower()]; match=games[0] if len(games)==1 else None
            if match is not None: box.current(match)
            else: box.set('Selecione a saída' if entries else 'Áudio indisponível')
        if len(entries)>1: box.pack(fill='x',pady=(3,0))
        else: box.pack_forget()
        if not scale.dragging: update_audio_widgets(i)
# Preferences are an in-panel view, not another native window. The panel stays put.
settings_page=tk.Frame(frame,bg=BG,padx=2,pady=8)
settings_header=tk.Frame(settings_page,bg=BG); settings_header.pack(fill='x',pady=(0,12))
label(settings_header,'Preferências',size=15,weight=True).pack(side='left')
flat(settings_header,'‹ Voltar',lambda:close_settings()).pack(side='right')
label(settings_page,'NOTIFICAÇÕES DE BATERIA',fg=MUTED,size=8,weight=True).pack(anchor='w',pady=(0,6))
alert_card=tk.Frame(settings_page,bg=PANEL,padx=12,pady=10); alert_card.pack(fill='x')
alert_vars=[]
for i,n in enumerate(NAMES):
    v=tk.BooleanVar(root,value=settings['alerts'][i]); alert_vars.append(v)
    def change(i=i,v=v): settings['alerts'][i]=v.get(); save_settings()
    tk.Checkbutton(alert_card,text=n,variable=v,command=change,bg=PANEL,fg=FG,selectcolor=BG,activebackground=PANEL,activeforeground=FG,highlightthickness=0,font=font,anchor='w',padx=2,pady=6).pack(fill='x')
label(settings_page,'Alertas aos 20% e 10% de bateria.',fg=MUTED,size=9).pack(anchor='w',pady=(7,18))
label(settings_page,'MANUTENÇÃO',fg=MUTED,size=8,weight=True).pack(anchor='w',pady=(0,6))
maintenance=tk.Frame(settings_page,bg=PANEL,padx=8,pady=8); maintenance.pack(fill='x')
refresh_button=flat(maintenance,'Atualizar Flip 7',lambda:refresh_flip()); refresh_button.pack(fill='x',pady=3)
flat(maintenance,'Diagnóstico local',lambda:diagnostics()).pack(fill='x',pady=3)
github_link(settings_page).pack(side='bottom',anchor='w',pady=4)
def refresh_flip():
    refresh.set(); refresh_button.configure(text='Atualização solicitada')
    root.after(2500,lambda:refresh_button.configure(text='Atualizar Flip 7'))
def close_settings():
    settings_page.place_forget(); gear_button.configure(text='⚙')
def open_settings():
    if settings_page.winfo_ismapped(): close_settings(); return
    for i,v in enumerate(alert_vars): v.set(settings['alerts'][i])
    root.update_idletasks(); y=head.winfo_y()+head.winfo_height()
    settings_page.place(x=0,y=y,relwidth=1,relheight=1,height=-y)
    settings_page.lift(); gear_button.configure(text='‹'); settings_page.focus_set()
def diagnostics():
    with lock: data=list(zip(NAMES,state,last_read))
    report=f'KEPPI VOLT {VERSION} | diagnóstico local\n'+'\n'.join(f'{n}: {x} | {reading_age(t,time.time())}' for n,x,t in data)+'\nDPI: '+str(dpi_state)+'\nLog: '+str(BASE/'diagnostico.log'); path=BASE/'dispositivos.txt'; path.write_text(report,encoding='utf-8'); os.startfile(path)
def startup_status():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as k: command=winreg.QueryValueEx(k,STARTUP_NAME)[0]
        if not getattr(sys,'frozen',False) or not startup_matches(command,sys.executable):return 'Início não registrado'
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run') as k: value=winreg.QueryValueEx(k,STARTUP_NAME)[0]
            if value and value[0] in (3,7):return 'Início desativado'
        except OSError:pass
        return 'Início automático'
    except OSError:return 'Início não registrado'
foot=tk.Frame(frame,bg=BG); foot.pack(fill='x',pady=(2,0)); github_link(foot).pack(side='left'); startup_label=label(foot,startup_status(),fg=accent,size=8); startup_label.pack(side='right')
def refresh_theme():
    global DARK,BG,FG,MUTED,PANEL,TRACK,BORDER,accent,last_ui,last_dpi,last_audio_ui
    dark=dark_theme()
    if dark==DARK:return
    old=(BG,FG,MUTED,PANEL,TRACK,BORDER,accent); DARK=dark
    BG,FG,MUTED,PANEL,TRACK,BORDER=('#101722','#edf3fc','#a9b8cb','#1b2737','#36475e','#40536b') if DARK else ('#eaf0f7','#182b44','#52677e','#ffffff','#c8d5e5','#bacbe0')
    accent='#8ab7f8' if DARK else '#245ca1'; mapping=dict(zip(old,(BG,FG,MUTED,PANEL,TRACK,BORDER,accent)))
    def walk(w):
        for key in ('background','foreground','activebackground','activeforeground','selectcolor'):
            try:
                v=w.cget(key)
                if v in mapping:w.configure(**{key:mapping[v]})
            except tk.TclError:pass
        for child in w.winfo_children():walk(child)
    walk(root); style.configure('Volt.TCombobox',fieldbackground=PANEL,background=PANEL,foreground=FG,arrowcolor=FG,bordercolor=TRACK,lightcolor=PANEL,darkcolor=PANEL); style.map('Volt.TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',FG)])
    last_ui=last_dpi=last_audio_ui=None
def toggle():
    global focus_job
    if panel_open.is_set(): hide_panel(); return
    close_settings(); refresh_theme(); root.update_idletasks()
    w=max(338,root.winfo_reqwidth()); h=root.winfo_reqheight()
    right=root.winfo_screenwidth(); bottom=root.winfo_screenheight()-45
    if sys.platform=='win32':
        area=wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48,0,ctypes.byref(area),0): right=area.right; bottom=area.bottom
    root.geometry(f'{w}x{h}+{max(0,right-w-12)}+{max(0,bottom-h-10)}')
    # Apply before the first mapping so Explorer does not create a Python taskbar button.
    apply_tray_window_style(); root.deiconify(); root.update_idletasks(); apply_tray_window_style()
    root.lift(); root.focus_force(); panel_refresh()
    if focus_job is not None: root.after_cancel(focus_job)
    focus_job=root.after(700,check_focus)
def combo_is_open():
    for box,*_ in audio_widgets.values():
        path=str(box)+'.popdown'
        if root.tk.call('winfo','exists',path) and root.tk.call('winfo','viewable',path): return True
    return False
def check_focus():
    global focus_job
    focus_job=None
    if not panel_open.is_set():return
    try:
        focus=root.focus_displayof()
        if focus is None and not combo_is_open() and not any(sc.dragging for sc in [dpi_slider]+[x[4] for x in audio_widgets.values()]): hide_panel(); return
    except (KeyError,tk.TclError): pass
    focus_job=root.after(400,check_focus)
icon=pystray.Icon('KeppiVolt',picture(),tooltip(state),menu=pystray.Menu(pystray.MenuItem('Abrir painel',lambda *_:show.set(),default=True),pystray.MenuItem('Atualizar Bluetooth',lambda *_:refresh.set()),pystray.MenuItem('Redefinir vínculo Flip 7',lambda *_:(reset_ble.set(),refresh.set())),pystray.MenuItem('Diagnóstico local',lambda *_:diag_request.set()),pystray.MenuItem('Sair',lambda *_:stop.set())))
last_display=None; last_dpi=None; last_ui=None; last_tick=time.time(); last_heartbeat=0; last_audio=[]; last_audio_ui=None
update_favorite()
def tick():
    global last_display,last_dpi,last_ui,last_tick,last_heartbeat,last_audio,last_audio_ui
    now=time.time()
    if now-last_tick>12 or now<last_tick:on_resume()
    last_tick=now
    if (BASE/'stop.request').exists():stop.set()
    if stop.is_set():icon.stop(); root.destroy(); return
    if icon.visible:
        if now-last_heartbeat>=5:(BASE/'running.flag').write_text(str(os.getpid()),encoding='ascii'); last_heartbeat=now
        while not notifications.empty():
            try:icon.notify(notifications.get_nowait(),'KEPPI VOLT')
            except Exception:logging.exception('Notificação')
    if diag_request.is_set():diag_request.clear(); diagnostics()
    if show.is_set():
        show.clear(); toggle(); last_ui=None; last_dpi=None; last_audio_ui=None
    with lock: current=list(state); times=list(last_read)
    while not audio_results.empty():last_audio,_=audio_results.get_nowait()
    if panel_open.is_set():
        ui=[(x,reading_age(t,now)) for x,t in zip(current,times)]
        if ui!=last_ui:
            for ((v,c,st),age),(percent,status,bar) in zip(ui,rows):
                title,detail,stale=battery_status(v,c,st,age); color=MUTED if stale else ('#78d8ad' if DARK else '#167044') if c else ('#ff9097' if DARK else '#ae2639') if v<=20 else FG
                bar_color=color if stale or c or (v is not None and v<=20) else accent
                percent.configure(text=('~' if st=='Estimativa' else '')+f'{v}%' if v is not None else '—',fg=color)
                status.configure(text=title+'\n'+detail)
                bar.delete('all'); w=max(20,bar.winfo_width()); bar.create_line(3,3,w-3,3,fill=TRACK,width=4,capstyle='round');
                if v is not None and v>0:bar.create_line(3,3,3+(w-6)*v/100,3,fill=bar_color,width=4,capstyle='round')
            last_ui=ui
        if dpi_state!=last_dpi and not dpi_slider.dragging:
            v,values,msg=dpi_state; maximum=min(max(values),max(6400,v or 0,settings.get('favorite_dpi') or 0)) if values else 6400; minimum=min(values) if values else 100
            dpi_slider.configure_range(minimum,maximum,bool(values and v is not None)); dpi_slider.set(v or minimum); dpi_label.configure(text=(f'{v} DPI' + (' · não confirmado' if msg=='Alteração não confirmada' else '')) if v is not None else 'Indisponível'); update_favorite(); last_dpi=dpi_state
        if last_audio!=last_audio_ui and not any(x[4].dragging for x in audio_widgets.values()):show_audio(last_audio); last_audio_ui=list(last_audio)
        startup_label.configure(text=startup_status())
    if current!=last_display:icon.icon=picture(); icon.title=tooltip(current)[:120]; last_display=current
    root.after(250 if panel_open.is_set() else 500,tick)
(BASE/'running.flag').unlink(missing_ok=True)
threading.Thread(target=icon.run,daemon=True).start(); threading.Thread(target=hid_loop,args=(0,),daemon=True).start(); threading.Thread(target=hid_loop,args=(1,),daemon=True).start(); threading.Thread(target=ble_loop,daemon=True).start(); threading.Thread(target=audio_loop,daemon=True).start(); root.after(500,tick); root.mainloop()
if not stop.is_set():sys.exit(1)
