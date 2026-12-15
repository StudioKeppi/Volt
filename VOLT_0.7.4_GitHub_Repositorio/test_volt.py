from collections import deque
from PIL import Image, ImageDraw
import ast, threading, unittest, queue, hashlib, importlib.util, sys, re, time, json, tempfile
from pathlib import Path
P=Path(__file__).resolve().parent
# Exercise the actual pure logic without importing the Windows GUI or hardware drivers.
tree=ast.parse((P/'volt.pyw').read_text())
nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in {'normalize','FlipParser','setstate','notify','dpi_values','read_dpi','audio_kind','apply_volume','reading_age','load_settings','valid_cache','load_cache','nearest_dpi','tooltip','tool_window_style','picture','AudioCommands','battery_status'}]
ns={'deque':deque,'threading':threading,'queue':queue,'Image':Image,'ImageDraw':ImageDraw,'re':re,'lock':threading.Lock(),'state':[None]*3,'alerts':[set() for _ in range(3)],'previous':[None]*3,'NAMES':['Mouse','Headset','Flip'],'notifications':queue.Queue(32),'last_read':[None]*3,'settings':{'alerts':[True]*3},'time':time,'json':json,'cache':[None]*3,'save_cache':lambda:None}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'volt.pyw','exec'),ns)
spec=importlib.util.spec_from_file_location('verify_install',P/'verify_install.py'); verify=importlib.util.module_from_spec(spec);spec.loader.exec_module(verify)
class Tests(unittest.TestCase):
    def setUp(self):
        ns['cache']=[None]*3;ns['state']=[None]*3;ns['alerts']=[set() for _ in range(3)];ns['previous']=[None]*3;ns['notifications']=queue.Queue(32);ns['last_read']=[None]*3;ns['settings']={'alerts':[True]*3}
    def test_invalid_levels(self):
        for value in (-1,101,200,True,5.5,'50',None):self.assertIsNone(ns['normalize']((value,False,'USB'))[0])
    def test_zero_real(self): self.assertEqual(ns['normalize']((0,False,'USB'))[0],0)
    def test_charging_unknown(self): self.assertIsNone(ns['normalize']((40,1,'USB'))[1])
    def test_fragmented(self):
        p=ns['FlipParser']();self.assertEqual(p.feed(bytes.fromhex('AA120300')),[]);self.assertEqual(p.feed(bytes.fromhex('448A')),[(10,True,'Bluetooth')])
    def test_two_frames(self):
        p=ns['FlipParser']();self.assertEqual(p.feed(bytes.fromhex('aa120300441eaa12030044e4')),[(30,False,'Bluetooth'),(100,True,'Bluetooth')])
    def test_invalid_frame(self): self.assertEqual(ns['FlipParser']().feed(bytes.fromhex('aa120300447f')),[])
    def test_bounded_buffer(self):
        p=ns['FlipParser']();self.assertEqual(p.feed(b'X'*5000),[]); self.assertEqual(len(p.buf),0)
    def test_alerts(self):
        for v in (21,20,19,15,10,9):ns['setstate'](0,(v,False,'USB'))
        self.assertEqual(ns['notifications'].qsize(),2)
    def test_direct_critical(self):
        ns['setstate'](0,(5,False,'USB'));self.assertEqual(ns['alerts'][0],{10,20});self.assertEqual(ns['notifications'].qsize(),1)
    def test_charge_suppresses(self):
        ns['setstate'](0,(9,True,'USB'));self.assertEqual(ns['notifications'].qsize(),0)
    def test_full(self):
        ns['setstate'](0,(99,True,'USB'));ns['setstate'](0,(100,True,'USB'));ns['setstate'](0,(100,True,'USB'));self.assertEqual(ns['notifications'].qsize(),1)
    def test_stale_no_alert(self):
        ns['setstate'](0,(9,False,'Última leitura / inativo'));self.assertEqual(ns['notifications'].qsize(),0)
    def test_rearm(self):
        for v in (20,40,20):ns['setstate'](0,(v,False,'USB'))
        self.assertEqual(ns['notifications'].qsize(),2)
    def test_digest(self):
        verify.check_hash(b'abc',hashlib.sha256(b'abc').hexdigest());self.assertRaises(ValueError,verify.check_hash,b'abc','0'*64)
    def test_urls(self):
        verify.validate_url('https://files.pythonhosted.org/packages/test.whl','files.pythonhosted.org')
        for url in ('http://pypi.org','https://pypi.org.evil.invalid','https://pypi.org@evil.invalid','https://pypi.org:80','file:///c:/temp/x','https://user@pypi.org'):
            self.assertRaises(ValueError,verify.validate_url,url)
    def test_allowlist(self):
        for name in ('pyusb','pyserial','libusb-package'): self.assertNotIn(name,verify.ALLOWED)
        self.assertIn('winrt-windows-devices-bluetooth',verify.ALLOWED)
    def test_dpi_range(self):
        self.assertEqual(ns['dpi_values']([0,0,100,0xe0,50,1,44,0,0]),(100,150,200,250,300))
    def test_dpi_malformed(self):
        for r in ([0,0xe0,50,1,44],[0,0,100,0xe0,0,1,44],[1,0,100]):self.assertEqual(ns['dpi_values'](r),())
    def test_dpi_validated_readback(self):
        class Channel:
            def __init__(self): self.value=100;self.writes=[]
            def request(self,slot,f,fn,params):
                if f==0:return [8,0,0]
                if fn==1:return [0,0,100,0xe0,50,1,44,0,0]
                if fn==2:return [0,self.value>>8,self.value&255,0,100]
                if fn==3:self.value=params[1]*256+params[2];self.writes.append(self.value);return [0,0,0]
        c=Channel(); self.assertEqual(ns['read_dpi'](c,1,250)[0],250); self.assertEqual(c.writes,[250]); self.assertEqual(ns['read_dpi'](c,1,251)[2],'DPI não permitido');self.assertEqual(c.writes,[250])
    def test_dpi_unsupported(self):
        class Channel:
            def request(self,*args):return [0,0,0]
        self.assertEqual(ns['read_dpi'](Channel(),1,800),(None,(),'DPI não suportado'))
    def test_audio_match(self):
        for name,kind in [('Headphones (JBL Quantum 910 Wireless Game)',1),('JBL FLIP7',2),('Speakers (Realtek)',None),('JBL Flip 70',None)]:self.assertEqual(ns['audio_kind'](name),kind)
    def test_flip_identity(self):
        p=ns['FlipParser']();p.feed(bytes.fromhex('aa12080048010203040506'));self.assertEqual(p.identity,'010203040506')
    def test_volume_changes(self):
        class V:
            def __init__(self): self.v=.98;self.m=False
            def GetMasterVolumeLevelScalar(self): return self.v
            def SetMasterVolumeLevelScalar(self,v,ctx):self.v=v
            def GetMute(self):return self.m
            def SetMute(self,m,ctx):self.m=m
        a,b=V(),V(); apply=ns['apply_volume']; apply(a,5); self.assertEqual(a.v,1); self.assertEqual(b.v,.98); apply(a,-5);self.assertEqual(a.v,.95);apply(a,'mute');self.assertTrue(a.m);self.assertFalse(b.m);self.assertRaises(ValueError,apply,a,99)
        a.v=.01;apply(a,-5);self.assertEqual(a.v,0)
    def test_main_versions(self):
        self.assertIn('pycaw==20260927',verify.ROOTS);self.assertIn('comtypes',verify.ALLOWED)
        self.assertIn('Pillow==13.0.0',verify.ROOTS)
    def test_alert_preference(self):
        ns['settings']['alerts'][1]=False
        ns['setstate'](1,(5,False,'USB')); ns['setstate'](0,(5,False,'USB'))
        self.assertEqual(ns['notifications'].qsize(),1)
    def test_reading_timestamp(self):
        ns['setstate'](1,(40,None,'USB / último evento')); first=ns['last_read'][1]
        self.assertIsNotNone(first)
        ns['setstate'](1,(40,None,'Última leitura / inativo')); self.assertEqual(ns['last_read'][1],first)
        ns['setstate'](1,(None,None,'Desconectado')); self.assertEqual(ns['last_read'][1],first)
    def test_reading_age(self):
        a=ns['reading_age']; self.assertEqual(a(None,100),'sem leitura'); self.assertEqual(a(100,100),'agora'); self.assertEqual(a(0,121),'há 2 min'); self.assertEqual(a(0,7200),'há 2 h')
    def test_absolute_volume(self):
        class V:
            v=.5
            def SetMasterVolumeLevelScalar(self,v,ctx):self.v=v
        a=V(); ns['apply_volume'](a,('set',37)); self.assertEqual(a.v,.37)
        for value in (-1,101,True,3.5): self.assertRaises(ValueError,ns['apply_volume'],a,('set',value))
    def test_settings_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'settings.json'; ns['settings_path']=path
            self.assertEqual(ns['load_settings']()['alerts'],[True]*3)
            path.write_text(json.dumps({'alerts':[False,True,False],'endpoints':{'1':'id-1','3':'not-allowed'}}))
            self.assertEqual(ns['load_settings'](),{'alerts':[False,True,False],'endpoints':{'1':'id-1'},'favorite_dpi':None})
            path.write_text('{broken'); self.assertEqual(ns['load_settings']()['alerts'],[True]*3)
    def test_all_dependencies_pinned(self):
        self.assertEqual(set(verify.PINS),verify.ALLOWED)
        self.assertTrue(all(re.fullmatch(r'[0-9]+(?:\.[0-9]+)*',v) for v in verify.PINS.values()))
    def test_recovery_bound(self):
        node=next(n for n in ast.parse((P/'supervisor.pyw').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='recovery_delay')
        n={}; exec(compile(ast.Module(body=[node],type_ignores=[]),'supervisor.pyw','exec'),n)
        self.assertEqual([n['recovery_delay'](i) for i in (1,2,3,4)],[3,10,30,None])
    def test_cache_retains_last_valid(self):
        ns['setstate'](2,(38,True,'Bluetooth')); first=ns['last_read'][2]
        ns['setstate'](2,(None,None,'Não encontrada'))
        self.assertEqual(ns['state'][2],(38,None,'Última leitura / Não encontrada')); self.assertEqual(ns['last_read'][2],first)
        self.assertEqual(ns['notifications'].qsize(),0)
        ns['setstate'](2,(39,False,'Bluetooth')); self.assertEqual(ns['state'][2],(39,False,'Bluetooth'))
    def test_valid_cache(self):
        n=time.time(); self.assertEqual(ns['valid_cache']([0,n]),(0,n)); self.assertIsNone(ns['valid_cache']([101,n]));self.assertIsNone(ns['valid_cache']([38,n+500]));self.assertIsNone(ns['valid_cache']([True,n]))
    def test_cache_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'cache.json';ns['cache_path']=p; n=time.time();p.write_text(json.dumps({'2':[38,n],'1':[200,n]}));self.assertEqual(ns['load_cache'](),[None,None,(38,n)])
    def test_nearest_dpi(self):
        self.assertEqual(ns['nearest_dpi']([100,150,200],174),150);self.assertEqual(ns['nearest_dpi']([100,150,200],175),150);self.assertIsNone(ns['nearest_dpi']([],1600))
    def test_tooltip(self):
        text=ns['tooltip']([(63,False,'USB'),(95,None,'USB / último evento'),(38,None,'Última leitura / Não encontrada')]);self.assertIn('G903: 63%',text);self.assertIn('Flip 7: 38% últ. (offline)',text);self.assertIn('Quantum 910: 95% (evento USB)',text);self.assertLess(len(text),128)
    def test_favorite_dpi(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'settings.json';ns['settings_path']=p;p.write_text(json.dumps({'favorite_dpi':2350}));self.assertEqual(ns['load_settings']()['favorite_dpi'],2350);p.write_text(json.dumps({'favorite_dpi':True}));self.assertIsNone(ns['load_settings']()['favorite_dpi'])
    def test_headset_age_not_reset_without_new_level(self):
        ns['setstate'](1,(95,None,'USB / último evento')); first=ns['last_read'][1];ns['setstate'](1,(95,None,'USB / último evento'));self.assertEqual(ns['last_read'][1],first)
    def test_tool_window_flags(self):
        f=ns['tool_window_style']; self.assertEqual(f(0),0x80); self.assertEqual(f(0x40000|0x8|0x100),0x188); self.assertEqual(f(0x80),0x80)
    def test_tray_unknown_and_stale_visible(self):
        ns['state']=[(None,None,'Não encontrada'),(2,None,'Última leitura / inativo'),(65,False,'USB')]
        im=ns['picture']()
        for x in (11,30):
            self.assertEqual(im.getpixel((x,40)),(166,174,186,255))
            self.assertEqual(im.getpixel((x,54)),(166,174,186,255))
        self.assertEqual(im.getpixel((0,0))[3],0)
    def test_live_volume_latest_per_endpoint(self):
        q=ns['AudioCommands'](4)
        for v in range(101):q.put_nowait(('flip',('set',v)))
        q.put_nowait(('headset',('set',20)))
        q.put_nowait(('flip',('set',17)))
        self.assertEqual(q.get_nowait(),('flip',('set',17)))
        self.assertEqual(q.get_nowait(),('headset',('set',20)))
        self.assertTrue(q.empty())
    def test_live_volume_preserves_mute_order(self):
        q=ns['AudioCommands'](); q.put_nowait(('flip',('set',10))); q.put_nowait(('flip','mute')); q.put_nowait(('flip',('set',70))); q.put_nowait(('flip',('set',80)))
        self.assertEqual([q.get_nowait() for _ in range(3)],[('flip',('set',10)),('flip','mute'),('flip',('set',80))])
        self.assertRaises(queue.Empty,q.get_nowait)
    def test_status_offline_with_cache(self):
        self.assertEqual(ns['battery_status'](38,None,'Última leitura / Não encontrada','há 2 min'),('Offline / não detectado','Última leitura · há 2 min',True))
    def test_status_offline_without_cache(self):
        self.assertEqual(ns['battery_status'](None,None,'Não encontrado','sem leitura'),('Offline / não detectado','Sem leitura de bateria',True))
    def test_status_headset_waiting(self):
        self.assertEqual(ns['battery_status'](None,None,'Sem evento / receptor','sem leitura'),('Sem evento do receptor','Sem leitura de bateria',True))
    def test_status_charging(self):
        self.assertEqual(ns['battery_status'](50,True,'Bluetooth','agora'),('Carregando','Leitura · agora',False))
    def test_status_bluetooth_error(self):
        self.assertEqual(ns['battery_status'](50,None,'Última leitura / Bluetooth indisponível','há 1 min'),('Bluetooth indisponível','Última leitura · há 1 min',True))
    def test_tooltip_offline_without_cache(self):
        self.assertIn('Flip 7: — (offline)',ns['tooltip']([(63,False,'USB'),(None,None,'Sem evento / receptor'),(None,None,'Não encontrada')]))
if __name__=='__main__':unittest.main(verbosity=2)
