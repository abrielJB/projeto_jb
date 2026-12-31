@echo off
cd /d "%~dp0"
title Enviar para o GitHub
set PATH=%PATH%;%ProgramFiles%\Git\cmd
where git >nul 2>nul && goto temgit
choice /c SN /m "O Git nao esta instalado. Instalar agora"
if errorlevel 2 exit /b
winget install -e --id Git.Git
where git >nul 2>nul && goto temgit
echo Se a instalacao terminou, feche esta janela e abra este arquivo de novo.
pause
exit /b

:temgit
git rev-parse --verify -q HEAD >nul 2>nul && goto enviar
echo Ligando esta pasta ao GitHub (so na primeira vez)...
git init -q -b main || goto erro
git config core.autocrlf false
git config user.name "abrielJB"
git config user.email "abrielJB@users.noreply.github.com"
git remote remove origin >nul 2>nul
git remote add origin https://github.com/abrielJB/projeto_jb.git
git fetch -q origin main || goto erro
git reset -q --mixed origin/main || goto erro
git branch -q --set-upstream-to=origin/main main
if not exist .env.exemplo git checkout -q -- .env.exemplo
if exist app\templates\unidade.html if exist _antigos move app\templates\unidade.html _antigos\ >nul

:enviar
git add -A || goto erro
git diff --cached --name-only | findstr /i /r "^instance/ ^_antigos/ ^\.venv/ \.db$ \.log$ \.env$ acessos" >nul && goto perigo
git diff --cached --quiet && goto semnada
echo.
echo ATENCAO: o repositorio e PUBLICO. Vai ser enviado:
echo   A = novo   M = alterado   D = apagado
echo.
git diff --cached --name-status
echo.
choice /c SN /m "Enviar"
if errorlevel 2 goto cancelar
set MSG=
set /p MSG=O que mudou (Enter para "Atualizacao"): 
if not defined MSG set MSG=Atualizacao
set MSG=%MSG:"=%
git commit -q -m "%MSG%" || goto erro

:sobe
git pull -q --rebase origin main || goto conflito
git push -q origin main || goto erro
echo.
echo Enviado: https://github.com/abrielJB/projeto_jb
pause
exit /b

:semnada
for /f %%N in ('git rev-list --count origin/main..HEAD') do if not "%%N"=="0" goto sobe
echo Nada mudou desde o ultimo envio.
pause
exit /b

:cancelar
git reset -q
echo Nada foi enviado.
pause
exit /b

:perigo
git reset -q
echo PAREI: ha banco, senha ou registro na lista. Nada foi enviado. Avise o Claude.
pause
exit /b

:conflito
git rebase --abort >nul 2>nul
echo O GitHub tem uma mudanca que bate com a sua. Nada foi perdido nem enviado. Avise o Claude.
pause
exit /b

:erro
echo.
echo Nao deu certo. Tire um print desta janela e envie para o Claude.
pause
