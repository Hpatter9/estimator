@echo off
rem Lets Google Antigravity use the forefront-estimate skill from this folder.
rem It links (not copies) the skill into Antigravity's skill folders, so every skill update
rem Keystone pulls in reaches Antigravity too. Safe to run again.
setlocal
cd /d "%~dp0"
set "SRC=%~dp0skill\forefront-estimate"
if not exist "%SRC%\SKILL.md" (
  echo Can't find the skill at %SRC%
  pause
  exit /b 1
)
rem Antigravity's docs name more than one place for skills you can use in every project; link it into each.
for %%D in ("%USERPROFILE%\.gemini\antigravity\skills" "%USERPROFILE%\.gemini\config\skills") do (
  if not exist "%%~D" mkdir "%%~D"
  if exist "%%~D\forefront-estimate" rmdir "%%~D\forefront-estimate" 2>nul
  if exist "%%~D\forefront-estimate" (
    echo %%~D\forefront-estimate is a real folder, not a link: left alone. Delete it and run this again.
  ) else (
    mklink /J "%%~D\forefront-estimate" "%SRC%" >nul && echo Linked: %%~D\forefront-estimate
  )
)
echo.
echo Done. In Antigravity, open the folder G:\My Drive\Keystone\Jobs and ask for an estimate,
echo or type /forefront-estimate. Restart Antigravity if it was already open.
pause
