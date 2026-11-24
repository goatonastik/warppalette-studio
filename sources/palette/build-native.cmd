@echo off
setlocal
if not defined VSCMD_ARG_TGT_ARCH (
  for /f "usebackq delims=" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do call "%%i\VC\Auxiliary\Build\vcvars64.bat"
)
if /i not "%VSCMD_ARG_TGT_ARCH%"=="x64" exit /b 1
if not exist build mkdir build
cl /nologo /O2 /LD /MT /W4 /Fo:build\diffuse.obj native\diffuse.c /link /OUT:native\diffuse.dll /IMPLIB:build\diffuse.lib
if errorlevel 1 exit /b 1
cl /nologo /O2 /LD /MT /W4 /EHsc /Fo:build\gpu.obj native\gpu.cpp /link /OUT:native\gpu.dll /IMPLIB:build\gpu.lib d3d11.lib dxgi.lib d3dcompiler.lib
