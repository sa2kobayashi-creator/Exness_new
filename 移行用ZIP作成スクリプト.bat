@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cls
echo ========================================
echo プロジェクト移行用ZIPファイル作成
echo ========================================
echo.

cd /d %~dp0

echo 移行用ZIPファイルを作成します...
echo 除外されるファイル:
echo   - .venv\ (仮想環境)
echo   - __pycache__\ (Pythonキャッシュ)
echo   - *.pyc (コンパイル済みファイル)
echo   - Exness_bot\logs\ (ログファイル)
echo.

REM 一時ディレクトリを作成
set TEMP_DIR=%TEMP%\Exness_new_migration_temp
if exist "%TEMP_DIR%" (
    echo 既存の一時ディレクトリを削除中...
    rmdir /s /q "%TEMP_DIR%"
)
mkdir "%TEMP_DIR%"

echo ファイルをコピー中...

REM Exness_botフォルダをコピー（__pycache__を除く）
xcopy /E /I /Y "Exness_bot" "%TEMP_DIR%\Exness_bot" >nul
REM __pycache__を削除
if exist "%TEMP_DIR%\Exness_bot\__pycache__" (
    rmdir /s /q "%TEMP_DIR%\Exness_bot\__pycache__"
)
REM logsフォルダを削除（必要に応じてコメントアウト）
if exist "%TEMP_DIR%\Exness_bot\logs" (
    rmdir /s /q "%TEMP_DIR%\Exness_bot\logs"
)

REM その他のファイルをコピー
copy /Y "requirements.txt" "%TEMP_DIR%\" >nul
copy /Y "README.md" "%TEMP_DIR%\" >nul
copy /Y "*.bat" "%TEMP_DIR%\" >nul
copy /Y "*.md" "%TEMP_DIR%\" >nul
copy /Y "*.py" "%TEMP_DIR%\" >nul 2>nul

REM bot_state.jsonをコピーするか確認
if exist "Exness_bot\bot_state.json" (
    echo.
    echo bot_state.jsonが見つかりました。
    echo 取引履歴を含めて移行しますか？ (Y/N)
    choice /C YN /N /M "コピーしますか: "
    if errorlevel 2 goto SKIP_STATE
    if errorlevel 1 (
        copy /Y "Exness_bot\bot_state.json" "%TEMP_DIR%\Exness_bot\" >nul
        echo [OK] bot_state.jsonをコピーしました
    )
    :SKIP_STATE
)

echo.
echo ZIPファイルを作成中...

REM PowerShellでZIPファイルを作成
set ZIP_FILE=%~dp0Exness_new_migration_%date:~0,4%%date:~5,2%%date:~8,2%_%time:~0,2%%time:~3,2%%time:~6,2%.zip
set ZIP_FILE=%ZIP_FILE: =0%

powershell -Command "Compress-Archive -Path '%TEMP_DIR%\*' -DestinationPath '%ZIP_FILE%' -Force"

if exist "%ZIP_FILE%" (
    echo.
    echo ========================================
    echo [成功] ZIPファイルを作成しました
    echo ========================================
    echo.
    echo ファイル名: %ZIP_FILE%
    echo.
    
    REM ファイルサイズを表示
    for %%A in ("%ZIP_FILE%") do (
        set SIZE=%%~zA
        set /a SIZE_MB=!SIZE!/1024/1024
        echo ファイルサイズ: !SIZE_MB! MB
    )
    
    echo.
    echo 一時ディレクトリを削除中...
    rmdir /s /q "%TEMP_DIR%"
    
    echo.
    echo ========================================
    echo 移行手順:
    echo ========================================
    echo 1. ZIPファイルを移行先PCにコピー
    echo 2. ZIPファイルを展開
    echo 3. 移行先PCで「プロジェクト移行ガイド.md」を参照してセットアップ
    echo.
) else (
    echo.
    echo [エラー] ZIPファイルの作成に失敗しました
    echo.
)

echo.
pause

