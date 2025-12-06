@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cls
echo ========================================
echo 最小限サーバー起動（画面表示のみ）
echo ========================================
echo.

cd /d %~dp0

REM 仮想環境をアクティブ化
call .venv\Scripts\activate.bat

echo 最小限のサーバーを起動します...
echo ブラウザは自動的に開きます
echo.
echo サーバーを停止するには Ctrl+C を押してください
echo ========================================
echo.

REM ポート8506が使用中かチェック
netstat -ano | findstr :8506 | findstr LISTENING >nul
if not errorlevel 1 (
    echo 警告: ポート8506は既に使用中です！
    echo 既存のサーバーを停止しますか？ (Y/N)
    choice /C YN /N /M "停止しますか: "
    if errorlevel 2 (
        echo キャンセルしました
        pause
        exit /b 1
    )
    if errorlevel 1 (
        echo 既存のサーバーを停止中...
        for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8506 ^| findstr LISTENING') do (
            taskkill /F /PID %%a >nul 2>&1
            echo [OK] プロセス %%a を停止しました
        )
        timeout /t 2 /nobreak >nul
    )
)

REM サーバーをフォアグラウンドで起動（Ctrl+Cで停止可能）
.venv\Scripts\python.exe -m streamlit run Exness_bot\server_basic.py --server.port 8506

pause

