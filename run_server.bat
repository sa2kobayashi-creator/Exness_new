@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cls
echo ========================================
echo EXNESS自動取引システム - サーバー起動
echo ========================================
echo.

cd /d %~dp0
echo 作業ディレクトリ: %CD%
echo.

REM 仮想環境の確認
if not exist ".venv\Scripts\activate.bat" (
    echo エラー: 仮想環境が見つかりません
    echo 次のコマンドで仮想環境を作成してください: python -m venv .venv
    pause
    exit /b 1
)

REM 仮想環境をアクティブ化
echo 仮想環境をアクティブ化中...
call .venv\Scripts\activate.bat
if errorlevel 1 (
    echo エラー: 仮想環境のアクティブ化に失敗しました
    pause
    exit /b 1
)
echo OK: 仮想環境がアクティブ化されました
echo.

REM サーバーファイルの確認
if not exist "Exness_bot\server.py" (
    echo エラー: Exness_bot\server.py が見つかりません
    pause
    exit /b 1
)
echo OK: Exness_bot\server.py が見つかりました
echo.

REM ポート番号の設定（デフォルト: 8501）
set PORT=8501
if "%1" neq "" set PORT=%1

echo サーバーをポート %PORT% で起動します...
echo.

REM ポートが使用中かチェック
netstat -ano | findstr :%PORT% | findstr LISTENING >nul
if not errorlevel 1 (
    echo 警告: ポート %PORT% は既に使用中です！
    echo.
    echo オプション:
    echo   1. 既存のサーバーを停止してください
    echo   2. 別のポートを使用: run_server.bat 8502
    echo.
    timeout /t 3 /nobreak >nul
)

REM PythonとStreamlitの確認
python --version >nul 2>&1
if errorlevel 1 (
    echo エラー: Pythonが見つかりません
    pause
    exit /b 1
)

python -m streamlit --version >nul 2>&1
if errorlevel 1 (
    echo エラー: Streamlitがインストールされていません
    echo pip install streamlit を実行してください
    pause
    exit /b 1
)

echo ========================================
echo サーバーを起動中...
echo ========================================
echo.
echo サーバーログは別ウィンドウに表示されます
echo ブラウザは自動的に開きます
echo.
echo サーバーを停止するには、サーバーウィンドウを閉じるか Ctrl+C を押してください
echo ========================================
echo.

REM サーバーを別ウィンドウで起動（ログを表示）
REM --logger.level=error オプションでScriptRunContext警告を抑制
start "EXNESS Bot Server - Port %PORT%" cmd /k "cd /d %CD% && .venv\Scripts\python.exe -m streamlit run Exness_bot\server.py --server.port %PORT% --server.headless true --server.runOnSave false --logger.level=error"

REM サーバーが起動するまで待機
echo サーバーの起動を待機中（最大5分）...
echo.

set MAX_WAIT=300
set TOTAL_WAIT=0
set PORT_CHECKED=0

:WAIT_LOOP
if !PORT_CHECKED! EQU 0 (
    netstat -ano | findstr :%PORT% | findstr LISTENING >nul
    if errorlevel 1 (
        set /a REMAINING=%MAX_WAIT%-!TOTAL_WAIT!
        if !REMAINING! LSS 0 set REMAINING=0
        echo 待機中... [!TOTAL_WAIT!秒 / 最大%MAX_WAIT%秒 - 残り!REMAINING!秒]
        timeout /t 3 /nobreak >nul
        set /a TOTAL_WAIT+=3
        if !TOTAL_WAIT! GEQ %MAX_WAIT% (
            echo.
            echo 警告: ポート待機がタイムアウトしました
            echo サーバーウィンドウを確認してください
            echo.
            goto OPEN_BROWSER
        )
        goto WAIT_LOOP
    )
    
    echo.
    echo [OK] ポート %PORT% がリッスン中です
    echo Streamlitの初期化を待機中（10-60秒程度）...
    set PORT_CHECKED=1
    timeout /t 15 /nobreak >nul
    set /a TOTAL_WAIT+=15
    echo.
    echo ブラウザを開きます...
    echo.
    goto OPEN_BROWSER
)

:OPEN_BROWSER
echo ========================================
echo サーバーは起動しています
echo ========================================
echo.
echo HTTPサーバーの応答を確認中（最大60秒）...
set HTTP_READY=0
set HTTP_WAIT=0
:HTTP_CHECK_LOOP
powershell -Command "try { $response = Invoke-WebRequest -Uri 'http://localhost:%PORT%' -TimeoutSec 2 -UseBasicParsing -ErrorAction Stop; exit 0 } catch { exit 1 }" >nul 2>&1
if not errorlevel 1 (
    set HTTP_READY=1
    echo [OK] HTTPサーバーが応答しています
    echo.
    goto BROWSER_OPEN
)
set /a HTTP_WAIT+=3
if !HTTP_WAIT! GEQ 60 (
    echo 警告: HTTP応答の確認がタイムアウトしました
    echo サーバーウィンドウを確認してください
    echo ブラウザは手動で開いてください: http://localhost:%PORT%
    echo.
    goto END
)
echo 待機中... [!HTTP_WAIT!秒 / 最大60秒]
timeout /t 3 /nobreak >nul
goto HTTP_CHECK_LOOP

:BROWSER_OPEN
echo ブラウザを開きます: http://localhost:%PORT%
echo.
timeout /t 2 /nobreak >nul
REM ブラウザは1回だけ開く
start http://localhost:%PORT%

echo.
echo ブラウザが開きました: http://localhost:%PORT%
echo.
echo このウィンドウは5秒後に閉じます...
echo サーバーを停止するには、サーバーウィンドウで Ctrl+C を押してください
echo.
timeout /t 5 /nobreak >nul

:END

