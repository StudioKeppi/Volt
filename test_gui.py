import tkinter as tk, ctypes, types, threading, queue, time, re, json, logging, os, sys
from tkinter import ttk
from pathlib import Path
from ctypes import wintypes
from PIL import Image, ImageDraw
from PIL import ImageGrab
import ast
import webbrowser
s=Path('volt.pyw').read_text(); tree=ast.parse(s)
# Run the real UI with fake hardware, Windows registry and tray. No Windows behavior claimed.
class FakeRegistry:
    HKEY_CURRENT_USER=0
    def OpenKey(self,*a): raise OSError()
class FakeIcon:
    def __init__(self,*a,**k):self.visible=False
    def stop(self):pass
    def notify(self,*a):pass
class FakeTray:
    Icon=FakeIcon
    Menu=staticmethod(lambda *args:args)
    MenuItem=staticmethod(lambda *a,**k:None)
state=[(63,False,'USB / receptor'),(95,None,'USB / último evento'),(38,None,'Última leitura / Não encontrada')]; last_read=[time.time()-15,time.time()-65,time.time()-120]
ns=dict(globals()); ns.update(BASE=Path('.'),winreg=FakeRegistry(),pystray=FakeTray(),NAMES=['Logitech G903','JBL Quantum 910','JBL Flip 7'],state=state,last_read=last_read,lock=threading.Lock(),panel_open=threading.Event(),settings={'favorite_dpi':2350,'endpoints':{},'alerts':[True]*3},dpi_state=(2350,tuple(range(100,25601,50)),'DPI atual'),dpi_commands=queue.Queue(1),dpi_wake=threading.Event(),audio_commands=queue.Queue(16),audio_wake=threading.Event(),audio_results=queue.Queue(4),refresh=threading.Event(),reset_ble=threading.Event(),diag_request=threading.Event(),show=threading.Event(),stop=threading.Event(),notifications=queue.Queue(),save_settings=lambda:None,panel_refresh=lambda:ns['panel_open'].set(),on_resume=lambda:None)
for n in tree.body:
 if isinstance(n,ast.FunctionDef) and n.name in ('picture','reading_age','nearest_dpi','tooltip','battery_status'):exec(compile(ast.Module(body=[n],type_ignores=[]),'volt.pyw','exec'),ns)
