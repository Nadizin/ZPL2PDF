@echo off
cd /d "%~dp0"
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller
python assets\generate_icon.py
pyinstaller --clean -y ZPL2PDF.spec
echo.
echo Build finalizado. Veja a pasta "dist".
pause
