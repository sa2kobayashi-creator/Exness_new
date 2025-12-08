@echo off
chcp 65001 >nul
cls
echo ========================================
echo EXNESS認証情報設定スクリプト
echo ========================================
echo.

cd /d %~dp0

REM .envファイルが既に存在するか確認
if exist ".env" (
    echo 警告: .envファイルが既に存在します
    echo.
    choice /C YN /M "上書きしますか？ (Y/N)"
    if errorlevel 2 goto END
    if errorlevel 1 goto CREATE_ENV
) else (
    goto CREATE_ENV
)

:CREATE_ENV
echo.
echo EXNESSの認証情報を入力してください
echo.
set /p EXNESS_LOGIN="アカウント番号: "
set /p EXNESS_PASSWORD="パスワード: "
set /p EXNESS_SERVER="サーバー名 (Exness-Demo/Exness-Real) [Exness-Demo]: "
if "%EXNESS_SERVER%"=="" set EXNESS_SERVER=Exness-Demo

set /p EXNESS_ACCOUNT_TYPE="アカウントタイプ (forex/standard) [forex]: "
if "%EXNESS_ACCOUNT_TYPE%"=="" set EXNESS_ACCOUNT_TYPE=forex

echo.
echo .envファイルを作成中...
(
    echo # EXNESS認証情報
    echo # このファイルは自動生成されました
    echo.
    echo # EXNESSアカウント番号
    echo EXNESS_LOGIN=%EXNESS_LOGIN%
    echo.
    echo # EXNESSパスワード
    echo EXNESS_PASSWORD=%EXNESS_PASSWORD%
    echo.
    echo # EXNESSサーバー名
    echo EXNESS_SERVER=%EXNESS_SERVER%
    echo.
    echo # アカウントタイプ
    echo EXNESS_ACCOUNT_TYPE=%EXNESS_ACCOUNT_TYPE%
    echo.
    echo # MetaTrader 5のインストールパス（オプション）
    echo # MT5_PATH=
    echo.
    echo # 取得する最大ローソク足本数（オプション）
    echo # EXNESS_MAX_CANDLES=500
    echo.
    echo # 価格データソース
    echo # PRICE_DATA_SOURCE=exness
    echo.
    echo # シミュレーションデータのボラティリティ倍率（オプション）
    echo # SIMULATION_VOLATILITY=3.0
) > .env

echo.
echo [OK] .envファイルが作成されました
echo.
echo 注意: .envファイルには機密情報が含まれています
echo このファイルをGitにコミットしないでください
echo.

:END
pause

