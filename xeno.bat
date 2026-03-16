@echo off
setlocal
set "PYTHONPATH=C:\Users\dio\OneDrive\Desktop\@PROJECTS\TOOLS\Coding-CLI;%PYTHONPATH%"
python -m coding_cli.main %*
endlocal
