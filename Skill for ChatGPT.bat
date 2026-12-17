@echo off
rem Zips the forefront-estimate skill as it is on this PC (with this PC's prices) onto the Desktop,
rem ready to upload in ChatGPT: Skills > Create > Upload from your computer.
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py -3"
%PY% -m estimator pack-skill
echo.
echo Upload forefront-estimate.zip from your Desktop in ChatGPT (Skills, Create, Upload from your computer).
echo If ChatGPT already has the skill, delete the old one there first.
pause
