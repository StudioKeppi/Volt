from pathlib import Path
import re,struct,base64,subprocess,io
from PIL import Image,ImageDraw
p=Path('.')
# Generate native BMP ICO manually: 32-bit BGRA with an explicit AND mask; avoids GDI+ PNG-in-ICO glitches.
images=[]
for n in (16,24,32,48,64):
    im=Image.new('RGBA',(n,n)); d=ImageDraw.Draw(im)
    for i,h in enumerate((.78,.57,.36)):
        x=round(n*(.10+i*.29)); w=max(2,round(n*.20)); y=round(n*(.89-h)); bot=round(n*.89)-1
        d.rounded_rectangle((x,y,x+w-1,bot),radius=max(0,round(n*.045)),fill=('#f2f4f5' if i<2 else '#8ab7f8'))
    raw=b''.join(im.crop((0,y,n,y+1)).tobytes('raw','BGRA') for y in reversed(range(n)))
    stride=((n+31)//32)*4; mask=bytearray()
    for y in reversed(range(n)):
        row=bytearray(stride)
        for x in range(n):
            if im.getpixel((x,y))[3]==0:row[x//8]|=0x80>>(x%8)
        mask+=row
    bmp=struct.pack('<IiiHHIIiiII',40,n,n*2,1,32,0,len(raw),0,0,0,0)+raw+mask
    images.append((n,bmp))
    if n==64:im.save('icon-preview.png')
header=struct.pack('<HHH',0,1,len(images)); off=6+16*len(images); entries=[]
for n,bmp in images:entries.append(struct.pack('<BBBBHHII',n,n,0,0,1,32,len(bmp),off));off+=len(bmp)
Path('volt.ico').write_bytes(header+b''.join(entries)+b''.join(x[1] for x in images))
# Rebuild .res using original resource headers and manifest.
old=Path('setup.res').read_bytes(); pos=0; manifest=None
while pos+8<=len(old):
    d,h=struct.unpack_from('<II',old,pos); typ=struct.unpack_from('<H',old,pos+10)[0]
    if typ==24:manifest=old[pos:((pos+h+d+3)&~3)]
    pos=(pos+h+d+3)&~3
assert manifest

def res(typ,id_,data):
    h=struct.pack('<IIHHHHIHHII',len(data),32,0xffff,typ,0xffff,id_,0,0x1030,0x409,0,0)
    return h+data+b'\0'*((-len(data))%4)
group=header+b''.join(struct.pack('<BBBBHHIH',n,n,0,0,1,32,len(bmp),i) for i,(n,bmp) in enumerate(images,1))
Path('setup.res').write_bytes(old[:32]+b''.join(res(3,i,bmp) for i,(_,bmp) in enumerate(images,1))+res(14,101,group)+manifest)
# Use working 0.6.1 script as the base, not the failed hidden-window 0.6.
t=Path('setup061.ps1').read_text(encoding='utf-8-sig').lstrip('\ufeff'); a=t.index('        if(Test-Path -LiteralPath $app){'); t=t[:a]+Path('upgrade.ps1').read_text()+t[a:]
for pat,f in [(r'(WriteAllBytes\(\$payload,\[Convert\]::FromBase64String\(\')[^\']+', 'volt.pyw'),(r'(WriteAllBytes\(\$supervisor,\[Convert\]::FromBase64String\(\')[^\']+','supervisor.pyw'),(r"(WriteAllBytes\(\(Join-Path \$app 'volt\.ico'\),\[Convert\]::FromBase64String\(')[^']+",'volt.ico'),(r"(\$iconBytes = \[Convert\]::FromBase64String\(')[^']+",'volt.ico')]:
    b64=base64.b64encode(Path(f).read_bytes()).decode(); t,n=re.subn(pat,lambda m:m.group(1)+b64,t); assert n==1,(pat,n)
for key,f in [('PY','volt.pyw'),('SUPERVISOR','supervisor.pyw'),('ICO','volt.ico')]:t=t.replace('__'+key+'_PAYLOAD__',base64.b64encode(Path(f).read_bytes()).decode())
t=t.replace('0.6 Secure Beta','0.7.4 Beta').replace('0.6.1 BETA','0.7.4 BETA').replace('0.6 SECURE','0.7.4 BETA').replace("DisplayVersion='0.6'","DisplayVersion='0.7.4'").replace("-Value '0.6' -Encoding ASCII","-Value '0.7.4' -Encoding ASCII")
t=t.replace("$pic.Image = $form.Icon.ToBitmap()", "$pic.Image = New-Object Drawing.Bitmap(64,64); $graphics=[Drawing.Graphics]::FromImage($pic.Image); $graphics.SmoothingMode=[Drawing.Drawing2D.SmoothingMode]::AntiAlias; $brush=New-Object Drawing.SolidBrush($fg); $graphics.FillRectangle($brush,7,9,12,46); $graphics.FillRectangle($brush,26,21,12,34); $brush.Dispose(); $brush=New-Object Drawing.SolidBrush($accent); $graphics.FillRectangle($brush,45,33,12,22); $brush.Dispose(); $graphics.Dispose()")
t=t.replace("$button.Text = 'Instalar VOLT';", "$button.Text = if(Test-Path -LiteralPath (Join-Path $app 'ready.flag')){'Atualizar VOLT'}else{'Instalar VOLT'};")
t=t.replace("$state = Label 'Auditoria online na instalação. Uso offline depois.'", "$state = Label 'Atualiza sem reinstalar as dependências existentes.'")
# Existing GUI is proven. Avoid PowerShell -WindowStyle Hidden on the parent; worker starts no console via .NET.
t=t.replace("$script:process = Start-Process -FilePath $psExe -ArgumentList ('-NoProfile -STA -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File \"' + $script:setupPath + '\" -Worker') -WindowStyle Hidden -PassThru", "$psi=New-Object Diagnostics.ProcessStartInfo; $psi.FileName=$psExe; $psi.Arguments=('-NoProfile -STA -ExecutionPolicy RemoteSigned -File \"' + $script:setupPath + '\" -Worker'); $psi.UseShellExecute=$false; $psi.CreateNoWindow=$true; $script:process=[Diagnostics.Process]::Start($psi)")
t=t.replace("[Console]::Error.WriteLine(($_ | Out-String))", "try { $dir=Join-Path $env:LOCALAPPDATA 'KeppiVoltLogs'; New-Item -ItemType Directory -Path $dir -Force | Out-Null; Add-Content -LiteralPath (Join-Path $dir 'abertura-instalador.log') -Value ($_ | Out-String) -Encoding UTF8 } catch {}")
t=t.replace("'#171A20'","'#101722'").replace("'#F4F5F6'","'#EDF3FC'").replace("'#A0A8B3'","'#A9B8CB'").replace("'#73D6AE'","'#8AB7F8'").replace("'#242932'","'#1B2737'"); Path('setup.ps1').write_text(t.lstrip('\ufeff'),encoding='utf-8-sig'); data=Path('setup.ps1').read_bytes(); assert data.startswith(b'\xef\xbb\xbfparam(') and not data.startswith(b'\xef\xbb\xbf\xef\xbb\xbf'); Path('payload.h').write_text('static const unsigned char payload[]={'+','.join(map(str,data))+'};\n')
# No console allocation, no SW_HIDE for the form itself.
c=Path('launcher.c').read_text().replace(' -WindowStyle Hidden','').replace('si.dwFlags=1;si.wShowWindow=0;','si.dwFlags=0;si.wShowWindow=1;').replace('Consulte o log da instalacao, se disponivel.', 'Consulte %LOCALAPPDATA%\\\\KeppiVoltLogs.')
Path('launcher.c').write_text(c)
subprocess.run(['clang','--target=x86_64-pc-windows-msvc','-Os','-ffreestanding','-fno-stack-protector','-fno-builtin','-c','launcher.c','-o','launcher.obj'],check=True)
subprocess.run(['lld-link','/entry:entry','/subsystem:windows','/machine:x64','/nodefaultlib','/out:KEPPI_VOLT_Setup_0.7.4_Beta.exe','launcher.obj','setup.res','kernel32.lib','user32.lib'],check=True)
