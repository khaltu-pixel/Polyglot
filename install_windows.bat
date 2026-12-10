@echo off
cd /d "%~dp0"
py -3.11 -m venv .venv311 || goto fail
.venv311\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt || goto fail
.venv311\Scripts\python.exe -u setup_model.py || goto fail
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\POLYGLOT.lnk');$s.TargetPath='%~dp0launch_windows.bat';$s.WorkingDirectory='%~dp0';$s.Save()" || goto fail
echo Installation terminee.
pause
exit /b 0
:fail
echo Installation interrompue. Python 3.11 requis. Relancez pour reprendre.
pause
exit /b 1
