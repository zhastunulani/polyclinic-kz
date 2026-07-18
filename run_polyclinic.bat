@echo off
chcp 65001 > nul
cd /d "%~dp0"

echo [1/2] polyclinic_db базасын тексеру және жаңарту...
sqlcmd -S ".\SQLEXPRESS" -E -C -b -f 65001 -i "%~dp0sql\01_upgrade_polyclinic_db.sql"
if errorlevel 1 (
  echo SQL миграциясында қате шықты. Терезені жаппай, хабарламаны тексеріңіз.
  pause
  exit /b 1
)

echo [2/2] Поликлиника веб-сервері іске қосылды.
echo Браузер адресі: http://127.0.0.1:5050
start "" "http://127.0.0.1:5050"
python -m flask --app app run --host 127.0.0.1 --port 5050 --no-debugger --no-reload

pause
