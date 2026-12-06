@echo off
setlocal EnableExtensions DisableDelayedExpansion
if "%~1"=="" goto usage
if not exist "%~1\qnxsdp-env.bat" goto missing_sdp
call "%~1\qnxsdp-env.bat"
if errorlevel 1 exit /b 2
where qcc >nul 2>&1
if errorlevel 1 goto missing_compiler
pushd "%~dp0"
if errorlevel 1 exit /b 2
set "build_file=ecu-probe-%RANDOM%-%RANDOM%.elf"
if exist "%build_file%" goto collision
qcc -Vgcc_ntox86_64 -std=c11 -O2 -D_QNX_SOURCE -Wall -Wextra -o "%build_file%" "qnx\ecu_probe.c" "qnx\diag_routes.c" -lslog2
if errorlevel 1 goto build_error
if not exist "%build_file%" goto build_error
move /y "%build_file%" "ecu-probe" >nul
if errorlevel 1 goto build_error
echo Built the x86-64 QNX executable: "%CD%\ecu-probe"
popd
exit /b 0
:usage
echo Usage: build-windows.cmd "C:\path\to\your\qnx800"
exit /b 2
:missing_sdp
echo Could not find qnxsdp-env.bat in the installation directory you provided. 1>&2
exit /b 2
:missing_compiler
echo The QNX environment did not provide qcc. Check the SDP installation in QNX Software Center. 1>&2
exit /b 2
:collision
echo Temporary output already exists. Run the command again. 1>&2
popd
exit /b 2
:build_error
if exist "%build_file%" del /q "%build_file%"
echo The QNX probe build did not complete. Check the compiler output above. 1>&2
popd
exit /b 1
