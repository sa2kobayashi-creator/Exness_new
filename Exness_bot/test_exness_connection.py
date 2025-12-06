"""
EXNESS接続テストスクリプト

EXNESS MT5 APIへの接続状態を確認するためのテストツール
"""

import os
import sys
from pathlib import Path

# プロジェクトルートをパスに追加
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from Exness_bot.exness_connector import (
    EXNESSConnector,
    EXNESSConfigurationError,
    EXNESSConnectionError,
)
from Exness_bot.config import EXNESS_CONFIG

def test_connection():
    """EXNESS接続をテスト"""
    print("=" * 60)
    print("EXNESS接続テスト")
    print("=" * 60)
    print()
    
    # 設定を確認
    config = {
        'login': int(os.getenv('EXNESS_LOGIN', EXNESS_CONFIG.get('login', 0))),
        'password': os.getenv('EXNESS_PASSWORD', EXNESS_CONFIG.get('password', '')),
        'server': os.getenv('EXNESS_SERVER', EXNESS_CONFIG.get('server', 'Exness-Demo')),
        'path': os.getenv('MT5_PATH', EXNESS_CONFIG.get('path', '')),
    }
    
    print("接続設定:")
    print(f"  アカウント番号: {config['login']}")
    print(f"  パスワード: {'*' * len(config['password']) if config['password'] else '(未設定)'}")
    print(f"  サーバー: {config['server']}")
    print(f"  MT5パス: {config['path'] or '(自動検出)'}")
    print()
    
    # 設定チェック
    if not config['login'] or not config['password']:
        print("❌ エラー: アカウント番号またはパスワードが設定されていません")
        print()
        print("環境変数を設定してください:")
        print("  setx EXNESS_LOGIN \"12345678\"")
        print("  setx EXNESS_PASSWORD \"your_password\"")
        print("  setx EXNESS_SERVER \"Exness-Demo\"")
        return False
    
    try:
        # コネクターを作成
        connector = EXNESSConnector(config)
        
        # 設定確認
        if not connector.is_configured:
            print("❌ エラー: MetaTrader5ライブラリがインストールされていません")
            print("  pip install MetaTrader5 を実行してください")
            return False
        
        print("✓ 設定は正常です")
        print()
        
        # 接続テスト
        print("接続を試行中...")
        try:
            connector._ensure_connection()
            print("✓ EXNESS MT5への接続に成功しました")
            print()
            
            # 価格データ取得テスト
            print("価格データ取得をテスト中...")
            test_asset = "EURUSD"
            price_data = connector.get_price_data(test_asset, minutes=60, frequency_seconds=60)
            
            if price_data is not None and not price_data.empty:
                print(f"✓ {test_asset} の価格データを取得しました")
                print(f"  取得件数: {len(price_data)} 本")
                print(f"  最新価格: {price_data['close'].iloc[-1]:.5f}")
                print(f"  期間: {price_data['timestamp'].iloc[0]} ～ {price_data['timestamp'].iloc[-1]}")
            else:
                print(f"⚠ {test_asset} の価格データが取得できませんでした")
            
            print()
            
            # 銘柄情報取得テスト
            print("銘柄情報取得をテスト中...")
            details = connector.get_instrument_details(test_asset)
            
            if details:
                print(f"✓ {test_asset} の銘柄情報を取得しました")
                print(f"  レバレッジ: {details.get('leverage', 'N/A')}x")
                print(f"  証拠金率: {details.get('margin_rate', 'N/A'):.4f}")
                print(f"  スプレッド: {details.get('spread', 'N/A')}")
            else:
                print(f"⚠ {test_asset} の銘柄情報が取得できませんでした")
            
            print()
            
            # 現在価格取得テスト
            print("現在価格取得をテスト中...")
            current_price = connector.get_current_price(test_asset)
            
            if current_price:
                print(f"✓ {test_asset} の現在価格: {current_price:.5f}")
            else:
                print(f"⚠ {test_asset} の現在価格が取得できませんでした")
            
            print()
            print("=" * 60)
            print("✓ すべてのテストが成功しました")
            print("=" * 60)
            
            # 切断
            connector.disconnect()
            return True
            
        except EXNESSConfigurationError as e:
            print(f"❌ 設定エラー: {e}")
            return False
        except EXNESSConnectionError as e:
            print(f"❌ 接続エラー: {e}")
            print()
            print("確認事項:")
            print("  1. MetaTrader 5がインストールされているか")
            print("  2. アカウント番号、パスワード、サーバー名が正しいか")
            print("  3. EXNESSデモ口座が有効か")
            print("  4. ネットワーク接続が正常か")
            return False
        except Exception as e:
            print(f"❌ 予期せぬエラー: {e}")
            import traceback
            traceback.print_exc()
            return False
            
    except Exception as e:
        print(f"❌ エラー: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == '__main__':
    success = test_connection()
    sys.exit(0 if success else 1)

