# GitHub認証エラー解決方法

## 問題
```
remote: Permission to sa2kobayashi-creator/Exness_new.git denied to kobayashi-isao.
fatal: unable to access 'https://github.com/sa2kobayashi-creator/Exness_new.git/': The requested URL returned error: 403
```

## 原因
- 間違ったGitHubアカウント（`kobayashi-isao`）で認証しようとしている
- 正しいアカウント（`sa2kobayashi-creator`）の認証情報が必要
- キャッシュされた認証情報が古い可能性

---

## 解決方法

### 方法1: Personal Access Tokenを使用（推奨）

#### ステップ1: Personal Access Tokenを作成

1. GitHubにログイン（`sa2kobayashi-creator`アカウントで）
2. [Personal Access Tokens (classic)](https://github.com/settings/tokens) にアクセス
3. 「Generate new token」→「Generate new token (classic)」をクリック
4. 設定:
   - **Note**: `Exness_new repository access`
   - **Expiration**: 適切な期間（例: 90 days）
   - **Scopes**: ✅ `repo` (すべてのリポジトリへのアクセス)
5. 「Generate token」をクリック
6. **トークンをコピー**（一度しか表示されません！）

#### ステップ2: キャッシュされた認証情報をクリア

**Windows Credential Managerから削除:**

```powershell
# PowerShellで実行
cmdkey /list | Select-String "git:https://github.com"

# 見つかった認証情報を削除
cmdkey /delete:git:https://github.com
```

**または、手動で削除:**
1. Windowsの検索で「認証情報マネージャー」を開く
2. 「Windows資格情報」を選択
3. `git:https://github.com` を検索
4. 見つかったエントリを削除

#### ステップ3: リモートURLを確認・更新

```powershell
# リモートURLを確認
git remote -v

# 必要に応じて更新（既に正しい場合は不要）
git remote set-url origin https://github.com/sa2kobayashi-creator/Exness_new.git
```

#### ステップ4: プッシュ（トークンを使用）

```powershell
git push -u origin main
```

**認証情報を求められたら:**
- **Username**: `sa2kobayashi-creator`
- **Password**: 上記で作成したPersonal Access Token（パスワードではない）

---

### 方法2: SSH認証を使用

#### ステップ1: SSH鍵を生成（まだ持っていない場合）

```powershell
# SSH鍵を生成
ssh-keygen -t ed25519 -C "your_email@example.com"

# 公開鍵を表示
cat ~/.ssh/id_ed25519.pub
```

#### ステップ2: GitHubにSSH鍵を追加

1. 上記で表示された公開鍵をコピー
2. [GitHub SSH Keys](https://github.com/settings/keys) にアクセス
3. 「New SSH key」をクリック
4. タイトルと公開鍵を貼り付け
5. 「Add SSH key」をクリック

#### ステップ3: リモートURLをSSHに変更

```powershell
git remote set-url origin git@github.com:sa2kobayashi-creator/Exness_new.git
```

#### ステップ4: プッシュ

```powershell
git push -u origin main
```

---

### 方法3: GitHub CLIを使用

#### ステップ1: GitHub CLIをインストール

```powershell
# wingetでインストール
winget install --id GitHub.cli

# または、公式サイトからダウンロード
# https://cli.github.com/
```

#### ステップ2: 認証

```powershell
gh auth login
```

#### ステップ3: プッシュ

```powershell
git push -u origin main
```

---

## トラブルシューティング

### 問題1: 認証情報がキャッシュされている

**解決方法:**
```powershell
# Git認証情報をクリア
git credential-manager-core erase
# または
git credential reject https://github.com
```

### 問題2: 複数のGitHubアカウントを使用している

**解決方法:**
- リポジトリごとに異なる認証情報を使用する
- SSH鍵を使用してアカウントを切り替える
- または、`.git/config`で認証情報を設定

### 問題3: Personal Access Tokenが無効

**確認事項:**
1. トークンの有効期限が切れていないか
2. `repo`スコープが付与されているか
3. トークンが正しくコピーされているか

---

## 推奨設定

### Git設定を更新（オプション）

```powershell
# ユーザー名を設定（リポジトリごとに異なる場合は --local を使用）
git config --global user.name "sa2kobayashi-creator"
git config --global user.email "your_email@example.com"
```

---

最終更新: 2025年12月6日

