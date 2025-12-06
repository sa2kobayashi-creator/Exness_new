@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cls
echo ========================================
echo サーバーデバッグモード起動
echo ========================================
echo.

cd /d %~dp0

REM 仮想環境をアクティブ化
call .venv\Scripts\activate.bat

echo サーバーを起動します（詳細ログ表示）...
echo.
echo 注意: このウィンドウでエラーメッセージを確認できます
echo サーバーを停止するには Ctrl+C を押してください
echo.
echo ========================================
echo.

REM サーバーを起動（詳細ログ付き）
.venv\Scripts\python.exe -m streamlit run Exness_bot\server.py --server.port 8501 --server.headless true --logger.level=debug 2>&1

pause

