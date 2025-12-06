"""
最小限のStreamlitアプリ - server.pyのテスト用
"""
import streamlit as st

# ページ設定
st.set_page_config(
    page_title="EXNESS自動取引",
    page_icon="📈",
    layout="wide"
)

# まずUIを表示
st.title("📈 EXNESS自動取引")
st.markdown("---")

# セッション状態の初期化
if 'test' not in st.session_state:
    st.session_state.test = "初期化完了"

st.write("✅ このメッセージが表示されれば、基本的な動作は正常です。")
st.write(f"セッション状態: {st.session_state.test}")

