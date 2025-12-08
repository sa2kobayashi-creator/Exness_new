"""
EXNESS自動取引 - 設定ファイル
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# .envファイルを読み込む（プロジェクトルートから）
env_path = Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=env_path)

# EXNESS設定
EXNESS_CONFIG = {
    # 環境変数 EXNESS_LOGIN にアカウント番号を設定
    'login': int(os.getenv('EXNESS_LOGIN', '0')),

    # 環境変数 EXNESS_PASSWORD にパスワードを設定
    'password': os.getenv('EXNESS_PASSWORD', ''),

    # サーバー名（デモ: Exness-Demo, リアル: Exness-Real など）
    'server': os.getenv('EXNESS_SERVER', 'Exness-Demo'),

    # MetaTrader 5のインストールパス（空の場合は自動検出）
    'path': os.getenv('MT5_PATH', ''),

    # アカウントタイプ（'forex' または 'standard'）
    # Forexアカウント: シンボル名に 'm' サフィックスが付く場合がある（例: USDJPYm）
    # Standardアカウント: 通常のシンボル名（例: USDJPY）
    'account_type': os.getenv('EXNESS_ACCOUNT_TYPE', 'forex'),  # 'forex' または 'standard'

    # 取得する最大ローソク足本数
    'max_candles': int(os.getenv('EXNESS_MAX_CANDLES', '500')),

    # 資産名のマッピング（必要に応じて追記）
    'instrument_map': {
        'EURUSD': 'EURUSD',
        'GBPUSD': 'GBPUSD',
        'USDJPY': 'USDJPY',
        'AUDUSD': 'AUDUSD',
        'USDCHF': 'USDCHF',
        'USDCAD': 'USDCAD',
        'NZDUSD': 'NZDUSD',
        'BTCUSD': 'BTCUSD',
        'ETHUSD': 'ETHUSD',
    }
}

# 取引設定
TRADING_CONFIG = {
    # 取引通貨ペア
    'asset': 'EURUSD',  # 変更可能: EURUSD, GBPUSD, USDJPY, BTCUSD など
    
    # 取引時間（分）
    'trade_duration': 1,  # 1分、5分、15分など
    
    # 初期投資額（USD）
    'initial_investment': 10,
    
    # 口座残高（証拠金計算用）
    'account_balance': 1000,

    # ベースレバレッジ（EXNESS marginRateが取得できない場合に使用）
    'leverage': 30,

    # 最大投資額（USD）- Noneの場合は制限なし（利用可能な証拠金まで）
    'max_investment': None,
    
    # リスク管理
    'risk_management': {
        # 最大損失（USD）
        'max_loss_per_day': 50,
        
        # 最大損失率（%）
        'max_loss_percentage': 10,
        
        # ストップロス（%）
        'stop_loss_percentage': 2.0,
        
        # 利益確定（%）
        'take_profit_percentage': 3.0,
        
        # 連続損失後の一時停止
        'max_consecutive_losses': 10,
        # 連続損失後に取引再開を許可するまでのクールダウン（分）
        'loss_cooldown_minutes': 3,
    },
    
    # 予測設定
    'prediction': {
        # 予測期間（分）
        'prediction_minutes': 5.0,
        
        # 使用するテクニカル指標
        'indicators': ['SMA', 'RSI', 'MACD', 'BB'],
        
        # 移動平均期間
        'sma_periods': [5, 10, 20],
        
        # RSI期間
        'rsi_period': 14,
        
        # MACD設定
        'macd_fast': 12,
        'macd_slow': 26,
        'macd_signal': 9,
        
        # ボリンジャーバンド期間
        'bb_period': 20,
        'bb_std': 2,
    },
    
    # 取引ロジック
    'trading_logic': {
        # 最小信頼度スコア（0-1）
        'min_confidence': 0.6,
        
        # 取引間隔（秒）
        'trade_interval': 30,
        
        # 最大同時ポジション数
        'max_positions': 1,
    },

    # 価格データソース
    # 'exness'（EXNESS MT5 API経由）または 'simulation'（内蔵シミュレーター）
    'data_source': os.getenv('PRICE_DATA_SOURCE', 'exness'),

    # シミュレーションデータのボラティリティ倍率
    # 1.0 = 標準、2.0 = 2倍の変動、3.0 = 3倍の変動など
    # テスト用に大きな変動を見たい場合は 3.0 や 5.0 に設定
    'simulation_volatility': float(os.getenv('SIMULATION_VOLATILITY', '3.0')),

    # EXNESS専用設定
    'exness': EXNESS_CONFIG,
}

# ログ設定
LOG_CONFIG = {
    'level': 'INFO',
    'file': 'Exness_bot/logs/trading.log',
    'format': '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
}

# Selenium設定（ブラウザ自動化用）
SELENIUM_CONFIG = {
    'headless': False,  # Trueにするとブラウザを非表示
    'browser': 'chrome',  # 'chrome' または 'firefox'
    'implicit_wait': 10,
    'page_load_timeout': 30,
}

# EXNESSポータル
EXNESS_PORTAL_URL = 'https://www.exness.com'

