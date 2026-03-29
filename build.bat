@echo off
echo Building MC Image Builder...
py -3.12 -m PyInstaller --onefile --windowed --name "MCImageBuilder" ^
  --hidden-import amulet_core ^
  --hidden-import amulet ^
  --hidden-import customtkinter ^
  --collect-all customtkinter ^
  --collect-all amulet_core ^
  --collect-all amulet ^
  main.py
echo Done! Your EXE is in the dist/ folder
pause
