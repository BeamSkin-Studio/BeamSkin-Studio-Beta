@echo off
rem Makes fast64.dll again after a change to the C files. Needs Visual Studio with C++; VCDIR is its folder.
if "%VCDIR%"=="" set VCDIR=C:\Program Files\Microsoft Visual Studio\2022\Community
call "%VCDIR%\VC\Auxiliary\Build\vcvarsall.bat" x64 >nul
set OUT=%TEMP%\bss_fast
mkdir "%OUT%" 2>nul
cl /nologo /c /O2 /W3 /MT /Fo"%OUT%\cpu.obj" "%~dp0cpu.c" || exit /b 1
cl /nologo /c /O2 /W3 /MT /arch:AVX2 /fp:precise /Fo"%OUT%\fast.obj" "%~dp0fast.c" || exit /b 1
cl /nologo /c /O2 /W3 /MT /arch:AVX2 /fp:precise /Fo"%OUT%\effects.obj" "%~dp0effects.c" || exit /b 1
cl /nologo /c /O2 /W3 /MT /arch:AVX2 /fp:fast /Fo"%OUT%\wide.obj" "%~dp0wide.c" || exit /b 1
cl /nologo /c /O2 /W3 /MT /arch:AVX2 /fp:fast /Fo"%OUT%\blocks.obj" "%~dp0blocks.c" || exit /b 1
cl /nologo /c /O2 /W3 /MT /Fo"%OUT%\memory.obj" "%~dp0memory.c" || exit /b 1
link /nologo /DLL /OUT:"%~dp0fast64.dll" /IMPLIB:"%OUT%\fast.lib" "%OUT%\cpu.obj" "%OUT%\fast.obj" "%OUT%\effects.obj" "%OUT%\blocks.obj" "%OUT%\wide.obj" "%OUT%\memory.obj"
