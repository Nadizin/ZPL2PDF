@echo off
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller
pyinstaller --onefile --noconsole --name ZPL2PDF main.py
echo.
echo Build finalizado. Veja a pasta "dist".
pause
