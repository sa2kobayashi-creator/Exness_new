@echo off
chcp 65001 >nul
echo .envファイルを作成中...
(
    echo # EXNESS認証情報
    echo # このファイルは自動生成されました
    echo.
    echo # EXNESSアカウント番号
    echo EXNESS_LOGIN=270533795
    echo.
    echo # EXNESSパスワード
    echo EXNESS_PASSWORD=UZ433byci2WQ/A+
    echo.
    echo # EXNESSサーバー名
    echo EXNESS_SERVER=Exness-MT5Trial17
    echo.
    echo # アカウントタイプ
    echo EXNESS_ACCOUNT_TYPE=forex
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
echo [OK] .envファイルが作成されました
pause

