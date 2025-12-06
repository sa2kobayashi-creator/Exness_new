"""
詳細な環境チェックスクリプト
"""
import sys
import os
from pathlib import Path

print("=" * 60)
print("詳細環境チェックツール")
print("=" * 60)
print()

errors = []
warnings = []
success = []

# 1. Pythonバージョン
print("[1] Pythonバージョンチェック...")
try:
    version = sys.version_info
    version_str = f"{version.major}.{version.minor}.{version.micro}"
    print(f"  ✅ Python {version_str} ({sys.executable})")
    success.append("Python")
    if version.major < 3 or (version.major == 3 and version.minor < 8):
        errors.append(f"Python 3.8以上が必要です（現在: {version_str}）")
except Exception as e:
    errors.append(f"Pythonチェックエラー: {e}")
print()

# 2. 仮想環境
print("[2] 仮想環境チェック...")
venv_path = Path(".venv")
if venv_path.exists():
    activate_script = venv_path / "Scripts" / "activate.bat"
    if activate_script.exists():
        print("  ✅ 仮想環境が見つかりました")
        success.append("仮想環境")
        
        # 仮想環境のPythonをチェック
        venv_python = venv_path / "Scripts" / "python.exe"
        if venv_python.exists():
            print(f"  ✅ 仮想環境のPython: {venv_python}")
        else:
            warnings.append("仮想環境のPython実行ファイルが見つかりません")
    else:
        warnings.append("仮想環境のactivate.batが見つかりません")
else:
    warnings.append("仮想環境が作成されていません（python -m venv .venv を実行してください）")
print()

# 3. 必須パッケージのチェック
print("[3] 必須パッケージのチェック...")
required_packages = {
    'streamlit': 'Streamlit',
    'pandas': 'pandas',
    'numpy': 'numpy',
    'plotly': 'plotly',
}

optional_packages = {
    'MetaTrader5': 'MetaTrader5 (EXNESS接続用)',
}

for package, name in required_packages.items():
    try:
        module = __import__(package)
        version = getattr(module, '__version__', '不明')
        print(f"  ✅ {name}: {version}")
        success.append(name)
    except ImportError:
        print(f"  ❌ {name}: インストールされていません")
        errors.append(f"{name}がインストールされていません（pip install {package}）")

for package, name in optional_packages.items():
    try:
        module = __import__(package)
        version = getattr(module, '__version__', '不明')
        print(f"  ✅ {name}: {version}")
        success.append(name)
    except ImportError:
        print(f"  ⚠️  {name}: インストールされていません（シミュレーションモードでは不要）")
        warnings.append(f"{name}がインストールされていません（EXNESS接続に必要）")
print()

# 4. プロジェクトファイル
print("[4] プロジェクトファイルのチェック...")
project_files = [
    'Exness_bot/__init__.py',
    'Exness_bot/config.py',
    'Exness_bot/server.py',
    'Exness_bot/trading_bot.py',
    'Exness_bot/price_fetcher.py',
    'Exness_bot/technical_analysis.py',
    'Exness_bot/risk_manager.py',
    'Exness_bot/exness_connector.py',
    'requirements.txt',
    'run_server.bat',
]

for file_path in project_files:
    path = Path(file_path)
    if path.exists():
        size = path.stat().st_size
        print(f"  ✅ {file_path} ({size:,} bytes)")
        success.append(file_path)
    else:
        print(f"  ❌ {file_path}: 見つかりません")
        errors.append(f"{file_path}が見つかりません")
print()

# 5. モジュールインポートテスト
print("[5] プロジェクトモジュールのインポートテスト...")
try:
    sys.path.insert(0, str(Path.cwd()))
    from Exness_bot.config import TRADING_CONFIG
    print("  ✅ config.py のインポート成功")
    success.append("configインポート")
    
    from Exness_bot.risk_manager import RiskManager
    print("  ✅ risk_manager.py のインポート成功")
    success.append("risk_managerインポート")
    
    from Exness_bot.technical_analysis import TechnicalAnalyzer
    print("  ✅ technical_analysis.py のインポート成功")
    success.append("technical_analysisインポート")
    
    from Exness_bot.price_fetcher import PriceFetcher
    print("  ✅ price_fetcher.py のインポート成功")
    success.append("price_fetcherインポート")
    
    from Exness_bot.trading_bot import TradingBot
    print("  ✅ trading_bot.py のインポート成功")
    success.append("trading_botインポート")
    
except Exception as e:
    print(f"  ❌ モジュールインポートエラー: {e}")
    errors.append(f"モジュールインポートエラー: {e}")
print()

# 6. ポートチェック
print("[6] ネットワークポートのチェック...")
import socket

def is_port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('localhost', port)) == 0

ports_to_check = [8501, 8502, 8503, 8504]
for port in ports_to_check:
    if is_port_in_use(port):
        print(f"  ⚠️  ポート{port}: 使用中")
        warnings.append(f"ポート{port}が使用中です")
    else:
        print(f"  ✅ ポート{port}: 使用可能")
        success.append(f"ポート{port}")

print()

# 7. ディスク容量チェック（簡易）
print("[7] ディスク容量チェック...")
try:
    import shutil
    total, used, free = shutil.disk_usage(Path.cwd())
    free_gb = free / (1024**3)
    print(f"  ✅ 利用可能容量: {free_gb:.2f} GB")
    if free_gb < 1.0:
        warnings.append(f"ディスク容量が不足しています（残り{free_gb:.2f}GB）")
except Exception as e:
    warnings.append(f"ディスク容量チェックエラー: {e}")
print()

# 8. 書き込み権限チェック
print("[8] 書き込み権限チェック...")
try:
    test_file = Path("test_write_permission.tmp")
    test_file.write_text("test")
    test_file.unlink()
    print("  ✅ 書き込み権限あり")
    success.append("書き込み権限")
except Exception as e:
    errors.append(f"書き込み権限エラー: {e}")
print()

# サマリー
print("=" * 60)
print("チェック結果サマリー")
print("=" * 60)
print(f"✅ 成功: {len(success)} 項目")
print(f"⚠️  警告: {len(warnings)} 項目")
print(f"❌ エラー: {len(errors)} 項目")
print()

if errors:
    print("【エラー】")
    for error in errors:
        print(f"  ❌ {error}")
    print()

if warnings:
    print("【警告】")
    for warning in warnings:
        print(f"  ⚠️  {warning}")
    print()

if not errors:
    print("✅ すべての必須チェックが成功しました！")
    print()
    print("次のステップ:")
    if not venv_path.exists():
        print("  1. 仮想環境の作成: python -m venv .venv")
        print("  2. 仮想環境のアクティブ化: .venv\\Scripts\\activate")
    print("  3. 依存関係のインストール: pip install -r requirements.txt")
    print("  4. サーバーの起動: run_server.bat")
else:
    print("❌ エラーが見つかりました。上記を確認して対応してください。")

print()
print("=" * 60)


