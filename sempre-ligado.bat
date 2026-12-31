@echo off
cd /d "%~dp0"
title JB RH Intelligence (sempre ligado)
set PY=.venv\Scripts\python.exe
if not exist .venv\ok.txt (
  echo Abra o iniciar.bat uma vez antes, para instalar o sistema.
  pause
  exit /b
)
echo L = Ligar agora e sempre que o Windows iniciar, sem janela
echo D = Desligar e nao iniciar mais com o Windows
choice /c LD /m "O que voce quer"
if errorlevel 2 goto desligar

%PY% -m app.servidor ligado
if not errorlevel 1 (
  echo O sistema ja esta aberto. Feche a janela preta do iniciar.bat e rode este arquivo de novo.
  echo Se nao houver janela preta aberta, ele ja esta rodando sozinho.
  pause
  exit /b
)
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $l=[Environment]::GetFolderPath('Startup')+'\JB RH Intelligence.lnk'; $s=$w.CreateShortcut($l); $s.TargetPath='%CD%\.venv\Scripts\pythonw.exe'; $s.Arguments='-m app.servidor'; $s.WorkingDirectory='%CD%'; $s.Save(); $u=$w.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\JB RH Intelligence.url'); $u.TargetPath='http://127.0.0.1:5000'; $u.Save(); Start-Process $l"
if errorlevel 1 goto erro
echo Ligando...
%PY% -m app.servidor esperar
if errorlevel 1 goto erro
start http://127.0.0.1:5000
echo.
echo Pronto. Pode fechar esta janela: o sistema continua ligado.
echo Para abrir depois, use o icone "JB RH Intelligence" na area de trabalho.
pause
exit /b

:desligar
powershell -NoProfile -Command "Remove-Item -ErrorAction SilentlyContinue ([Environment]::GetFolderPath('Startup')+'\JB RH Intelligence.lnk')"
%PY% -m app.servidor parar
if errorlevel 1 (echo Ainda ha uma janela do iniciar.bat aberta. Feche-a.) else (echo Desligado.)
pause
exit /b

:erro
echo Nao ligou. Envie para o Claude o arquivo instance\servidor.log.
pause
