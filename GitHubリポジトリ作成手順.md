# GitHubリポジトリ作成手順

## ステップ1: GitHubでリポジトリを作成

### 1-1. GitHubにアクセス
1. ブラウザで [https://github.com/sa2kobayashi-creator](https://github.com/sa2kobayashi-creator) にアクセス
2. ログイン（まだログインしていない場合）

### 1-2. 新しいリポジトリを作成
1. GitHubの右上の「+」ボタンをクリック
2. 「New repository」を選択
3. 以下の情報を入力:
   - **Repository name**: `Exness_new`
   - **Description**: `EXNESS自動取引システム - StreamlitベースのWeb UI`
   - **Visibility**: 
     - ✅ **Private**（推奨）- コードと設定を非公開にする
     - または **Public** - 公開リポジトリにする
   - **Initialize this repository with**:
     - ❌ README（既にローカルにあるため不要）
     - ❌ .gitignore（既に作成済み）
     - ❌ license（不要）
4. 「Create repository」ボタンをクリック

### 1-3. リポジトリURLを確認
作成後、以下のようなURLが表示されます:
```
https://github.com/sa2kobayashi-creator/Exness_new.git
```

---

## ステップ2: ローカルリポジトリの準備

### 2-1. ファイルの状態を確認
```powershell
git status
```

### 2-2. すべてのファイルをステージング
```powershell
git add .
```

### 2-3. 初回コミット（まだコミットしていない場合）
```powershell
git commit -m "Initial commit: EXNESS自動取引システム"
```

### 2-4. リモートリポジトリの設定確認
```powershell
git remote -v
```

既に設定されている場合は、次のステップに進みます。
設定されていない場合は:
```powershell
git remote add origin https://github.com/sa2kobayashi-creator/Exness_new.git
```

### 2-5. ブランチ名を確認・設定
```powershell
# 現在のブランチを確認
git branch

# mainブランチにいることを確認（既にmainの場合は不要）
git branch -M main
```

---

## ステップ3: GitHubにプッシュ

### 3-1. 初回プッシュ
```powershell
git push -u origin main
```

**認証が必要な場合:**
- **Personal Access Token (PAT)** を使用する必要があります
- GitHubのパスワードは使用できません

### 3-2. Personal Access Tokenの作成（必要な場合）

1. GitHubにログイン
2. 右上のプロフィール画像をクリック → **Settings**
3. 左サイドバーの **Developer settings** をクリック
4. **Personal access tokens** → **Tokens (classic)** を選択
5. **Generate new token** → **Generate new token (classic)** をクリック
6. 以下の設定:
   - **Note**: `Exness_new repository access`
   - **Expiration**: 適切な期間を選択（例: 90 days）
   - **Scopes**: 
     - ✅ `repo` (すべてのリポジトリへのアクセス)
7. **Generate token** をクリック
8. **トークンをコピー**（一度しか表示されません！）

### 3-3. プッシュ時の認証

プッシュ時にユーザー名とパスワードを求められた場合:
- **Username**: `sa2kobayashi-creator`
- **Password**: 上記で作成したPersonal Access Token（パスワードではない）

---

## ステップ4: 確認

### 4-1. GitHubで確認
1. [https://github.com/sa2kobayashi-creator/Exness_new](https://github.com/sa2kobayashi-creator/Exness_new) にアクセス
2. ファイルがアップロードされているか確認

### 4-2. 今後の更新方法

ファイルを変更した後:
```powershell
# 変更をステージング
git add .

# コミット
git commit -m "変更内容の説明"

# GitHubにプッシュ
git push
```

---

## トラブルシューティング

### 問題1: 認証エラー

**エラー:** `remote: Support for password authentication was removed`

**解決方法:**
- Personal Access Token (PAT) を使用する
- または、Git Credential Managerを使用

### 問題2: リモートリポジトリが既に存在する

**エラー:** `remote origin already exists`

**解決方法:**
```powershell
# 既存のリモートを削除
git remote remove origin

# 新しいリモートを追加
git remote add origin https://github.com/sa2kobayashi-creator/Exness_new.git
```

### 問題3: ブランチ名の不一致

**エラー:** `refusing to merge unrelated histories`

**解決方法:**
```powershell
git pull origin main --allow-unrelated-histories
```

### 問題4: 大きなファイルのアップロード

**エラー:** `file too large`

**解決方法:**
- `.gitignore`で大きなファイルを除外
- Git LFSを使用（必要に応じて）

---

## セキュリティ注意事項

⚠️ **重要な注意点:**

1. **機密情報をコミットしない**
   - パスワード、APIキー、認証情報
   - `bot_state.json`（取引履歴を含む可能性）
   - `.env`ファイル

2. **`.gitignore`を確認**
   - 既に作成済みの`.gitignore`が正しく機能しているか確認

3. **Privateリポジトリを推奨**
   - コードと設定を非公開にする

---

最終更新: 2025年12月6日

