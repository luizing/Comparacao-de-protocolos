@echo off
rem Testes de carga (Locust) contra as 8 versoes. Antes, rode o rodar-tudo.bat.
rem Exemplo com opcoes: rodar-testes.bat --cargas 10,50 --duracao 20
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r testes-carga\requirements.txt
cd testes-carga
"..\.venv\Scripts\python.exe" executar.py %*
echo.
echo Resultados em testes-carga\resultados (graficos .png e resumo.md)
pause
