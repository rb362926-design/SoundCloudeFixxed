@echo off
chcp 65001 >nul
title Синхронизация SoundCloud (@memember)
echo ============================================================
echo   Выгрузка ВСЕХ лайков и «Моей Волны» для @memember
echo ============================================================
echo.
python --version >nul 2>&1
if errorlevel 1 (
    echo [ОШИБКА] Python не найден! Установи Python 3.10+ с галочкой Add to PATH.
    pause
    exit /b
)
pip install -q requests
python sync_library.py memember
echo.
echo ============================================================
echo   Закинь index.html, manifest.json и library.json на GitHub!
echo ============================================================
pause
