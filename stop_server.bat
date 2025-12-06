@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cls
echo ========================================
echo EXNESS自動取引システム - サーバー停止
echo ========================================
echo.

REM ポート番号の設定（デフォルト: 8501）
set PORT=8501
if "%1" neq "" set PORT=%1

echo ポート %PORT% で動作しているサーバーを停止します...
echo.

REM ポートを使用しているプロセスを検索
netstat -ano | findstr :%PORT% | findstr LISTENING >nul
if errorlevel 1 (
    echo ポート %PORT% で動作しているサーバーは見つかりませんでした
    echo.
    goto CHECK_OTHER_PORTS
)

echo ポート %PORT% を使用しているプロセスを検索中...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :%PORT% ^| findstr LISTENING') do (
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

REM Streamlitプロセスを直接検索して終了
echo Streamlitプロセスを検索中...
tasklist | findstr /I "streamlit" >nul
if not errorlevel 1 (
    echo Streamlitプロセスが見つかりました
    taskkill /F /IM streamlit.exe >nul 2>&1
    if not errorlevel 1 (
        echo [OK] Streamlitプロセスを終了しました
    )
    echo.
)

REM Pythonプロセスでstreamlitを実行しているものを検索
echo Pythonプロセス（Streamlit実行中）を検索中...
for /f "tokens=2" %%a in ('tasklist /FI "IMAGENAME eq python.exe" /FO LIST ^| findstr "PID"') do (
    set PYTHON_PID=%%a
    wmic process where "ProcessId=!PYTHON_PID!" get CommandLine 2>nul | findstr /I "streamlit" >nul
    if not errorlevel 1 (
        echo [発見] Pythonプロセス !PYTHON_PID! (Streamlit実行中)
        taskkill /F /PID !PYTHON_PID! >nul 2>&1
        if not errorlevel 1 (
            echo [OK] Pythonプロセス !PYTHON_PID! を終了しました
        )
        echo.
    )
)

goto END

:CHECK_OTHER_PORTS
echo 他のポート（8502-8510）を確認します...
echo.
for /L %%p in (8502,1,8510) do (
    netstat -ano | findstr :%%p | findstr LISTENING >nul
    if not errorlevel 1 (
        echo ポート %%p で動作しているサーバーが見つかりました
        for /f "tokens=5" %%a in ('netstat -ano ^| findstr :%%p ^| findstr LISTENING') do (
            set PID=%%a
            echo プロセスID: !PID! を終了しますか？ (Y/N)
            choice /C YN /N /M "終了しますか: "
            if errorlevel 2 goto SKIP_PORT
            if errorlevel 1 (
                taskkill /F /PID !PID! >nul 2>&1
                if not errorlevel 1 (
                    echo [OK] ポート %%p のサーバーを停止しました
                )
            )
            :SKIP_PORT
            echo.
        )
    )
)

:END
echo ========================================
echo サーバー停止処理が完了しました
echo ========================================
echo.
echo 確認: ポート %PORT% の状態をチェック中...
netstat -ano | findstr :%PORT% | findstr LISTENING >nul
if errorlevel 1 (
    echo [OK] ポート %PORT% は現在使用されていません
) else (
    echo [警告] ポート %PORT% はまだ使用中です
    echo 管理者権限で実行するか、手動でプロセスを終了してください
)
echo.
pause

