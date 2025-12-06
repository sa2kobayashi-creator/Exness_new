"""
EXNESS自動取引 - メイン実行スクリプト
"""

import os
import sys
import logging
from pathlib import Path
from datetime import datetime

# プロジェクトルートをパスに追加
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from Exness_bot.config import LOG_CONFIG, TRADING_CONFIG
from Exness_bot.trading_bot import TradingBot


def setup_logging():
    """ログ設定を初期化"""
    log_dir = Path(__file__).parent / 'logs'
    log_dir.mkdir(exist_ok=True)
    
    log_file = log_dir / f"trading_{datetime.now().strftime('%Y%m%d')}.log"
    
    logging.basicConfig(
        level=getattr(logging, LOG_CONFIG.get('level', 'INFO')),
        format=LOG_CONFIG.get('format', '%(asctime)s - %(name)s - %(levelname)s - %(message)s'),
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )


def main():
    """メイン関数"""
    print("=" * 60)
    print("EXNESS自動取引")
    print("=" * 60)
    print()
    print("⚠️  警告:")
    print("- このボットは自動取引を行います")
    print("- 損失のリスクがあります")
    print("- 十分なテストを行ってから実資金で使用してください")
    print("- デモ口座接続にはEXNESSアカウント情報が必要です")
    print()
    
    response = input("続行しますか？ (yes/no): ")
    if response.lower() not in ['yes', 'y']:
        print("終了します")
        return
    
    # ログ設定
    setup_logging()
    logger = logging.getLogger(__name__)
    
    # 設定を準備
    config = {
        'TRADING_CONFIG': TRADING_CONFIG,
        'LOG_CONFIG': LOG_CONFIG
    }
    
    # ボットを初期化
    bot = TradingBot(config)
    
    try:
        # ボットを開始
        bot.start()
    except KeyboardInterrupt:
        logger.info("ユーザーによる停止")
    except Exception as e:
        logger.error(f"エラーが発生しました: {e}", exc_info=True)
    finally:
        bot.stop()
        logger.info("ボットを終了しました")


if __name__ == '__main__':
    main()

