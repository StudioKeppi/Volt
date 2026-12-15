        if(Test-Path -LiteralPath (Join-Path $app 'ready.flag')) {
            if((Get-Item -LiteralPath $app -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Pasta redirecionada.'}
            if(-not (Test-Path -LiteralPath (Join-Path $app '.volt-owned'))){throw 'Instalação não identificada.'}
            $python=Join-Path $app '.venv\Scripts\python.exe'; $pythonw=Join-Path $app '.venv\Scripts\pythonw.exe'
            if(-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $pythonw) -or -not (Test-Path -LiteralPath (Join-Path $app 'manifesto.json'))){throw 'Ambiente anterior incompleto. Não foi alterado.'}
            $payloads=@{'volt.pyw'='__PY_PAYLOAD__';'supervisor.pyw'='__SUPERVISOR_PAYLOAD__';'volt.ico'='__ICO_PAYLOAD__'}
            $backup=Join-Path $here 'backup'; New-Item -ItemType Directory -Path $backup -Force | Out-Null
            foreach($name in $payloads.Keys){Copy-Item -LiteralPath (Join-Path $app $name) -Destination (Join-Path $backup $name) -Force}
            function Stop-VoltUpdate {
                Set-Content -LiteralPath (Join-Path $app 'stop.request') -Value 'stop'
                for($j=0;$j -lt 35;$j++){
                    $active=@(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" | Where-Object { $_.CommandLine -and ($_.CommandLine.IndexOf((Join-Path $app 'supervisor.pyw'),[StringComparison]::OrdinalIgnoreCase) -ge 0 -or $_.CommandLine.IndexOf((Join-Path $app 'volt.pyw'),[StringComparison]::OrdinalIgnoreCase) -ge 0) })
                    if($active.Count -eq 0){return}; Start-Sleep -Seconds 1
                }
                throw 'O VOLT ainda está aberto. Saia pelo ícone e tente novamente.'
            }
            $stopped=$false; $changed=$false
            try {
                Progress-Step 22 'Encerrando a versão anterior com segurança...'
                Stop-VoltUpdate; $stopped=$true
                Progress-Step 50 'Atualizando o painel e preservando suas preferências...'
                $changed=$true
                foreach($name in $payloads.Keys){[IO.File]::WriteAllBytes((Join-Path $app $name),[Convert]::FromBase64String($payloads[$name]))}
                Run-Program $python ('-I -m py_compile "'+(Join-Path $app 'volt.pyw')+'" "'+(Join-Path $app 'supervisor.pyw')+'"')
                Remove-Item -LiteralPath (Join-Path $app 'stop.request') -Force -ErrorAction SilentlyContinue
                Remove-Item -LiteralPath (Join-Path $app 'running.flag') -Force -ErrorAction SilentlyContinue
                Progress-Step 80 'Confirmando o novo ícone na bandeja...'
                $proc=Start-Process -FilePath $pythonw -ArgumentList ('-I "'+(Join-Path $app 'supervisor.pyw')+'"') -WorkingDirectory $app -PassThru
                $running=Join-Path $app 'running.flag'
                for($j=0;$j -lt 70 -and -not (Test-Path -LiteralPath $running);$j++){Start-Sleep -Seconds 1; $proc.Refresh(); if($proc.HasExited){throw 'Falha na abertura da atualização.'}}
                if(-not (Test-Path -LiteralPath $running)){throw 'O novo painel não confirmou a inicialização.'}
                $runKey='HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'; New-Item -Path $runKey -Force | Out-Null
                $command='"'+$pythonw+'" -I "'+(Join-Path $app 'supervisor.pyw')+'" --startup'
                New-ItemProperty -Path $runKey -Name 'KeppiVolt' -PropertyType String -Value $command -Force | Out-Null
                if((Get-ItemProperty -Path $runKey -Name KeppiVolt).KeppiVolt -cne $command){throw 'Falha no registro de início.'}
                $un='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\KeppiVoltSecure'
                if(Test-Path $un){Set-ItemProperty -Path $un -Name DisplayVersion -Value '0.7.4'; Set-ItemProperty -Path $un -Name Publisher -Value 'github.com/StudioKeppi'; Set-ItemProperty -Path $un -Name DisplayIcon -Value (Join-Path $app 'volt.ico')}
                # Refresh only VOLT's existing Start-menu shortcut, never other apps or pinned icons.
                try {
                    $folder=[Environment]::GetFolderPath('Programs')
                    if($folder -and (Test-Path -LiteralPath $folder)){
                        $shell=New-Object -ComObject WScript.Shell
                        $lnk=$shell.CreateShortcut((Join-Path $folder 'KEPPI VOLT Secure.lnk')); $lnk.TargetPath=$pythonw; $lnk.Arguments='-I "'+(Join-Path $app 'supervisor.pyw')+'"'; $lnk.WorkingDirectory=$app; $lnk.IconLocation=(Join-Path $app 'volt.ico')+',0'; $lnk.Save()
                    }
                } catch { Add-Content -LiteralPath (Join-Path $app 'diagnostico.log') -Value ('Atalho VOLT: '+$_) -ErrorAction SilentlyContinue }
                try { $credits=Join-Path $app 'CREDITOS.txt'; if(Test-Path -LiteralPath $credits){ $content=[IO.File]::ReadAllText($credits); [IO.File]::WriteAllText($credits,$content.Replace('by @endelkeppi','github.com/StudioKeppi'),[Text.Encoding]::UTF8) } } catch {}
                Set-Content -LiteralPath (Join-Path $app 'ready.flag') -Value '0.7.4' -Encoding ASCII
                Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
                Progress-Step 100 'Atualizado! Procure as três barras perto do relógio.'; exit 0
            } catch {
                $problem=$_
                if($changed){
                    Stop-VoltUpdate
                    foreach($name in $payloads.Keys){Copy-Item -LiteralPath (Join-Path $backup $name) -Destination (Join-Path $app $name) -Force}
                }
                if($stopped){Remove-Item -LiteralPath (Join-Path $app 'stop.request') -Force -ErrorAction SilentlyContinue; Start-Process -FilePath $pythonw -ArgumentList ('-I "'+(Join-Path $app 'supervisor.pyw')+'"') -WorkingDirectory $app}
                else {Remove-Item -LiteralPath (Join-Path $app 'stop.request') -Force -ErrorAction SilentlyContinue}
                throw $problem
            }
        }
