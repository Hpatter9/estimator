@echo off
rem Zips the forefront-estimate skill as it is on this PC (with this PC's prices) onto the Desktop,
rem ready to upload in Claude (Settings > Capabilities > Skills) and ChatGPT (Skills > Create > Upload from your computer).
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py -3"
rem The real Desktop (it can be inside OneDrive).
for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do set "DESK=%%D"
if not defined DESK set "DESK=%USERPROFILE%\Desktop"
%PY% -m estimator pack-skill --out "%DESK%\forefront-estimate.zip"
if errorlevel 1 (
  echo Something went wrong making the zip. The message above says what.
) else (
  explorer /select,"%DESK%\forefront-estimate.zip"
)
echo.
echo Upload forefront-estimate.zip from your Desktop in Claude (Settings, Capabilities, Skills, Upload skill)
echo and in ChatGPT (Skills, Create, Upload from your computer).
echo Delete the old forefront-estimate skill in each one first.
pause
