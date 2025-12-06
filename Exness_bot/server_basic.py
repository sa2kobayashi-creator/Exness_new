"""
EXNESS自動取引 - 最小限のサーバー（画面表示のみ）
タイムアウト問題の診断用
"""
import streamlit as st

# ページ設定
st.set_page_config(
    page_title="EXNESS自動取引",
    page_icon="📈",
    layout="wide"
)

# まず最初にUI要素を表示
st.title("📈 EXNESS自動取引")
st.markdown("---")

st.write("✅ このメッセージが表示されれば、基本的な画面表示は正常です。")

st.header("設定")
st.write("ここに設定項目を追加します。")

st.header("ダッシュボード")
st.write("ここにダッシュボードを追加します。")

