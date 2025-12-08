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

### EXNESS認証情報の設定

EXNESSの認証情報は`.env`ファイルで設定できます（推奨方法）。

#### 方法1: セットアップスクリプトを使用（推奨）

```bash
setup_env.bat
```

スクリプトを実行すると、対話形式で認証情報を入力できます。

#### 方法2: 手動で.envファイルを作成

1. `env.example`ファイルをコピーして`.env`ファイルを作成:
   ```bash
   copy env.example .env
   ```

2. `.env`ファイルを開いて、実際の認証情報を入力:
   ```env
   EXNESS_LOGIN=あなたのアカウント番号
   EXNESS_PASSWORD=あなたのパスワード
   EXNESS_SERVER=Exness-Demo
   EXNESS_ACCOUNT_TYPE=forex
   ```

#### 方法3: 環境変数を直接設定

PowerShellで環境変数を設定:
```powershell
$env:EXNESS_LOGIN="あなたのアカウント番号"
$env:EXNESS_PASSWORD="あなたのパスワード"
$env:EXNESS_SERVER="Exness-Demo"
```

または、Streamlit UIの設定画面から入力することもできます。

**注意**: `.env`ファイルには機密情報が含まれます。このファイルをGitにコミットしないでください（`.gitignore`に含まれています）。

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

