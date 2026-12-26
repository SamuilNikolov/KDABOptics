@echo off
setlocal
cd /d "%~dp0"
if exist "Results\MLdeps" set "PYTHONPATH=%CD%\Results\MLdeps;%PYTHONPATH%"
set "OPENBLAS_NUM_THREADS=1"
set "OMP_NUM_THREADS=1"
python -B tower.py %*
if errorlevel 1 (
  echo Tower could not start. See docs\TOWER.md for setup.
  pause
  exit /b 1
)
