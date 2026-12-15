"""Resolve only wheel distributions, audit versions, verify digests, install offline.
Network access is confined to initial setup. No device data leaves the PC.
"""
import base64, hashlib, json, os, re, subprocess, sys, urllib.request, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMMIT = '3c2a07260ee0946879dbf4851939506ee20ef72f'
ROOTS = ['hidapi==0.16.0', 'pystray==0.19.5', 'Pillow==13.0.0', 'bleak==3.1.0', 'pycaw==20260927', 'comtypes==1.4.17', 'psutil==7.2.2', 'pip==26.3.1']
WINRT_NAMES = ['winrt-runtime','winrt-windows-devices-bluetooth','winrt-windows-devices-bluetooth-advertisement','winrt-windows-devices-bluetooth-genericattributeprofile','winrt-windows-devices-enumeration','winrt-windows-devices-radios','winrt-windows-foundation','winrt-windows-foundation-collections','winrt-windows-storage-streams','winrt-windows-devices-bluetooth-background','winrt-windows-system','winrt-windows-storage','winrt-windows-security-cryptography','winrt-windows-devices-bluetooth-rfcomm']
PINS = {x.split('==')[0].lower():x.split('==')[1] for x in ROOTS}
PINS.update({x:'3.2.1' for x in WINRT_NAMES})
PINS.update({'six':'1.17.0','typing-extensions':'4.16.0'})
ALLOWED=set(PINS)

HOSTS = {'pypi.org','files.pythonhosted.org','api.github.com','api.osv.dev'}

def canonical(s): return re.sub(r'[-_.]+','-',s).lower()
def validate_url(url, expected=None):
    u=urllib.parse.urlsplit(url)
    if u.scheme!='https' or u.hostname not in HOSTS or (expected and u.hostname!=expected) or u.username or u.password or u.port not in (None,443): raise ValueError('Origem de download não autorizada')
    return u
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        validate_url(newurl,urllib.parse.urlsplit(req.full_url).hostname)
        return super().redirect_request(req,fp,code,msg,headers,newurl)
OPENER=urllib.request.build_opener(Redirect())
def fetch(url,data=None,limit=30_000_000):
    validate_url(url)
    r=urllib.request.Request(url,data=data,headers={'User-Agent':'KeppiVolt-Setup/0.6','Accept':'application/json' if 'files.pythonhosted.org' not in url else '*/*',**({'Content-Type':'application/json'} if data is not None else {})})
    with OPENER.open(r,timeout=45) as res:
        validate_url(res.geturl(),urllib.parse.urlsplit(url).hostname)
        content=res.read(limit+1)
        if len(content)>limit: raise ValueError('Arquivo excede limite')
        return content

def get_json(url,data=None): return json.loads(fetch(url,None if data is None else json.dumps(data).encode()))
def pip(*args):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('PIP_','PYTHON'))}
    env['PIP_CONFIG_FILE']=os.devnull
    subprocess.run([sys.executable,'-I','-m','pip','--isolated','--disable-pip-version-check','--no-cache-dir',*map(str,args)],env=env,check=True)
def check_hash(data,expected):
    if not re.fullmatch(r'[0-9a-f]{64}',expected) or hashlib.sha256(data).hexdigest()!=expected: raise ValueError('SHA-256 não confere')
