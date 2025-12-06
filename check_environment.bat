@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cls
echo ========================================
echo 環境チェックツール
echo ========================================
echo.

cd /d %~dp0
echo 作業ディレクトリ: %CD%
echo.

set ERROR_COUNT=0

echo [1/10] Pythonのチェック...
python --version >nul 2>&1
if errorlevel 1 (
    echo   ❌ Pythonがインストールされていません
    set /a ERROR_COUNT+=1
) else (
    for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i
    echo   ✅ Python !PYTHON_VERSION! がインストールされています
)
echo.

echo [2/10] 仮想環境のチェック...
if exist ".venv\Scripts\activate.bat" (
    echo   ✅ 仮想環境が見つかりました
    call .venv\Scripts\activate.bat >nul 2>&1
    if errorlevel 1 (
        echo   ❌ 仮想環境のアクティブ化に失敗しました
        set /a ERROR_COUNT+=1
    ) else (
        echo   ✅ 仮想環境をアクティブ化できました
    )
) else (
    echo   ⚠️  仮想環境が見つかりません（作成が必要です）
    echo   python -m venv .venv を実行してください
)
echo.

echo [3/10] Streamlitのチェック...
python -m streamlit --version >nul 2>&1
if errorlevel 1 (
    echo   ❌ Streamlitがインストールされていません
    set /a ERROR_COUNT+=1
) else (
    for /f "tokens=2" %%i in ('python -m streamlit --version 2^>^&1') do set STREAMLIT_VERSION=%%i
    echo   ✅ Streamlit !STREAMLIT_VERSION! がインストールされています
)
echo.

echo [4/10] pandasのチェック...
python -c "import pandas; print(pandas.__version__)" >nul 2>&1
if errorlevel 1 (
    echo   ❌ pandasがインストールされていません
    set /a ERROR_COUNT+=1
) else (
    for /f %%i in ('python -c "import pandas; print(pandas.__version__)" 2^>^&1') do set PANDAS_VERSION=%%i
    echo   ✅ pandas !PANDAS_VERSION! がインストールされています
)
echo.

echo [5/10] numpyのチェック...
python -c "import numpy; print(numpy.__version__)" >nul 2>&1
if errorlevel 1 (
    echo   ❌ numpyがインストールされていません
    set /a ERROR_COUNT+=1
) else (
    for /f %%i in ('python -c "import numpy; print(numpy.__version__)" 2^>^&1') do set NUMPY_VERSION=%%i
    echo   ✅ numpy !NUMPY_VERSION! がインストールされています
)
echo.

echo [6/10] plotlyのチェック...
python -c "import plotly; print(plotly.__version__)" >nul 2>&1
if errorlevel 1 (
    echo   ❌ plotlyがインストールされていません
    set /a ERROR_COUNT+=1
) else (
    for /f %%i in ('python -c "import plotly; print(plotly.__version__)" 2^>^&1') do set PLOTLY_VERSION=%%i
    echo   ✅ plotly !PLOTLY_VERSION! がインストールされています
)
echo.

echo [7/10] MetaTrader5のチェック...
python -c "import MetaTrader5; print('OK')" >nul 2>&1
if errorlevel 1 (
    echo   ⚠️  MetaTrader5がインストールされていません（EXNESS接続に必要ですが、シミュレーションモードでは不要）
) else (
    echo   ✅ MetaTrader5がインストールされています
)
echo.

echo [8/10] プロジェクトファイルのチェック...
if not exist "Exness_bot\server.py" (
    echo   ❌ Exness_bot\server.py が見つかりません
    set /a ERROR_COUNT+=1
) else (
    echo   ✅ Exness_bot\server.py が見つかりました
)

if not exist "Exness_bot\config.py" (
    echo   ❌ Exness_bot\config.py が見つかりません
    set /a ERROR_COUNT+=1
) else (
    echo   ✅ Exness_bot\config.py が見つかりました
)

if not exist "Exness_bot\trading_bot.py" (
    echo   ❌ Exness_bot\trading_bot.py が見つかりません
    set /a ERROR_COUNT+=1
) else (
    echo   ✅ Exness_bot\trading_bot.py が見つかりました
)

if not exist "requirements.txt" (
    echo   ❌ requirements.txt が見つかりません
    set /a ERROR_COUNT+=1
) else (
    echo   ✅ requirements.txt が見つかりました
)
echo.

echo [9/10] ポート8501の使用状況チェック...
netstat -ano | findstr :8501 | findstr LISTENING >nul
if errorlevel 1 (
    echo   ✅ ポート8501は使用可能です
) else (
    echo   ⚠️  ポート8501は既に使用中です（別のサーバーが起動している可能性があります）
)
echo.

echo [10/10] Pythonモジュールのインポートテスト...
python -c "import sys; sys.path.insert(0, '.'); from Exness_bot.config import TRADING_CONFIG; print('OK')" >nul 2>&1
if errorlevel 1 (
    echo   ❌ プロジェクトモジュールのインポートに失敗しました
    set /a ERROR_COUNT+=1
) else (
    echo   ✅ プロジェクトモジュールのインポートが成功しました
)
echo.

echo ========================================
echo チェック結果サマリー
echo ========================================
if !ERROR_COUNT! EQU 0 (
    echo.
    echo ✅ すべてのチェックが成功しました！
    echo.
    echo 次のステップ:
    echo   1. 仮想環境がない場合: python -m venv .venv
    echo   2. 依存関係のインストール: pip install -r requirements.txt
    echo   3. サーバーの起動: run_server.bat
    echo.
) else (
    echo.
    echo ❌ エラーが !ERROR_COUNT! 件見つかりました
    echo.
    echo 対処方法:
    echo   1. 仮想環境の作成: python -m venv .venv
    echo   2. 依存関係のインストール: pip install -r requirements.txt
    echo   3. エラーメッセージを確認して対応してください
    echo.
)
echo ========================================
echo.
pause


