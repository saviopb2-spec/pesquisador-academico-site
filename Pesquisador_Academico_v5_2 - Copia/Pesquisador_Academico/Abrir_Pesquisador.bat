@echo off
rem Abre o Pesquisador Academico com dois cliques.
rem Procura o Python, instala o que faltar (so na primeira vez) e abre a tela no navegador.
rem Desde a versao 4 o programa roda SEM janela preta: esta janelinha so aparece por alguns segundos.
setlocal
cd /d "%~dp0"
title Pesquisador Academico

if not exist "pesquisador.py" goto sem_arquivo

set "PY="
where py >nul 2>nul
if not errorlevel 1 (
  set "PY=py"
  goto achou_python
)
where python >nul 2>nul
if not errorlevel 1 (
  set "PY=python"
  goto achou_python
)
goto sem_python

:achou_python
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if errorlevel 1 goto sem_python

%PY% -c "import anthropic, requests" >nul 2>nul
if not errorlevel 1 goto verificar_pdf

echo.
echo  Instalando os complementos do programa (so acontece na primeira vez).
echo  Isso pode levar um ou dois minutos...
echo.
%PY% -m pip install --disable-pip-version-check anthropic requests
if errorlevel 1 goto erro_instalar

:verificar_pdf
rem Leitor de PDF: usado so na "Leitura completa". Se nao instalar, o programa abre mesmo assim.
%PY% -c "import pypdf" >nul 2>nul
if not errorlevel 1 goto abrir

echo.
echo  Instalando o complemento que le PDFs. So acontece uma vez.
echo.
%PY% -m pip install --disable-pip-version-check pypdf
if errorlevel 1 goto sem_leitor_pdf
goto abrir

:sem_leitor_pdf
echo.
echo  Nao consegui instalar o leitor de PDF. O programa abre mesmo assim:
echo  a leitura completa vai funcionar so com paginas da internet.
echo  Para tentar de novo depois, abra este atalho com a internet ligada.
echo.

:abrir
echo.
echo  Abrindo o Pesquisador Academico...
echo  Esta janela fecha sozinha em instantes e a pagina abre no navegador.
echo.
rem Conferencia rapida: se algo estiver quebrado, o erro aparece AQUI (sem janela ele sumiria).
%PY% pesquisador.py --verificar
if errorlevel 1 goto erro_verificar

rem "pyw" e "pythonw" sao o Python sem janela preta.
set "PYW="
if /i "%PY%"=="py" (
  where pyw >nul 2>nul
  if not errorlevel 1 set "PYW=pyw"
) else (
  where pythonw >nul 2>nul
  if not errorlevel 1 set "PYW=pythonw"
)
if not defined PYW goto abrir_com_janela

start "" %PYW% pesquisador.py --atalho
exit /b 0

:abrir_com_janela
rem Sem o Python sem janela neste computador: abre do jeito antigo, com a janela preta.
echo  (Neste computador o programa vai abrir com a janela preta. Deixe-a aberta.)
%PY% pesquisador.py --atalho
if errorlevel 1 pause
exit /b 0

:erro_verificar
echo.
echo  O programa nao conseguiu abrir. Tire um print desta janela e mostre para quem te ajuda.
echo.
pause
exit /b 1

:sem_arquivo
echo.
echo  Nao encontrei o arquivo pesquisador.py ao lado deste atalho.
echo  Se voce abriu de dentro do .zip, extraia primeiro:
echo  botao direito no .zip, depois "Extrair tudo...".
echo.
pause
exit /b 1

:sem_python
echo.
echo  Nao encontrei o Python neste computador.
echo  Instale pelo site python.org (veja PRIMEIRA INSTALACAO no LEIAME)
echo  e marque a opcao "Add python.exe to PATH". Depois tente de novo.
echo.
pause
exit /b 1

:erro_instalar
echo.
echo  Nao consegui instalar os complementos.
echo  Verifique a internet e tente de novo. Se continuar, tire um print desta janela.
echo.
pause
exit /b 1
