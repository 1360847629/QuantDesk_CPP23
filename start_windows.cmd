@echo off
cd /d "%~dp0"
if exist "build\engine.exe" if exist "runtime\python.exe" goto portable
if exist "%SystemDrive%\msys64\ucrt64\bin\g++.exe" set "PATH=%SystemDrive%\msys64\ucrt64\bin;%PATH%"
where g++ >nul 2>nul
if errorlevel 1 (
 echo A C++23 compiler is required. Install g++ and add it to PATH first.
 pause
 exit /b 1
)
if not exist build mkdir build
g++ -O3 -std=c++23 -Wall -Wextra src\engine.cpp -o build\engine.exe
if errorlevel 1 (
 pause
 exit /b 1
)
where py >nul 2>nul
if not errorlevel 1 (
 py -3 scripts\generate.py
 if errorlevel 1 goto failed
 echo Open http://127.0.0.1:8765 in your browser after the server starts.
 py -3 server.py
) else (
 python scripts\generate.py
 if errorlevel 1 goto failed
 echo Open http://127.0.0.1:8765 in your browser after the server starts.
 python server.py
)
pause
exit /b
:failed
 echo Python 3.10 or later is required. Check the README.
 pause
 exit /b 1
exit /b
:portable
runtime\python.exe server.py --open
if errorlevel 1 pause
