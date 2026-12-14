@echo off
echo === Empaquetando fotoaPDF ===
echo.

if "%PYTHON%"=="" set PYTHON=python
set PYINSTALLER=%PYTHON% -m PyInstaller

cd /d "%~dp0"

:: Limpiar builds anteriores
if exist build  rmdir /s /q build
if exist dist   rmdir /s /q dist

:: Construir
%PYINSTALLER% --clean fotoaPDF.spec

echo.
if exist "dist\fotoaPDF\fotoaPDF.exe" (
    echo === Build exitoso! ===
    echo Ejecutable en: dist\fotoaPDF\fotoaPDF.exe
    echo.
    echo Creando acceso directo en el Escritorio...
    %PYTHON% create_shortcut.py
) else (
    echo === ERROR: no se encontro el ejecutable ===
)

pause
