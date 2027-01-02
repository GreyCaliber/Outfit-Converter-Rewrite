@echo off
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
set "OPENBLAS_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
set "OMP_NUM_THREADS=1"
python -B "%~dp0drop_mods.py" %*
set "status=%ERRORLEVEL%"
if not defined DV_NO_PAUSE pause
exit /b %status%
