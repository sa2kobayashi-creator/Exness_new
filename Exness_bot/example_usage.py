"""
EXNESS自動取引 - 使用例
"""

import logging
from Exness_bot.config import TRADING_CONFIG, LOG_CONFIG
from Exness_bot.trading_bot import TradingBot

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

def example_basic_usage():
    """基本的な使用例"""
    print("=== 基本的な使用例 ===")
    
    # 設定を準備
    config = {
        'TRADING_CONFIG': TRADING_CONFIG,
        'LOG_CONFIG': LOG_CONFIG
    }
    
    # ボットを初期化
    bot = TradingBot(config)
    
    # ボットを開始（Ctrl+Cで停止）
    try:
        bot.start()
    except KeyboardInterrupt:
        print("\nボットを停止します...")
        bot.stop()


def example_custom_config():
    """カスタム設定の使用例"""
    print("=== カスタム設定の使用例 ===")
    
    # カスタム設定
    custom_config = {
        'TRADING_CONFIG': {
            'asset': 'BTCUSD',  # ビットコインを取引
            'trade_duration': 5,  # 5分取引
            'initial_investment': 20,  # 初期投資額 $20
            'max_investment': 200,
            'risk_management': {
                'max_loss_per_day': 100,
                'max_loss_percentage': 15,
                'stop_loss_percentage': 3,
                'take_profit_percentage': 5,
                'max_consecutive_losses': 5,
            },
            'prediction': {
                'prediction_minutes': 10.0,
                'indicators': ['SMA', 'RSI', 'MACD'],
                'sma_periods': [10, 20, 50],
                'rsi_period': 14,
            },
            'trading_logic': {
                'min_confidence': 0.7,  # より高い信頼度を要求
                'trade_interval': 120,  # 2分ごとにチェック
                'max_positions': 2,
            }
        },
        'LOG_CONFIG': LOG_CONFIG
    }
    
    # ボットを初期化
    bot = TradingBot(custom_config)
    
    # ボットを開始
    try:
        bot.start()
    except KeyboardInterrupt:
        print("\nボットを停止します...")
        bot.stop()


if __name__ == '__main__':
    # 使用例を選択
    print("使用例を選択してください:")
    print("1. 基本的な使用例")
    print("2. カスタム設定の使用例")
    
    choice = input("選択 (1 or 2): ")
    
    if choice == '1':
        example_basic_usage()
    elif choice == '2':
        example_custom_config()
    else:
        print("無効な選択です")