def install():
    work=ROOT/'setup-cache'; work.mkdir(exist_ok=False)
    report=work/'report.json'
    constraints=work/'constraints.txt'; constraints.write_text(''.join(f'{k}=={v}\n' for k,v in sorted(PINS.items())),encoding='ascii')
    pip('install','--dry-run','--ignore-installed','--only-binary=:all:','--index-url','https://pypi.org/simple/','--report',report,'--constraint',constraints,*ROOTS)
    resolved=json.loads(report.read_text(encoding='utf-8'))['install']
    if not resolved: raise ValueError('Resolução vazia')
    records=[]; seen=set()
    for obj in resolved:
        meta=obj['metadata']; name=canonical(meta['name']); version=meta['version']; info=obj['download_info']; url=info['url']
        if name not in ALLOWED or version!=PINS.get(name) or name in seen or obj.get('is_yanked') or obj.get('is_direct'): raise ValueError('Dependência não autorizada: '+name)
        seen.add(name)
        u=validate_url(url,'files.pythonhosted.org'); filename=urllib.parse.unquote(u.path.rsplit('/',1)[-1]);
        if not re.fullmatch(r'[A-Za-z0-9_.+!-]+\.whl',filename): raise ValueError('Somente wheels são permitidos')
        digest=info['archive_info']['hashes']['sha256']
        detail=get_json(f'https://pypi.org/pypi/{name}/{urllib.parse.quote(version,safe="")}/json')
        if canonical(detail['info']['name'])!=name or detail['info']['version']!=version: raise ValueError('Metadados PyPI divergentes')
        if any(not x.get('withdrawn') for x in detail.get('vulnerabilities',[])): raise ValueError('Vulnerabilidade PyPI: '+name+' '+version)
        matching=[f for f in detail['urls'] if f['filename']==filename and f['url']==url and f['digests']['sha256']==digest and not f.get('yanked')]
        if len(matching)!=1: raise ValueError('Arquivo não confirmado pelo PyPI: '+name)
        records.append({'name':name,'version':version,'url':url,'filename':filename,'sha256':digest})
    if not {'hidapi','pystray','pillow','bleak','pip','pycaw','comtypes','psutil'}<=seen: raise ValueError('Dependências principais ausentes')
    response=get_json('https://api.osv.dev/v1/querybatch',{'queries':[{'package':{'name':r['name'],'ecosystem':'PyPI'},'version':r['version']} for r in records]})
    results=response['results']
    if len(results)!=len(records): raise ValueError('Resposta OSV incompleta')
    for r,result in zip(records,results):
        if result.get('vulns') or result.get('next_page_token'): raise ValueError('Alerta OSV: '+r['name']+' '+r['version']+' '+str([v.get('id') for v in result.get('vulns',[])]))
    wheels=work/'wheels'; wheels.mkdir()
    for r in records:
        data=fetch(r['url'],limit=100_000_000); check_hash(data,r['sha256']); (wheels/r['filename']).write_bytes(data)
    lock=ROOT/'requirements.lock.txt'; lock.write_text(''.join(f"{r['name']}=={r['version']} --hash=sha256:{r['sha256']}\n" for r in records),encoding='ascii')
    # Exact selected wheels; no index, no source builds, no new dependency resolution.
    pip('install','--no-index','--find-links',wheels,'--only-binary=:all:','--no-deps','--require-hashes','-r',lock)
    pip('check')
    source=ROOT/'HaloBattery-1.18.0'; (source/'providers').mkdir(parents=True,exist_ok=False)
    # Use the exact upstream commit referenced by the immutable release, without executing its __init__.
    paths=['providers/logitech.py','providers/jbl.py','providers/hidlist.py','providers/base.py','LICENSE']
    sources=[]
    for p in paths:
        meta=get_json(f'https://api.github.com/repos/HeyOkay/HaloBattery/contents/{p}?ref={COMMIT}')
        if meta['path']!=p or meta['type']!='file' or meta['encoding']!='base64': raise ValueError('Arquivo GitHub inesperado: '+p)
        data=base64.b64decode(meta['content'].replace('\n',''),validate=True)
        git_hash=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
        if git_hash!=meta['sha'] or len(data)!=meta['size']: raise ValueError('Integridade Git inválida: '+p)
        if p.endswith('.py'): compile(data,p,'exec')
        (source/p).write_bytes(data); sources.append({'path':p,'git_blob':git_hash,'sha256':hashlib.sha256(data).hexdigest()})
    (source/'providers/__init__.py').write_text('# Isolated provider subset for VOLT. See LICENSE.\n',encoding='utf-8')
    (ROOT/'manifesto.json').write_text(json.dumps({'python':sys.version,'commit':COMMIT,'packages':records,'source_files':sources,'checks':['PyPI metadata and SHA256','OSV querybatch','pip check','Git blob consistency']},indent=2),encoding='utf-8')
    sys.path.insert(0,str(source))
    from providers.logitech import LogitechProvider
    from providers.jbl import JblProvider
    import hid, tkinter, pystray, PIL, bleak, comtypes, psutil
    from pycaw.pycaw import AudioUtilities
    assert callable(AudioUtilities.GetAllDevices)
    # Read-only smoke test of the actual Windows audio subsystem. No audio change.
    AudioUtilities.GetAllDevices(data_flow=0,device_state=1)
    from providers.logitech import _Channel
    assert callable(_Channel.request) and callable(LogitechProvider._read)
    LogitechProvider(); JblProvider()
    print('Dependências importadas e leitores inicializados.',flush=True)
if __name__=='__main__': install()