start=s.index('root=tk.Tk()'); end=s.index("(BASE/'running.flag').unlink(missing_ok=True)",start)
exec(s[start:end],ns)
r=ns['root'];r.deiconify();r.geometry('360x680+20+20'); r.update();ns['panel_open'].set(); ns['audio_results'].put(([(1,'game','JBL Quantum 910 Game',65,False),(1,'chat','JBL Quantum 910 Chat',40,False),(2,'flip','JBL Flip 7',38,False)],''));ns['tick']();r.update(); assert ns['dpi_label'].cget('text')=='2350 DPI'; assert ns['audio_widgets'][1][0].current()==0; assert ns['rows'][2][0].cget('text')=='38%'; assert 'Última leitura' in ns['rows'][2][1].cget('text'); assert 'Offline / não detectado' in ns['rows'][2][1].cget('text'); assert ns['audio_widgets'][2][1].cget('text')=='38%'; ImageGrab.grab(bbox=(20,20,380,20+r.winfo_reqheight())).save('panel-preview.png'); ns['choose_dpi'](2422);assert ns['dpi_commands'].get_nowait()==2400;ns['change_audio'](2,('set',23));assert ns['audio_commands'].get_nowait()==('flip',('set',23)); r.update(); print('GUI: widgets, stale battery, DPI slider, separate audio, automatic Game selection OK'); print('Requested geometry:',r.winfo_reqwidth(),r.winfo_reqheight());before=(r.winfo_rootx(),r.winfo_rooty(),r.winfo_width(),r.winfo_height())
ns['open_settings'](); r.update(); page=ns['settings_page']; assert page.winfo_ismapped(); assert page.winfo_toplevel()==r; assert not any(isinstance(w,tk.Toplevel) for w in r.winfo_children()); assert before==(r.winfo_rootx(),r.winfo_rooty(),r.winfo_width(),r.winfo_height()); assert page.winfo_rootx()>=r.winfo_rootx() and page.winfo_rooty()>=r.winfo_rooty(); assert page.winfo_rooty()+page.winfo_height()<=r.winfo_rooty()+r.winfo_height(); ImageGrab.grab(bbox=(20,20,380,700)).save('preferences-preview.png')
ns['alert_vars'][1].set(False); next(w for w in ns['alert_card'].winfo_children() if w.cget('text')=='JBL Quantum 910').invoke(); assert ns['settings']['alerts'][1] is True; next(w for w in ns['alert_card'].winfo_children() if w.cget('text')=='JBL Quantum 910').invoke(); assert ns['settings']['alerts'][1] is False
ns['refresh_flip'](); assert ns['refresh'].is_set(); ns['escape_panel'](); r.update(); assert not page.winfo_ismapped(); assert ns['panel_open'].is_set()
ns['open_settings'](); r.update(); ns['hide_panel'](); r.update(); assert not ns['panel_open'].is_set(); assert not page.winfo_ismapped(); assert r.state()=='withdrawn'
ns['toggle'](); r.update(); assert ns['panel_open'].is_set(); assert not page.winfo_ismapped(); assert ns['focus_job'] is not None; ns['hide_panel'](); assert ns['focus_job'] is None
print('GUI: inline preferences, unchanged geometry, no additional toplevel, alert toggle, refresh, Escape, hide/reopen and focus timer OK'); # Live slider sends commands before mouse release, then exact final position.
ns['toggle'](); r.update(); scale=ns['audio_widgets'][2][4]; scale.configure_range(0,100,True)
while not ns['audio_commands'].empty(): ns['audio_commands'].get_nowait()
scale.press(types.SimpleNamespace(x=10)); assert ns['audio_commands'].get_nowait()==('flip',('set',0)); assert scale.dragging
# Repeated drag within the throttle window is not enqueued.
scale.move(types.SimpleNamespace(x=scale.winfo_width()-10)); assert ns['audio_commands'].empty()
time.sleep(.07); scale.move(types.SimpleNamespace(x=scale.winfo_width()-10)); assert ns['audio_commands'].get_nowait()==('flip',('set',100)); assert scale.dragging
scale.release(types.SimpleNamespace(x=10)); assert ns['audio_commands'].get_nowait()==('flip',('set',0)); assert not scale.dragging
# DPI still applies only on release, not during drag.
d=ns['dpi_slider']; d.configure_range(100,6400,True); d.command=lambda v:ns['dpi_commands'].put_nowait(v); d.press(types.SimpleNamespace(x=10)); d.move(types.SimpleNamespace(x=d.winfo_width()-10)); assert ns['dpi_commands'].empty(); d.release(types.SimpleNamespace(x=d.winfo_width()-10)); assert ns['dpi_commands'].get_nowait()==6400
links=[]; ns['webbrowser']=types.SimpleNamespace(open=lambda url:links.append(url)); l=next(w for w in ns['foot'].winfo_children() if w.cget('text')=='github.com/StudioKeppi'); assert l.cget('fg')==ns['accent']; assert 'underline' in l.cget('font'); l.event_generate('<Button-1>'); r.update(); assert links==['https://github.com/StudioKeppi']
print('GUI: real-time volume before release, throttle, exact final value, DPI release-only, clickable GitHub profile OK'); ns['dark_theme']=lambda:False; ns['refresh_theme'](); r.update(); ns['tick'](); r.update(); assert ns['accent']=='#245ca1'; assert ns['BG']=='#eaf0f7'; ImageGrab.grab(bbox=(r.winfo_rootx(),r.winfo_rooty(),r.winfo_rootx()+r.winfo_width(),r.winfo_rooty()+r.winfo_height())).save('light-preview.png'); print('GUI: light palette OK'); r.destroy()
