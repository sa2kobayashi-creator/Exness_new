# EXNESS自動取引システム

EXNESS MT5 APIを使用した自動取引システムです。StreamlitベースのWeb UIを提供します。

## セットアップ

### 1. 仮想環境の作成

```bash
python -m venv .venv
```

### 2. 仮想環境のアクティブ化

Windows:
```bash
.venv\Scripts\activate
```

### 3. 依存関係のインストール

```bash
pip install -r requirements.txt
```

### 4. サーバーの起動

```bash
run_server.bat
```

または、ポートを指定する場合:

```bash
run_server.bat 8502
```

## 機能

- EXNESS MT5 API経由での価格データ取得
- 内蔵シミュレーターによるテスト
- テクニカル分析（SMA、RSI、MACD、ボリンジャーバンド）
- リスク管理機能
- リアルタイムダッシュボード
- 取引履歴の管理とCSVエクスポート

## 設定

環境変数でEXNESSの認証情報を設定できます:

```bash
set EXNESS_LOGIN=あなたのアカウント番号
set EXNESS_PASSWORD=あなたのパスワード
set EXNESS_SERVER=Exness-Demo
```

または、Streamlit UIの設定画面から入力することもできます。

## 使用方法

1. `run_server.bat`を実行
2. ブラウザが自動的に開きます（http://localhost:8501）
3. サイドバーで設定を調整
4. 「ボット開始」ボタンをクリック

## 注意事項

- デモ口座でのテストを推奨します
- 実際の取引には十分注意してください
- MetaTrader 5がインストールされ、ログイン済みである必要があります

## プロジェクトの移行

他のPCにプロジェクトを移行する方法については、**`プロジェクト移行ガイド.md`**を参照してください。

簡単な方法:
1. `移行用ZIP作成スクリプト.bat`を実行してZIPファイルを作成
2. ZIPファイルを移行先PCにコピー
3. 移行先PCで展開後、仮想環境を作成して依存関係をインストール

