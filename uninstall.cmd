@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "APP=%LOCALAPPDATA%\KeppiVoltSecure"
if /I not "%~dp0"=="%APP%\" exit /b 1
if not exist "%APP%\.volt-owned" exit /b 1
echo Remover KEPPI VOLT Secure? O Python compartilhado sera preservado.
choice /C SN /N /M "[S] Remover  [N] Cancelar: "
if errorlevel 2 exit /b 0
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v KeppiVolt | findstr /I /C:"KeppiVoltSecure" >nul
if not errorlevel 1 reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v KeppiVolt /f >nul
>"%APP%\stop.request" echo stop
timeout /t 25 /nobreak >nul
del /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\KEPPI VOLT Secure.lnk" >nul 2>&1
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\KeppiVoltSecure" /f >nul 2>&1
cd /d "%TEMP%"
rd /s /q "%APP%"
if exist "%APP%" (
  echo Alguns arquivos estao em uso. Feche VOLT na bandeja e execute novamente.
  pause
  exit /b 1
)
echo VOLT removido. O atalho antigo, se existir, pode ser apagado manualmente.
pause
