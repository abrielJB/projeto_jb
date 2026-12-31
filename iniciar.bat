@echo off
cd /d "%~dp0"
title JB RH Intelligence (teste local)
set FLASK_APP=app
set PYTHONUTF8=1
set PYTHONPYCACHEPREFIX=%~dp0.venv\cache
if not exist .venv\ok.txt goto novo
fc /b requirements.txt .venv\instalado.txt >nul 2>nul && goto rodar
goto pacotes

:novo
call :achar
if defined PY goto instalar
echo O Python nao foi encontrado neste computador.
where winget >nul 2>nul || goto sempython
choice /c SN /m "Instalar o Python 3.13 agora"
if errorlevel 2 goto sempython
winget install -e --id Python.Python.3.13
call :achar
if not defined PY goto sempython

:instalar
echo Preparando o sistema. So na primeira vez, precisa de internet...
if exist .venv rmdir /s /q .venv
%PY% -m venv .venv || goto erro

:pacotes
echo Instalando componentes. Precisa de internet...
.venv\Scripts\python -m pip install -q -r requirements.txt || goto erro
copy /y requirements.txt .venv\instalado.txt >nul
echo ok> .venv\ok.txt

:rodar
.venv\Scripts\python -m app.servidor ligado && goto aberto
.venv\Scripts\python -m flask db upgrade || goto erro
.venv\Scripts\python -m flask dados-demo || goto erro
if exist instance\senha8.txt goto pronto
.venv\Scripts\python -m flask senhas-demo || goto erro
echo ok> instance\senha8.txt
:pronto
echo.
echo Sistema em http://127.0.0.1:5000
echo Logins de teste: instance\acessos-demo.txt
echo Deixe esta janela aberta. Mudou um arquivo? E so apertar F5 no navegador.
echo Para encerrar, feche esta janela.
if exist instance\acessos-demo.txt start "" notepad instance\acessos-demo.txt
echo.
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:5000"
.venv\Scripts\python -m flask run --port 5000 --reload
goto fim

:aberto
echo O sistema ja esta ligado. Abrindo no navegador.
start http://127.0.0.1:5000
goto fim

:sempython
echo Python 3.10 ou mais novo nao foi encontrado.
echo Abra o Prompt de Comando e rode: winget install -e --id Python.Python.3.13
echo Se acabou de instalar, feche esta janela e abra o iniciar.bat de novo.
goto fim

:erro
echo.
echo Algo falhou. Copie a mensagem acima e envie para o Claude.

:fim
pause
exit /b

:achar
set PY=
set TESTE=-c "import sys; sys.exit(sys.version_info < (3,10))"
py -3 %TESTE% >nul 2>nul && set PY=py -3
if defined PY exit /b
python %TESTE% >nul 2>nul && set PY=python
if defined PY exit /b
for %%V in (310 311 312 313 314) do (
  if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
  if exist "%ProgramFiles%\Python%%V\python.exe" set PY="%ProgramFiles%\Python%%V\python.exe"
)
exit /b
