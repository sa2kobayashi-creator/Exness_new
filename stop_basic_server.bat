@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cls
echo ========================================
echo 基本サーバー停止（ポート8506）
echo ========================================
echo.

cd /d %~dp0

echo ポート8506で動作しているサーバーを停止します...
echo.

REM ポートを使用しているプロセスを検索
netstat -ano | findstr :8506 | findstr LISTENING >nul
if errorlevel 1 (
    echo ポート8506で動作しているサーバーは見つかりませんでした
    echo.
    pause
    exit /b 0
)

echo ポート8506を使用しているプロセスを検索中...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8506 ^| findstr LISTENING') do (
    set PID=%%a
    echo.
    echo [発見] プロセスID: !PID!
    echo プロセスを終了します...
    taskkill /F /PID !PID! >nul 2>&1
    if errorlevel 1 (
        echo 警告: プロセス !PID! の終了に失敗しました（管理者権限が必要な可能性があります）
    ) else (
        echo [OK] プロセス !PID! を終了しました
    )
    echo.
)

REM Pythonプロセスでstreamlitを実行しているものを検索
echo Pythonプロセス（Streamlit実行中）を検索中...
for /f "tokens=2" %%a in ('tasklist /FI "IMAGENAME eq python.exe" /FO LIST 2^>nul ^| findstr "PID"') do (
    set PYTHON_PID=%%a
    wmic process where "ProcessId=!PYTHON_PID!" get CommandLine 2>nul | findstr /I "streamlit.*8506" >nul
    if not errorlevel 1 (
        echo [発見] Pythonプロセス !PYTHON_PID! (Streamlit実行中 - ポート8506)
        taskkill /F /PID !PYTHON_PID! >nul 2>&1
        if not errorlevel 1 (
            echo [OK] Pythonプロセス !PYTHON_PID! を終了しました
        )
        echo.
    )
)

echo ========================================
echo サーバー停止処理が完了しました
echo ========================================
echo.
echo 確認: ポート8506の状態をチェック中...
netstat -ano | findstr :8506 | findstr LISTENING >nul
if errorlevel 1 (
    echo [OK] ポート8506は現在使用されていません
) else (
    echo [警告] ポート8506はまだ使用中です
    echo 管理者権限で実行するか、手動でプロセスを終了してください
)
echo.
pause

