@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cls
echo ========================================
echo GitHubプッシュ手順
echo ========================================
echo.

echo このスクリプトは、Personal Access Tokenを使用して
echo GitHubにプッシュする手順を案内します。
echo.

echo ステップ1: Personal Access Tokenを作成してください
echo.
echo 1. ブラウザで以下にアクセス:
echo    https://github.com/settings/tokens
echo.
echo 2. "Generate new token" → "Generate new token (classic)" をクリック
echo.
echo 3. 設定:
echo    - Note: Exness_new repository access
echo    - Expiration: 適切な期間を選択
echo    - Scopes: repo にチェック
echo.
echo 4. "Generate token" をクリック
echo.
echo 5. 表示されたトークンをコピー（一度しか表示されません！）
echo.

pause

echo.
echo ステップ2: トークンを入力してください
echo.
set /p TOKEN="Personal Access Tokenを入力: "

if "!TOKEN!"=="" (
    echo エラー: トークンが入力されていません
    pause
    exit /b 1
)

echo.
echo ステップ3: リモートURLを更新中...
git remote set-url origin https://sa2kobayashi-creator:!TOKEN!@github.com/sa2kobayashi-creator/Exness_new.git

if errorlevel 1 (
    echo エラー: リモートURLの更新に失敗しました
    pause
    exit /b 1
)

echo [OK] リモートURLを更新しました
echo.

echo ステップ4: GitHubにプッシュ中...
echo.
git push -u origin main

if errorlevel 1 (
    echo.
    echo エラー: プッシュに失敗しました
    echo トークンが正しいか、リポジトリが存在するか確認してください
) else (
    echo.
    echo ========================================
    echo [成功] GitHubにプッシュしました！
    echo ========================================
    echo.
    echo リポジトリURL:
    echo https://github.com/sa2kobayashi-creator/Exness_new
    echo.
)

echo.
pause

