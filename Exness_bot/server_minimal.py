"""最小限のStreamlitアプリ（デバッグ用）"""
import streamlit as st
import sys
from pathlib import Path

# プロジェクトルートをパスに追加
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# ページ設定（最初に実行）
st.set_page_config(
    page_title="EXNESS自動取引 - テスト",
    page_icon="📈",
    layout="wide"
)

st.title("📈 EXNESS自動取引 - 最小テスト")
st.success("✅ サーバーは正常に起動しました！")

st.write("このページが表示されれば、基本的なStreamlitの動作は正常です。")

# モジュールのインポートをテスト
st.subheader("モジュールインポートテスト")

try:
    st.write("1. configモジュールをインポート中...")
    from Exness_bot.config import TRADING_CONFIG, LOG_CONFIG
    st.success("✅ configモジュール: OK")
except Exception as e:
    st.error(f"❌ configモジュール: {e}")

try:
    st.write("2. trading_botモジュールをインポート中...")
    from Exness_bot.trading_bot import TradingBot
    st.success("✅ trading_botモジュール: OK")
except Exception as e:
    st.error(f"❌ trading_botモジュール: {e}")

try:
    st.write("3. price_fetcherモジュールをインポート中...")
    from Exness_bot.price_fetcher import PriceFetcher
    st.success("✅ price_fetcherモジュール: OK")
except Exception as e:
    st.error(f"❌ price_fetcherモジュール: {e}")

try:
    st.write("4. technical_analysisモジュールをインポート中...")
    from Exness_bot.technical_analysis import TechnicalAnalyzer
    st.success("✅ technical_analysisモジュール: OK")
except Exception as e:
    st.error(f"❌ technical_analysisモジュール: {e}")

# 状態ファイルの読み込みテスト
st.subheader("状態ファイル読み込みテスト")
state_file = Path("Exness_bot/bot_state.json")
if state_file.exists():
    file_size = state_file.stat().st_size / 1024 / 1024
    st.info(f"状態ファイルサイズ: {file_size:.2f} MB")
    
    if st.button("状態ファイルを読み込む（テスト）"):
        import json
        import time
        start_time = time.time()
        try:
            with state_file.open("r", encoding="utf-8") as f:
                data = json.load(f)
            elapsed = time.time() - start_time
            st.success(f"✅ 読み込み成功: {elapsed:.2f}秒")
            st.json({"config": data.get("config", {}), "is_running": data.get("is_running", False)})
        except Exception as e:
            elapsed = time.time() - start_time
            st.error(f"❌ 読み込みエラー ({elapsed:.2f}秒): {e}")
else:
    st.warning("状態ファイルが見つかりません")

st.info("このページが表示されている場合、問題は`server.py`の特定の処理にあります。")

