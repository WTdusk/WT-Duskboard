@echo off
setlocal
cd /d "%~dp0"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
if not exist "..\..\build\noise-gate-dsp" mkdir "..\..\build\noise-gate-dsp"
if not exist "runtime\windows-x64" mkdir "runtime\windows-x64"
cl /nologo /std:c++17 /utf-8 /O2 /MT /EHsc /DNDEBUG /W4 /LD NoiseGateDSP.cpp /Fo"..\..\build\noise-gate-dsp\NoiseGateDSP.obj" /link /Brepro /MACHINE:X64 /OUT:runtime\windows-x64\NoiseGateDSP.dll /IMPLIB:..\..\build\noise-gate-dsp\NoiseGateDSP.lib
exit /b %errorlevel%
