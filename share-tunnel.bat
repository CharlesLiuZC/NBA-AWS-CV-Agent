@echo off
rem SHARE-TUNNEL — keep a public tunnelmole URL alive for the 3D site
rem Usage: double-click, or:  cmd /c share-tunnel.bat
rem Each (re)connection prints a NEW public URL; the local site must be running:
rem   python -m http.server 8137 --bind 127.0.0.1 --directory "%~dp0aws\web"
:loop
call tmole 8137
echo [share-tunnel] tunnel exited, restarting in 3s...
ping -n 4 127.0.0.1 >nul
goto loop
