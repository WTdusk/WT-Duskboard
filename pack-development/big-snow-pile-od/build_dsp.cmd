@echo off
setlocal
cd /d "%~dp0"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
if not exist "..\..\build\palisades-cal" mkdir "..\..\build\palisades-cal"
if not exist "runtime\windows-x64" mkdir "runtime\windows-x64"
cl /nologo /std:c++17 /O2 /MT /EHsc /DNDEBUG /LD PalisadesDSP.cpp /Fo"..\..\build\palisades-cal\PalisadesDSP.obj" /link /Brepro /MACHINE:X64 /OUT:runtime\windows-x64\PalisadesDSP.dll /IMPLIB:..\..\build\palisades-cal\PalisadesDSP.lib
exit /b %errorlevel%

