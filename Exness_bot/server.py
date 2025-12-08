"""
EXNESS自動取引 - Streamlit Webサーバー
"""

import os
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta, date
import threading
import time
import logging
import sys
import json
import copy
import warnings
import re
from pathlib import Path
from typing import Optional, TYPE_CHECKING

# プロジェクトルートをパスに追加
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 型ヒント用のインポート（実行時にはインポートされない）
if TYPE_CHECKING:
    from Exness_bot.trading_bot import TradingBot

# すべてのモジュールを遅延インポート（タイムアウト対策）
# from Exness_bot.config import TRADING_CONFIG, LOG_CONFIG
# from Exness_bot.price_fetcher import PriceFetcher
# from Exness_bot.technical_analysis import TechnicalAnalyzer

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Streamlitの警告を抑制（missing ScriptRunContext）
# バックグラウンドスレッドからはコンテキストにアクセスできないため、警告を抑制
# StreamlitのすべてのロガーをERRORレベルに設定
streamlit_loggers = [
    'streamlit',
    'streamlit.runtime',
    'streamlit.runtime.scriptrunner',
    'streamlit.runtime.scriptrunner.script_runner',
    'streamlit.runtime.state',
    'streamlit.runtime.caching',
    'streamlit.runtime.legacy_caching',
    'streamlit.logger',  # Streamlitのロガー
]

# ScriptRunContextフィルタを先に作成
class ScriptRunContextLogFilter(logging.Filter):
    """ScriptRunContext関連のログをフィルタリング"""
    def filter(self, record):
        message = record.getMessage()
        if 'ScriptRunContext' in message or 'missing ScriptRunContext' in message:
            return False
        return True

script_run_context_log_filter = ScriptRunContextLogFilter()

for logger_name in streamlit_loggers:
    streamlit_logger = logging.getLogger(logger_name)
    streamlit_logger.setLevel(logging.CRITICAL)  # CRITICALレベルに設定（ほぼすべてのログを抑制）
    # 既存のハンドラーをすべて削除
    for handler in streamlit_logger.handlers[:]:
        streamlit_logger.removeHandler(handler)
    # NullHandlerを追加（何も出力しない）
    null_handler = logging.NullHandler()
    null_handler.setLevel(logging.CRITICAL)
    null_handler.addFilter(script_run_context_log_filter)
    streamlit_logger.addHandler(null_handler)
    streamlit_logger.propagate = False  # 親ロガーに伝播しない
    # フィルタも追加
    streamlit_logger.addFilter(script_run_context_log_filter)

# warningsモジュールでも警告を抑制（より包括的に）
warnings.filterwarnings('ignore', message='.*missing ScriptRunContext.*', category=RuntimeWarning)
warnings.filterwarnings('ignore', message='.*missing ScriptRunContext.*', category=UserWarning)
warnings.filterwarnings('ignore', message='.*missing ScriptRunContext.*', category=Warning)
warnings.filterwarnings('ignore', message='.*ScriptRunContext.*', category=RuntimeWarning)
warnings.filterwarnings('ignore', message='.*ScriptRunContext.*', category=UserWarning)
warnings.filterwarnings('ignore', message='.*ScriptRunContext.*', category=Warning)
# すべてのRuntimeWarningを抑制（過度に抑制される可能性があるため、最後に）
# warnings.filterwarnings('ignore', category=RuntimeWarning)  # コメントアウト（他の警告も抑制してしまうため）

# 環境変数でStreamlitのログレベルを制御
os.environ.setdefault('STREAMLIT_LOGGER_LEVEL', 'ERROR')

# sys.stderrとsys.stdoutをフィルタリングして、missing ScriptRunContext警告を抑制
class FilteredStream:
    """missing ScriptRunContext警告をフィルタリングするストリームラッパー"""
    def __init__(self, original_stream):
        self.original_stream = original_stream
        # より包括的なフィルタリングパターン（正規表現を使用）
        self.filter_patterns = [
            r'missing\s+ScriptRunContext',
            r'ScriptRunContext',
            r'Thread\s+.*_run_bot_thread.*missing\s+ScriptRunContext',
            r'Thread\s+.*missing\s+ScriptRunContext',
        ]
    
    def write(self, message):
        """メッセージをフィルタリングしてから出力"""
        if message:
            # 文字列として扱う
            msg_str = str(message)
            # フィルタリング対象のメッセージかチェック（正規表現を使用）
            should_filter = False
            for pattern in self.filter_patterns:
                if re.search(pattern, msg_str, re.IGNORECASE):
                    should_filter = True
                    break
            
            if not should_filter:
                self.original_stream.write(message)
    
    def flush(self):
        """フラッシュ処理"""
        self.original_stream.flush()
    
    def __getattr__(self, name):
        """その他の属性は元のストリームに委譲"""
        return getattr(self.original_stream, name)

# stderrとstdoutをフィルタリングラッパーで置き換え
# 元のストリームを保存（必要に応じて復元可能にする）
_original_stderr = sys.stderr
_original_stdout = sys.stdout

if not isinstance(sys.stderr, FilteredStream):
    sys.stderr = FilteredStream(_original_stderr)
if not isinstance(sys.stdout, FilteredStream):
    sys.stdout = FilteredStream(_original_stdout)

# sys.__stderr__とsys.__stdout__もフィルタリング（Streamlitが直接使用する可能性がある）
if hasattr(sys, '__stderr__') and not isinstance(sys.__stderr__, FilteredStream):
    sys.__stderr__ = FilteredStream(_original_stderr)
if hasattr(sys, '__stdout__') and not isinstance(sys.__stdout__, FilteredStream):
    sys.__stdout__ = FilteredStream(_original_stdout)

# ルートロガーも設定（Streamlitのログがルートロガーに伝播するのを防ぐ）
root_logger = logging.getLogger()
# Streamlit関連のログをルートロガーでフィルタリング
class ScriptRunContextFilter(logging.Filter):
    """ScriptRunContext関連のログをフィルタリング"""
    def filter(self, record):
        message = record.getMessage()
        if 'ScriptRunContext' in message or 'missing ScriptRunContext' in message:
            return False
        return True

# ルートロガーにフィルタを追加
script_run_context_filter = ScriptRunContextFilter()
for handler in root_logger.handlers:
    handler.addFilter(script_run_context_filter)
root_logger.addFilter(script_run_context_filter)

STATE_FILE = Path(__file__).parent / "bot_state.json"


class StreamlitLogHandler(logging.Handler):
    """Streamlit用のカスタムログハンドラー - ログをセッション状態に保存"""
    
    def __init__(self, session_state_key='logs', max_logs=500):
        super().__init__()
        self.session_state_key = session_state_key
        self.max_logs = max_logs
        self._logs_buffer = []  # セッション状態が利用できない場合のバッファ
    
    def emit(self, record):
        """ログレコードを処理してセッション状態に保存"""
        try:
            # ログメッセージをフォーマット
            log_entry = self.format(record)
            
            # ログレベルに応じた絵文字を追加
            level = record.levelname
            if level == 'ERROR':
                log_entry = f"🔴 {log_entry}"
            elif level == 'WARNING':
                log_entry = f"⚠️ {log_entry}"
            elif level == 'INFO':
                log_entry = f"ℹ️ {log_entry}"
            else:
                log_entry = f"📝 {log_entry}"
            
            # セッション状態にログを追加（可能な場合）
            # バックグラウンドスレッドからはアクセスできないため、エラーを無視
            # get_script_run_ctx()を呼び出すと警告が出力されるため、直接session_stateにアクセスを試みる
            try:
                # streamlitがインポート可能かどうかを確認
                try:
                    import streamlit as st
                except ImportError:
                    # streamlitがインポートできない場合はバッファに保存
                    self._logs_buffer.append(log_entry)
                    if len(self._logs_buffer) > 100:
                        self._logs_buffer = self._logs_buffer[-100:]
                    return
                
                # get_script_run_ctx()を呼び出さずに、直接session_stateにアクセスを試みる
                # エラーが発生した場合はバッファに保存
                try:
                    # session_stateにアクセスを試みる（コンテキストがない場合はRuntimeErrorが発生）
                    if hasattr(st, 'session_state') and st.session_state is not None:
                        if self.session_state_key not in st.session_state:
                            st.session_state[self.session_state_key] = []
                        
                        # バッファに溜まっているログを先に追加
                        if self._logs_buffer:
                            st.session_state[self.session_state_key].extend(self._logs_buffer)
                            self._logs_buffer.clear()
                        
                        # ログを追加
                        st.session_state[self.session_state_key].append(log_entry)
                        
                        # 最大数を超えた場合、古いログを削除
                        if len(st.session_state[self.session_state_key]) > self.max_logs:
                            st.session_state[self.session_state_key] = st.session_state[self.session_state_key][-self.max_logs:]
                        return  # 成功した場合はここで終了
                except (RuntimeError, AttributeError):
                    # session_stateへのアクセスに失敗した場合（コンテキストがない場合）、バッファに保存
                    pass
                
                # アクセスに失敗した場合、バッファに保存
                self._logs_buffer.append(log_entry)
                if len(self._logs_buffer) > 100:
                    self._logs_buffer = self._logs_buffer[-100:]
            except Exception:
                # すべてのエラーをキャッチしてバッファに保存
                self._logs_buffer.append(log_entry)
                if len(self._logs_buffer) > 100:
                    self._logs_buffer = self._logs_buffer[-100:]
        except Exception:
            pass  # エラーが発生しても処理を続行


def _setup_log_handler():
    """ログハンドラーをセットアップ"""
    if 'log_handler_setup' not in st.session_state:
        # カスタムログハンドラーを作成
        log_handler = StreamlitLogHandler(session_state_key='logs', max_logs=500)
        log_handler.setFormatter(
            logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        )
        
        # ルートロガーに追加
        root_logger = logging.getLogger()
        # 既存のStreamlitLogHandlerをチェック（重複追加を防ぐ）
        handler_exists = any(
            isinstance(h, StreamlitLogHandler) and h.session_state_key == 'logs' 
            for h in root_logger.handlers
        )
        if not handler_exists:
            root_logger.addHandler(log_handler)
            root_logger.setLevel(logging.INFO)
        
        st.session_state.log_handler_setup = True


def _load_bot_state():
    """状態ファイルを読み込む（タイムアウト対策）"""
    if not STATE_FILE.exists():
        return None
    
    try:
        # ファイルサイズをチェック
        file_size = STATE_FILE.stat().st_size
        # ファイルが大きすぎる場合（5MB以上）、読み込みをスキップ
        if file_size > 5 * 1024 * 1024:
            logger.warning(f"状態ファイルが大きすぎます ({file_size / 1024 / 1024:.2f} MB)。読み込みをスキップします。")
            return None
        
        with STATE_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
            # 取引履歴が大きい場合、最新100件のみ保持
            if 'trade_history' in data and len(data.get('trade_history', [])) > 100:
                logger.info(f"取引履歴が {len(data['trade_history'])} 件あります。最新100件のみ保持します。")
                data['trade_history'] = data['trade_history'][-100:]
            return data
    except json.JSONDecodeError as e:
        logger.warning(f"状態ファイルのJSON解析に失敗しました: {e}。初期化します。")
        return None
    except Exception as e:
        logger.error(f"状態ファイルの読み込み中にエラーが発生しました: {e}", exc_info=True)
        return None


def _save_bot_state(state: dict):
    try:
        with STATE_FILE.open("w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"状態ファイルの保存に失敗しました: {e}", exc_info=True)


def _serialize_positions(positions):
    serialized = []
    for pos in positions:
        serialized.append({
            "id": pos["id"],
            "asset": pos["asset"],
            "type": pos["type"],
            "entry_price": pos["entry_price"],
            "investment": pos["investment"],
            "lot_size": pos.get("lot_size", 0.01),  # ロット数を保存
            "position_size": pos.get("position_size", 0.0),  # ポジションサイズも保存
            "entry_time": pos["entry_time"].isoformat() if isinstance(pos["entry_time"], datetime) else pos["entry_time"],
            "duration": pos["duration"],
            "confidence": pos.get("confidence", 0.0),
            "margin": pos.get("margin", 0.0)
        })
    return serialized


def _serialize_trade_history(history):
    serialized = []
    for trade in history:
        serialized.append({
            "position_id": trade["position_id"],
            "asset": trade["asset"],
            "type": trade["type"],
            "entry_price": trade["entry_price"],
            "exit_price": trade["exit_price"],
            "investment": trade["investment"],
            "price_change": trade["price_change"],
            "profit_loss": trade["profit_loss"],
            "entry_time": trade["entry_time"].isoformat() if isinstance(trade["entry_time"], datetime) else trade["entry_time"],
            "exit_time": trade["exit_time"].isoformat() if trade["exit_time"] else None,
            "duration": trade["duration"]
        })
    return serialized


def _serialize_daily_stats(stats):
    serialized = copy.deepcopy(stats)
    start_time = serialized.get("start_time")
    if isinstance(start_time, datetime):
        serialized["start_time"] = start_time.isoformat()
    return serialized


def _serialize_risk_manager(risk_manager):
    return {
        "daily_loss": risk_manager.daily_loss,
        "daily_trades": risk_manager.daily_trades,
        "consecutive_losses": risk_manager.consecutive_losses,
        "last_reset_date": risk_manager.last_reset_date.isoformat() if isinstance(risk_manager.last_reset_date, (datetime, date)) else None,
        "max_loss_per_day": risk_manager.max_loss_per_day,
        "max_loss_percentage": risk_manager.max_loss_percentage,
        "max_consecutive_losses": risk_manager.max_consecutive_losses,
        "loss_cooldown_minutes": getattr(risk_manager, "loss_cooldown_minutes", 0),
        "last_loss_time": risk_manager.last_loss_time.isoformat() if getattr(risk_manager, "last_loss_time", None) else None,
        "account_balance": getattr(risk_manager, "account_balance", 0.0),
        "used_margin": getattr(risk_manager, "used_margin", 0.0),
        "base_leverage": getattr(risk_manager, "base_leverage", 0.0),
        "current_leverage": getattr(risk_manager, "current_leverage", None),
        "available_margin": getattr(risk_manager, "available_margin", None),
        "margin_rate": getattr(risk_manager, "dynamic_margin_rate", None),
        "last_required_margin": getattr(risk_manager, "last_required_margin", 0.0)
    }


def _capture_bot_state(bot: "TradingBot"):
    return {
        "active_positions": _serialize_positions(bot.active_positions),
        "trade_history": _serialize_trade_history(bot.trade_history),
        "daily_stats": _serialize_daily_stats(bot.daily_stats),
        "risk_manager": _serialize_risk_manager(bot.risk_manager)
    }


def _parse_datetime(dt_str):
    if not dt_str:
        return None
    try:
        return datetime.fromisoformat(dt_str)
    except ValueError:
        return None


def _restore_bot_state(bot, state: dict):  # 型ヒントを削除（遅延インポートのため）
    trade_history = []
    for trade in state.get("trade_history", []):
        trade_history.append({
            **trade,
            "entry_time": _parse_datetime(trade.get("entry_time")) or datetime.now(),
            "exit_time": _parse_datetime(trade.get("exit_time"))
        })
    bot.trade_history = trade_history

    active_positions = []
    for pos in state.get("active_positions", []):
        # ロット数が保存されていない場合、現在の設定から取得（後方互換性）
        lot_size = pos.get("lot_size")
        if lot_size is None:
            # 保存されていない場合は、現在の設定から取得
            try:
                lot_size = st.session_state.config.get('lot_size', 0.01)
            except (RuntimeError, AttributeError):
                # Streamlitコンテキスト外の場合はデフォルト値を使用
                lot_size = 0.01
        
        active_positions.append({
            **pos,
            "entry_time": _parse_datetime(pos.get("entry_time")) or datetime.now(),
            "margin": pos.get("margin", 0.0),
            "lot_size": float(lot_size),  # ロット数を明示的に設定
            "position_size": pos.get("position_size", 0.0)  # ポジションサイズも復元
        })
    bot.active_positions = active_positions

    daily_stats = state.get("daily_stats", {})
    if daily_stats:
        daily_stats = copy.deepcopy(daily_stats)
        start_time = daily_stats.get("start_time")
        if start_time:
            daily_stats["start_time"] = _parse_datetime(start_time) or datetime.now()
        bot.daily_stats = daily_stats

    risk_state = state.get("risk_manager", {})
    if risk_state:
        rm = bot.risk_manager
        rm.daily_loss = risk_state.get("daily_loss", rm.daily_loss)
        rm.daily_trades = risk_state.get("daily_trades", rm.daily_trades)
        rm.consecutive_losses = risk_state.get("consecutive_losses", rm.consecutive_losses)
        last_reset = risk_state.get("last_reset_date")
        if last_reset:
            try:
                rm.last_reset_date = datetime.fromisoformat(last_reset).date()
            except ValueError:
                pass
        # 設定値を復元（保存された値があればそれを使用、なければ現在の設定から取得）
        rm.max_loss_per_day = risk_state.get("max_loss_per_day", rm.max_loss_per_day)
        rm.max_loss_percentage = risk_state.get("max_loss_percentage", rm.max_loss_percentage)
        rm.max_consecutive_losses = risk_state.get("max_consecutive_losses", rm.max_consecutive_losses)
        rm.loss_cooldown_minutes = risk_state.get("loss_cooldown_minutes", rm.loss_cooldown_minutes)
        last_loss = risk_state.get("last_loss_time")
        if last_loss:
            try:
                rm.last_loss_time = datetime.fromisoformat(last_loss)
            except ValueError:
                rm.last_loss_time = None
        else:
            rm.last_loss_time = None
        rm.account_balance = risk_state.get("account_balance", rm.account_balance)
        rm.used_margin = risk_state.get("used_margin", rm.used_margin)
        rm.base_leverage = risk_state.get("base_leverage", rm.base_leverage)
        dynamic_lr = risk_state.get("current_leverage")
        if dynamic_lr:
            rm.dynamic_leverage = dynamic_lr
        margin_rate = risk_state.get("margin_rate")
        if margin_rate:
            rm.dynamic_margin_rate = margin_rate
        rm.last_required_margin = risk_state.get("last_required_margin", rm.last_required_margin)
    
    # 設定が変更されている場合、リスクマネージャーの設定値を更新
    # これにより、UIで変更された設定が即座に反映される
    try:
        import streamlit as st
        if hasattr(st, 'session_state') and st.session_state is not None:
            risk_config = st.session_state.config.get('risk_management', {})
            if risk_config:
                rm = bot.risk_manager
                # UIで設定された値で上書き（設定が変更されている場合）
                if 'max_loss_per_day' in risk_config:
                    rm.max_loss_per_day = risk_config.get('max_loss_per_day', rm.max_loss_per_day)
                if 'max_consecutive_losses' in risk_config:
                    rm.max_consecutive_losses = risk_config.get('max_consecutive_losses', rm.max_consecutive_losses)
                if 'loss_cooldown_minutes' in risk_config:
                    rm.loss_cooldown_minutes = risk_config.get('loss_cooldown_minutes', rm.loss_cooldown_minutes)
    except (RuntimeError, AttributeError, ImportError):
        # Streamlitコンテキスト外の場合はスキップ
        pass


def _get_trade_history():
    """現在または保存済みの取引履歴を取得"""
    if st.session_state.bot and st.session_state.bot.trade_history:
        return st.session_state.bot.trade_history
    trades = []
    persisted_state = st.session_state.get("persisted_state", {})
    for trade in persisted_state.get("trade_history", []):
        trades.append({
            **trade,
            "entry_time": _parse_datetime(trade.get("entry_time")) or datetime.now(),
            "exit_time": _parse_datetime(trade.get("exit_time"))
        })
    return trades


def _get_active_positions():
    """現在または保存済みのアクティブポジションを取得"""
    if st.session_state.bot and st.session_state.bot.active_positions:
        return st.session_state.bot.active_positions
    
    positions = []
    persisted_state = st.session_state.get("persisted_state", {})
    for pos in persisted_state.get("active_positions", []):
        lot_size = pos.get("lot_size")
        if lot_size is None:
            try:
                lot_size = st.session_state.config.get('lot_size', 0.01)
            except Exception:
                lot_size = 0.01
        
        entry_time = _parse_datetime(pos.get("entry_time")) or datetime.now()
        positions.append({
            **pos,
            "entry_time": entry_time,
            "margin": pos.get("margin", 0.0),
            "lot_size": float(lot_size),
            "position_size": pos.get("position_size", 0.0)
        })
    return positions


def _default_daily_stats():
    return {
        'total_trades': 0,
        'winning_trades': 0,
        'losing_trades': 0,
        'total_profit': 0.0,
        'total_loss': 0.0,
        'start_time': datetime.now()
    }


def _default_risk_state(existing: Optional[dict] = None):
    existing = existing or {}
    risk_cfg = st.session_state.config.get('risk_management', {})
    return {
        'daily_loss': 0.0,
        'daily_trades': 0,
        'consecutive_losses': 0,
        'last_reset_date': datetime.now().date().isoformat(),
        'max_loss_per_day': existing.get('max_loss_per_day', risk_cfg.get('max_loss_per_day', 50)),
        'max_loss_percentage': existing.get('max_loss_percentage', risk_cfg.get('max_loss_percentage', 10)),
        'max_consecutive_losses': existing.get('max_consecutive_losses', risk_cfg.get('max_consecutive_losses', 3)),
        'loss_cooldown_minutes': existing.get('loss_cooldown_minutes', risk_cfg.get('loss_cooldown_minutes', 5)),
        'last_loss_time': None,
        'account_balance': st.session_state.config.get('account_balance', 1000.0),
        'used_margin': 0.0,
        'available_margin': st.session_state.config.get('account_balance', 1000.0),
        'base_leverage': st.session_state.config.get('leverage', 30.0),
        'current_leverage': st.session_state.config.get('leverage', 30.0),
        'margin_rate': None,
        'last_required_margin': 0.0
    }


def _clear_trade_history():
    """取引履歴を物理的に削除"""
    if st.session_state.bot:
        st.session_state.bot.trade_history = []
        st.session_state.bot.daily_stats = _default_daily_stats()
        rm = st.session_state.bot.risk_manager
        rm.daily_loss = 0.0
        rm.daily_trades = 0
        rm.consecutive_losses = 0
        rm.last_loss_time = None
        rm.last_reset_date = datetime.now().date()
        rm.reset_margin_state()
        snapshot = _capture_bot_state(st.session_state.bot)
    else:
        snapshot = {
            "active_positions": st.session_state.get("persisted_state", {}).get("active_positions", []),
            "trade_history": [],
            "daily_stats": _serialize_daily_stats(_default_daily_stats()),
            "risk_manager": _default_risk_state(st.session_state.get("persisted_state", {}).get("risk_manager"))
        }
    _persist_current_state(snapshot)
    st.session_state.history_downloaded = False
    st.session_state.history_downloaded_count = 0
    st.session_state.current_history_length = 0
    st.session_state.download_session_id = None
    st.session_state.download_verified = False
    st.session_state.verify_input = ""


def _persist_current_state(bot_snapshot: Optional[dict] = None):
    """ボットの状態を保存（バックグラウンドスレッドからも呼び出し可能）"""
    # Streamlitコンテキストが存在するかチェック（警告を抑制）
    # get_script_run_ctx()を呼び出すと警告が出るため、直接session_stateにアクセスを試みる
    has_context = False
    try:
        import streamlit as st
        # session_stateにアクセスを試みる（コンテキストがない場合はRuntimeErrorが発生）
        if hasattr(st, 'session_state') and st.session_state is not None:
            # テストアクセス（実際には値を取得しない）
            _ = st.session_state.get('_test', None)
            has_context = True
    except (RuntimeError, AttributeError, ImportError):
        has_context = False
    
    # コンテキストがない場合は、bot_snapshotのみを使用
    if not has_context:
        state = {
            "timestamp": datetime.now().isoformat(),
            "is_running": False
        }
        if bot_snapshot is not None:
            state.update(bot_snapshot)
        # bot_snapshotに含まれていない場合は空の辞書を使用
        if "daily_stats" not in state:
            state["daily_stats"] = {}
        if "risk_manager" not in state:
            state["risk_manager"] = {}
        if "active_positions" not in state:
            state["active_positions"] = []
        if "trade_history" not in state:
            state["trade_history"] = []
    else:
        # メインスレッドから呼び出された場合のみsession_stateにアクセス
        try:
            state = {
                "config": st.session_state.get("config", {}),
                "is_running": st.session_state.get("is_running", False),
                "timestamp": datetime.now().isoformat()
            }
            
            if bot_snapshot is not None:
                state.update(bot_snapshot)
            elif st.session_state.get("bot"):
                snapshot = _capture_bot_state(st.session_state.bot)
                state.update(snapshot)
            else:
                previous = st.session_state.get("persisted_state", {})
                state["active_positions"] = previous.get("active_positions", [])
                state["trade_history"] = previous.get("trade_history", [])
        except (RuntimeError, AttributeError, KeyError):
            # エラーが発生した場合、bot_snapshotのみを使用
            state = {
                "timestamp": datetime.now().isoformat(),
                "is_running": False
            }
            if bot_snapshot is not None:
                state.update(bot_snapshot)
            if "daily_stats" not in state:
                state["daily_stats"] = {}
            if "risk_manager" not in state:
                state["risk_manager"] = {}
            if "active_positions" not in state:
                state["active_positions"] = []
            if "trade_history" not in state:
                state["trade_history"] = []

    _save_bot_state(state)
    
    # メインスレッドからのみsession_stateを更新
    if has_context:
        try:
            st.session_state.persisted_state = state
            history_length = len(state.get("trade_history", []))
            st.session_state.current_history_length = history_length
            if st.session_state.get("history_downloaded_count", 0) != history_length:
                st.session_state.history_downloaded = False
        except (RuntimeError, AttributeError):
            # バックグラウンドスレッドから呼び出された場合、session_stateにアクセスしない
            pass


def _run_bot_thread(bot):  # 型ヒントを削除（遅延インポートのため）
    """ボットを実行するスレッド用関数"""
    snapshot = None
    try:
        bot.start()
    except Exception as e:
        logger.error(f"ボット実行エラー: {e}", exc_info=True)
        # バックグラウンドスレッドからはsession_stateにアクセスできないため、
        # 状態の更新はpersistのみ行う
    finally:
        if snapshot is None:
            snapshot = _capture_bot_state(bot)
        # バックグラウンドスレッドからはsession_stateにアクセスしない
        # 状態の保存のみ行う
        _persist_current_state(snapshot)


def _get_risk_snapshot():
    if st.session_state.bot:
        # ボットが実行中の場合、ボットのリスク管理から最新の状態を取得
        risk_status = st.session_state.bot.risk_manager.get_risk_status()
        # ボットの残高をst.session_state.configにも反映（UIに表示されるため）
        bot_balance = risk_status.get('account_balance', 0.0)
        if bot_balance > 0:
            st.session_state.config['account_balance'] = bot_balance
        return risk_status
    
    persisted_state = st.session_state.get("persisted_state", {})
    risk_state = copy.deepcopy(persisted_state.get("risk_manager", {}))
    if not risk_state:
        risk_state = _default_risk_state()
    
    balance = float(st.session_state.config.get('account_balance', risk_state.get('account_balance', 0.0)))
    used_margin = float(risk_state.get('used_margin', 0.0))
    available_margin = balance - used_margin
    
    risk_state['account_balance'] = balance
    risk_state['used_margin'] = used_margin
    risk_state['available_margin'] = available_margin
    base_leverage = float(st.session_state.config.get('leverage', risk_state.get('base_leverage', 0.0)))
    risk_state['base_leverage'] = base_leverage
    risk_state['current_leverage'] = float(risk_state.get('current_leverage') or base_leverage)
    return risk_state


def main():
    """メイン関数"""
    # ページ設定（最初に実行する必要がある）
    st.set_page_config(
        page_title="EXNESS自動取引",
        page_icon="📈",
        layout="wide",
        initial_sidebar_state="expanded"  # サイドバーを初期表示で展開
    )
    
    # サイドバーの幅を広げるカスタムCSS
    st.markdown("""
    <style>
    /* サイドバーの幅を広げる（赤いラインの位置まで） */
    section[data-testid="stSidebar"] {
        width: 550px !important;
        min-width: 550px !important;
        max-width: 550px !important;
    }
    
    /* サイドバーのコンテナ幅も調整 */
    .css-1d391kg {
        width: 550px !important;
    }
    
    /* メインコンテンツエリアの幅を調整 */
    .main .block-container {
        padding-left: 2rem;
        padding-right: 2rem;
        max-width: calc(100vw - 600px);
    }
    
    /* サイドバー内のテキストが折り返さないように */
    section[data-testid="stSidebar"] .element-container {
        word-wrap: break-word;
        overflow-wrap: break-word;
    }
    
    /* ボタンのテキストが折り返さないように */
    section[data-testid="stSidebar"] button {
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    
    /* シンボル表示が折り返さないように */
    section[data-testid="stSidebar"] .stButton > button {
        white-space: nowrap;
    }
    
    /* 情報ボックスのテキストが折り返さないように */
    section[data-testid="stSidebar"] .stInfo,
    section[data-testid="stSidebar"] .stWarning,
    section[data-testid="stSidebar"] .stSuccess {
        word-break: keep-all;
        white-space: normal;
    }
    </style>
    """, unsafe_allow_html=True)
    
    # まず最初にUI要素を表示してHTTP応答を返す（タイムアウト対策）
    # これが最初に実行されることで、ブラウザに素早く応答を返す
    st.title("📈 EXNESS自動取引")
    st.markdown("---")
    
    # ログハンドラーをセットアップ
    _setup_log_handler()
    
    # 最新のwarning/errorメッセージを表示
    if 'logs' in st.session_state and st.session_state.logs:
        # 最新50件のログからwarningとerrorを取得
        recent_logs = list(reversed(st.session_state.logs[-50:]))
        recent_errors = [log for log in recent_logs if "🔴" in log]
        recent_warnings = [log for log in recent_logs if "⚠️" in log]
        
        # エラーメッセージを表示（最新1件）
        if recent_errors:
            latest_error = recent_errors[0]
            # 絵文字とタイムスタンプを除いたメッセージを抽出
            error_text = latest_error.replace("🔴", "").strip()
            # タイムスタンプを削除
            error_text = re.sub(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}[.,]\d{3} - [^-]+ - ERROR - ', '', error_text)
            if error_text:
                st.error(f"🔴 {error_text}")
        
        # Warningメッセージを表示（最新3件まで、エラーがない場合のみ）
        if recent_warnings and not recent_errors:
            # 最新3件のwarningを表示
            for warning in recent_warnings[:3]:
                warning_text = warning.replace("⚠️", "").strip()
                # タイムスタンプを削除
                warning_text = re.sub(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}[.,]\d{3} - [^-]+ - WARNING - ', '', warning_text)
                if warning_text:
                    st.warning(f"⚠️ {warning_text}")
        elif recent_warnings:
            # エラーがある場合でも、最新1件のwarningを表示
            latest_warning = recent_warnings[0]
            warning_text = latest_warning.replace("⚠️", "").strip()
            warning_text = re.sub(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}[.,]\d{3} - [^-]+ - WARNING - ', '', warning_text)
            if warning_text:
                st.warning(f"⚠️ {warning_text}")
    
    # セッション状態の初期化（最小限）- UI表示後に実行
    if 'bot' not in st.session_state:
        # 遅延インポート（タイムアウト対策）
        from Exness_bot.config import TRADING_CONFIG, LOG_CONFIG
        st.session_state.bot = None
        st.session_state.bot_thread = None
        st.session_state.is_running = False
        st.session_state.trade_history = []
        st.session_state.config = copy.deepcopy(TRADING_CONFIG)
        st.session_state.persisted_state = {}
        st.session_state.state_loaded = False
        # ログリストを初期化
        if 'logs' not in st.session_state:
            st.session_state.logs = []
    
    # 初期化処理を遅延読み込み（UI表示後に実行）
    if 'state_loaded' not in st.session_state or not st.session_state.state_loaded:
        with st.spinner("初期化中..."):
            try:
                persisted = _load_bot_state()
                if persisted:
                    st.session_state.config = persisted.get("config", copy.deepcopy(TRADING_CONFIG))
                    st.session_state.is_running = persisted.get("is_running", False)
                    st.session_state.persisted_state = persisted
            except Exception as e:
                logger.error(f"状態ファイルの読み込み中にエラーが発生しました: {e}", exc_info=True)
                # エラーが発生しても続行
            finally:
                st.session_state.state_loaded = True

    if 'history_downloaded' not in st.session_state:
        st.session_state.history_downloaded = False
        st.session_state.history_downloaded_count = 0
        # persisted_stateが初期化されていることを確認
        persisted_state = st.session_state.get("persisted_state", {})
        st.session_state.current_history_length = len(persisted_state.get("trade_history", []))
        st.session_state.download_session_id = None
        st.session_state.download_verified = False
        st.session_state.verify_input = ""

    # TradingBotの初期化は遅延読み込み（必要になった時点で実行）
    if st.session_state.is_running and st.session_state.bot is None:
        with st.spinner("ボットを初期化中..."):
            try:
                # 遅延インポート（タイムアウト対策）
                from Exness_bot.trading_bot import TradingBot
                bot_config = {
                    'TRADING_CONFIG': copy.deepcopy(st.session_state.config),
                    'LOG_CONFIG': LOG_CONFIG
                }
                bot = TradingBot(bot_config)
                if st.session_state.persisted_state:
                    _restore_bot_state(bot, st.session_state.persisted_state)
                st.session_state.bot = bot
                st.session_state.bot_thread = threading.Thread(target=_run_bot_thread, args=(bot,), daemon=True)
                st.session_state.bot_thread.start()
            except Exception as e:
                logger.error(f"ボットの初期化中にエラーが発生しました: {e}", exc_info=True)
                st.error(f"ボットの初期化に失敗しました: {e}")
                st.session_state.is_running = False

    # サイドバー
    with st.sidebar:
        st.header("⚙️ 設定")
        
        # データソース設定（先に定義する必要がある）
        st.subheader("データソース")
        data_source_labels = {
            'exness': "EXNESS MT5 API（デモ/リアル）",
            'simulation': "内蔵シミュレーション"
        }
        source_options = list(data_source_labels.keys())
        current_source = st.session_state.config.get('data_source', 'exness')
        if current_source not in source_options:
            source_options.append(current_source)
        data_source = st.selectbox(
            "価格データソース",
            options=source_options,
            index=source_options.index(current_source),
            format_func=lambda value: data_source_labels.get(value, value)
        )

        exness_config = st.session_state.config.get('exness') or {}
        if not exness_config.get('login'):
            env_login = os.getenv('EXNESS_LOGIN')
            if env_login:
                try:
                    exness_config['login'] = int(env_login)
                except ValueError:
                    pass
        if not exness_config.get('password'):
            env_password = os.getenv('EXNESS_PASSWORD')
            if env_password:
                exness_config['password'] = env_password
        with st.expander("EXNESS接続設定", expanded=data_source == 'exness'):
            exness_config['login'] = st.number_input(
                "EXNESSアカウント番号",
                value=int(exness_config.get('login', 0)),
                min_value=0,
                help="環境変数 EXNESS_LOGIN に設定しても構いません"
            )
            exness_config['password'] = st.text_input(
                "EXNESSパスワード",
                value=exness_config.get('password', ''),
                type="password",
                help="環境変数 EXNESS_PASSWORD に設定しても構いません"
            )
            exness_config['server'] = st.text_input(
                "接続先サーバー",
                value=exness_config.get('server', 'Exness-Demo'),
                help="デモ: Exness-Demo, リアル: Exness-Real など"
            )
            account_type_options = ['forex', 'standard']
            current_account_type = exness_config.get('account_type', 'forex')
            if current_account_type not in account_type_options:
                current_account_type = 'forex'
            account_type = st.selectbox(
                "アカウントタイプ",
                options=account_type_options,
                index=account_type_options.index(current_account_type),
                help="Forex: シンボル名に 'm' サフィックスが付く場合がある（例: USDJPYm）\n"
                     "Standard: 通常のシンボル名（例: USDJPY）"
            )
            exness_config['account_type'] = account_type
            if account_type == 'forex':
                st.info("💡 Forexアカウント: シンボル名は自動的に 'm' サフィックス付きにマッピングされます（例: USDJPY → USDJPYm）")
            else:
                st.info("💡 Standardアカウント: 通常のシンボル名が使用されます（例: USDJPY）")
            
            # 残高同期ボタン
            if st.button("🔄 EXNESS残高を同期", help="EXNESSから最新の口座残高を取得して更新します"):
                try:
                    from Exness_bot.exness_connector import EXNESSConnector
                    exness_connector = EXNESSConnector(exness_config)
                    account_info = exness_connector.get_account_info()
                    if account_info:
                        new_balance = account_info['balance']
                        st.session_state.config['account_balance'] = new_balance
                        st.success(f"✅ 残高を同期しました: ${new_balance:,.2f}")
                        st.rerun()
                    else:
                        st.error("❌ アカウント情報の取得に失敗しました")
                except Exception as e:
                    st.error(f"❌ 残高の同期に失敗しました: {e}")
        
        st.session_state.config['exness'] = exness_config
        st.session_state.config['data_source'] = data_source
        if data_source == 'exness' and (not exness_config.get('login') or not exness_config.get('password')):
            st.warning("EXNESSログイン情報が未設定のため、価格データはシミュレーションにフォールバックします。")
        
        # 基本設定
        st.subheader("基本設定")
        
        # EXNESSから利用可能なシンボルを取得（データソースがEXNESSの場合）
        asset_options = [
            "EURUSD", "GBPUSD", "USDJPY", 
            "GBPJPY", "AUDJPY", "EURJPY",  # 高ボラティリティ通貨ペア
            "BTCUSD", "ETHUSD"  # 暗号通貨（非常に高ボラティリティ）
        ]
        exness_symbols_info = None
        categorized_symbols = {}
        
        if data_source == 'exness' and exness_config.get('login') and exness_config.get('password'):
            try:
                from Exness_bot.exness_connector import EXNESSConnector
                exness_connector = EXNESSConnector(exness_config)
                exness_symbols = exness_connector.get_available_symbols_list()
                if exness_symbols:
                    exness_symbols_info = {sym['name']: sym for sym in exness_symbols}
                    # カテゴリ別に分類
                    category_labels = {
                        'major': 'メジャー',
                        'minor': 'マイナー',
                        'crypto': '仮想通貨',
                        'metals': '貴金属',
                        'indices': 'インデックス',
                        'stocks': '株式',
                        'energy': 'エネルギー',
                        'exotic': 'エキゾチック'
                    }
                    for sym in exness_symbols:
                        cat = sym.get('category', 'exotic')
                        if cat not in categorized_symbols:
                            categorized_symbols[cat] = []
                        categorized_symbols[cat].append(sym)
                    
                    # EXNESSから取得したシンボルを追加
                    exness_symbol_names = [sym['name'] for sym in exness_symbols]
                    for sym_name in exness_symbol_names:
                        if sym_name not in asset_options:
                            asset_options.append(sym_name)
                    asset_options.sort()
            except Exception as e:
                st.warning(f"⚠️ EXNESSシンボル一覧の取得に失敗しました: {e}")
        
        # MetaTrader5風の通貨ペア選択UI
        st.markdown("### 💱 取引通貨ペア / 金融商品")
        
        # よく使う通貨ペアのクイック選択（MetaTrader5風）
        popular_pairs = {
            'Forex Major': ['EURUSD', 'GBPUSD', 'USDJPY', 'AUDUSD', 'USDCAD', 'USDCHF', 'NZDUSD'],
            'Forex Cross': ['EURJPY', 'GBPJPY', 'AUDJPY', 'EURGBP', 'EURAUD'],
            'Crypto': ['BTCUSD', 'ETHUSD', 'BTCJPY', 'ETHJPY']
        }
        
        # クイック選択ボタン（よく使う通貨ペア）
        st.markdown("**⚡ よく使う通貨ペア（クイック選択）:**")
        quick_cols = st.columns(4)
        quick_selected = None
        current_quick = st.session_state.config.get('asset', 'EURUSD')
        with quick_cols[0]:
            is_selected = current_quick in ['EURUSD', 'EURUSDm']
            btn_type = "primary" if is_selected else "secondary"
            if st.button("EUR/USD", use_container_width=True, key="quick_eurusd", type=btn_type):
                quick_selected = "EURUSD"
        with quick_cols[1]:
            is_selected = current_quick in ['GBPUSD', 'GBPUSDm']
            btn_type = "primary" if is_selected else "secondary"
            if st.button("GBP/USD", use_container_width=True, key="quick_gbpusd", type=btn_type):
                quick_selected = "GBPUSD"
        with quick_cols[2]:
            is_selected = current_quick in ['USDJPY', 'USDJPYm']
            btn_type = "primary" if is_selected else "secondary"
            if st.button("USD/JPY", use_container_width=True, key="quick_usdjpy", type=btn_type):
                quick_selected = "USDJPY"
        with quick_cols[3]:
            is_selected = current_quick in ['BTCUSD', 'BTCUSDm']
            btn_type = "primary" if is_selected else "secondary"
            if st.button("BTC/USD", use_container_width=True, key="quick_btcusd", type=btn_type):
                quick_selected = "BTCUSD"
        
        # カテゴリ別表示（EXNESS接続時）
        if categorized_symbols:
            category_labels = {
                'major': '💱 メジャー通貨',
                'minor': '💱 マイナー通貨',
                'crypto': '₿ 仮想通貨',
                'metals': '🥇 貴金属',
                'indices': '📈 インデックス',
                'stocks': '📊 株式',
                'energy': '⚡ エネルギー',
                'exotic': '🌍 エキゾチック'
            }
            
            # カテゴリ選択（セッション状態で管理）
            category_options = ['すべて'] + [category_labels.get(cat, cat) for cat in sorted(categorized_symbols.keys())]
            if 'selected_category' not in st.session_state:
                st.session_state.selected_category = 'すべて'
            
            selected_category_label = st.selectbox(
                "📂 カテゴリ",
                options=category_options,
                index=category_options.index(st.session_state.selected_category) if st.session_state.selected_category in category_options else 0,
                help="金融商品をカテゴリで絞り込みます",
                key='category_selector'
            )
            st.session_state.selected_category = selected_category_label
            
            # 検索機能
            search_query = st.text_input(
                "🔍 シンボルを検索",
                value=st.session_state.get('symbol_search', ''),
                placeholder="例: EUR, BTC, USD...",
                key='symbol_search_input',
                help="シンボル名で検索できます"
            )
            st.session_state.symbol_search = search_query
            
            # 選択されたカテゴリのシンボルを表示
            if selected_category_label == 'すべて':
                symbols_to_show = asset_options.copy()
            else:
                # ラベルからカテゴリキーを逆引き
                selected_category = None
                for cat, label in category_labels.items():
                    if label == selected_category_label:
                        selected_category = cat
                        break
                
                if selected_category and selected_category in categorized_symbols:
                    symbols_to_show = [sym['name'] for sym in categorized_symbols[selected_category]]
                else:
                    symbols_to_show = asset_options.copy()
            
            # 検索フィルタ
            if search_query:
                symbols_to_show = [s for s in symbols_to_show if search_query.upper() in s.upper()]
            
            filtered_symbols = symbols_to_show
            
            # 検索結果が少ない場合（10個以下）のみボタン表示、それ以外はリストボックス
            if search_query and len(filtered_symbols) <= 10 and len(filtered_symbols) > 0:
                # 検索結果が少ない場合はボタン表示
                st.markdown("**検索結果（クリックで選択）:**")
                cols_per_row = 4
                for i in range(0, len(filtered_symbols), cols_per_row):
                    row_symbols = filtered_symbols[i:i+cols_per_row]
                    row_cols = st.columns(len(row_symbols))
                    for col_idx, symbol in enumerate(row_symbols):
                        with row_cols[col_idx]:
                            is_selected = symbol == st.session_state.config.get('asset')
                            button_type = "primary" if is_selected else "secondary"
                            if st.button(symbol, use_container_width=True, key=f"symbol_btn_{symbol}", type=button_type):
                                quick_selected = symbol
            elif search_query and len(filtered_symbols) == 0:
                st.info("該当するシンボルがありません")
        else:
            # EXNESS未接続時は従来の方法
            filtered_symbols = asset_options.copy()
            search_query = st.text_input(
                "🔍 シンボルを検索",
                value=st.session_state.get('symbol_search', ''),
                placeholder="例: EUR, BTC, USD...",
                key='symbol_search_input',
                help="シンボル名で検索できます"
            )
            st.session_state.symbol_search = search_query
            if search_query:
                filtered_symbols = [s for s in filtered_symbols if search_query.upper() in s.upper()]
            
            # 検索結果が少ない場合のみボタン表示
            if search_query and len(filtered_symbols) <= 10 and len(filtered_symbols) > 0:
                st.markdown("**検索結果（クリックで選択）:**")
                cols_per_row = 4
                for i in range(0, len(filtered_symbols), cols_per_row):
                    row_symbols = filtered_symbols[i:i+cols_per_row]
                    row_cols = st.columns(len(row_symbols))
                    for col_idx, symbol in enumerate(row_symbols):
                        with row_cols[col_idx]:
                            is_selected = symbol == st.session_state.config.get('asset')
                            button_type = "primary" if is_selected else "secondary"
                            if st.button(symbol, use_container_width=True, key=f"symbol_btn_{symbol}_noexness", type=button_type):
                                quick_selected = symbol
        
        # クイック選択または通常の選択
        current_asset = st.session_state.config.get('asset', filtered_symbols[0] if filtered_symbols else asset_options[0])
        
        # クイック選択が行われた場合
        if quick_selected:
            # EXNESS接続時は、利用可能なシンボルリストから適切なシンボルを検索
            if categorized_symbols:
                # 利用可能なシンボルリストから検索
                found_symbol = None
                for cat_symbols in categorized_symbols.values():
                    for sym_info in cat_symbols:
                        sym_name = sym_info['name']
                        # 標準名（EURUSD）またはMT5名（EURUSDm）のいずれかに一致
                        if sym_name == quick_selected or sym_name == f"{quick_selected}m":
                            found_symbol = sym_name
                            break
                    if found_symbol:
                        break
                
                if found_symbol:
                    current_asset = found_symbol
                    st.session_state.config['asset'] = found_symbol
                    st.rerun()
                elif quick_selected in filtered_symbols or quick_selected in asset_options:
                    current_asset = quick_selected
                    st.session_state.config['asset'] = quick_selected
                    st.rerun()
            elif quick_selected in filtered_symbols or quick_selected in asset_options:
                current_asset = quick_selected
                st.session_state.config['asset'] = quick_selected
                st.rerun()
        
        # 現在のアセットがフィルタ後のリストにない場合
        if current_asset not in filtered_symbols:
            if filtered_symbols:
                current_asset = filtered_symbols[0]
            else:
                filtered_symbols.append(current_asset)
        
        # モーダルの開閉状態を管理
        if 'symbol_modal_open' not in st.session_state:
            st.session_state.symbol_modal_open = False
        
        # シンボル名を整形して表示（例: EURUSD → EUR/USD, EURUSDm → EUR/USD）
        def format_symbol_name(symbol):
            # 既にスラッシュが含まれている場合はそのまま
            if '/' in symbol:
                return symbol
            
            # 6文字の通貨ペア（例: EURUSD）を EUR/USD に変換
            if len(symbol) == 6 and symbol.isalpha():
                return f"{symbol[:3]}/{symbol[3:]}"
            
            # 7文字で末尾が 'm' の場合（例: EURUSDm → EUR/USD）
            if len(symbol) == 7 and symbol[-1].lower() == 'm' and symbol[:6].isalpha():
                return f"{symbol[:3]}/{symbol[3:6]}"
            
            # その他はそのまま
            return symbol
        
        # メインの選択UI（リストボックス + 選択ボタン）
        if filtered_symbols:
            # 表示用のラベルを作成
            symbol_options = []
            symbol_labels = {}
            for sym in filtered_symbols:
                label = format_symbol_name(sym)
                symbol_options.append(sym)
                symbol_labels[sym] = label
            
            # リストボックスと選択ボタンを横並びに配置
            col_selectbox, col_button = st.columns([3, 1])
            
            with col_selectbox:
                # リストボックスで選択（読み取り専用風に表示）
                asset = st.selectbox(
                    "📋 シンボルを選択",
                    options=symbol_options,
                    index=symbol_options.index(current_asset) if current_asset in symbol_options else 0,
                    format_func=lambda x: symbol_labels.get(x, x),
                    help="「選択」ボタンからモーダルで選択できます",
                    key='asset_selector',
                    disabled=False  # リストボックスからも選択可能
                )
            
            with col_button:
                st.write("")  # 垂直方向の位置合わせ
                st.write("")  # 垂直方向の位置合わせ
                if st.button("🔍 選択", use_container_width=True, key="open_symbol_modal"):
                    st.session_state.symbol_modal_open = True
                    st.rerun()
            
            # モーダル表示（展開可能なセクションとして実装）
            if st.session_state.symbol_modal_open:
                with st.expander("📋 シンボル選択モーダル", expanded=True):
                    st.markdown("### 💱 シンボルを選択")
                    
                    # モーダル内の検索とカテゴリフィルタ
                    modal_col1, modal_col2 = st.columns([2, 1])
                    
                    with modal_col1:
                        modal_search = st.text_input(
                            "🔍 検索",
                            value=st.session_state.get('symbol_search', ''),
                            placeholder="例: EUR, BTC, USD...",
                            key='modal_symbol_search',
                            help="シンボル名で検索"
                        )
                        st.session_state.symbol_search = modal_search
                    
                    modal_category = None
                    with modal_col2:
                        if categorized_symbols:
                            modal_category = st.selectbox(
                                "📂 カテゴリ",
                                options=category_options,
                                index=category_options.index(st.session_state.selected_category) if st.session_state.selected_category in category_options else 0,
                                key='modal_category_selector'
                            )
                            st.session_state.selected_category = modal_category
                    
                    # モーダル内のシンボル一覧（カテゴリと検索でフィルタ）
                    if categorized_symbols:
                        # カテゴリでフィルタ
                        if modal_category == 'すべて':
                            modal_symbols_to_show = asset_options.copy()
                        else:
                            selected_cat_key = None
                            for cat, label in category_labels.items():
                                if label == modal_category:
                                    selected_cat_key = cat
                                    break
                            
                            if selected_cat_key and selected_cat_key in categorized_symbols:
                                modal_symbols_to_show = [sym['name'] for sym in categorized_symbols[selected_cat_key]]
                            else:
                                modal_symbols_to_show = asset_options.copy()
                        
                        # 検索でフィルタ
                        if modal_search:
                            modal_symbols_to_show = [s for s in modal_symbols_to_show if modal_search.upper() in s.upper()]
                        
                        modal_filtered = modal_symbols_to_show
                    else:
                        # EXNESS未接続時
                        modal_filtered = filtered_symbols.copy()
                        if modal_search:
                            modal_filtered = [s for s in modal_filtered if modal_search.upper() in s.upper()]
                    
                    # シンボル一覧をグリッド表示（ボタン形式）
                    if modal_filtered:
                        st.markdown("**シンボル一覧（クリックで選択）:**")
                        cols_per_row = 5
                        selected_in_modal = None
                        
                        for i in range(0, len(modal_filtered), cols_per_row):
                            row_symbols = modal_filtered[i:i+cols_per_row]
                            row_cols = st.columns(len(row_symbols))
                            for col_idx, symbol in enumerate(row_symbols):
                                with row_cols[col_idx]:
                                    is_selected = symbol == current_asset
                                    button_type = "primary" if is_selected else "secondary"
                                    if st.button(
                                        format_symbol_name(symbol),
                                        use_container_width=True,
                                        key=f"modal_symbol_btn_{symbol}",
                                        type=button_type
                                    ):
                                        selected_in_modal = symbol
                        
                        # モーダル内でシンボルが選択された場合
                        if selected_in_modal:
                            st.session_state.config['asset'] = selected_in_modal
                            st.session_state.symbol_modal_open = False
                            st.rerun()
                        
                        # 閉じるボタン
                        st.markdown("---")
                        if st.button("❌ 閉じる", use_container_width=True, key="close_symbol_modal"):
                            st.session_state.symbol_modal_open = False
                            st.rerun()
                    else:
                        st.info("該当するシンボルがありません")
        else:
            # フィルタ結果が空の場合
            asset = current_asset
            st.warning("シンボルが見つかりません。検索条件を変更してください。")
        
        # 選択されたシンボルの情報を表示（MetaTrader5風）
        if exness_symbols_info and asset in exness_symbols_info:
            symbol_info = exness_symbols_info[asset]
            info_cols = st.columns(3)
            with info_cols[0]:
                st.caption(f"📊 カテゴリ: {symbol_info.get('category', 'N/A')}")
            with info_cols[1]:
                st.caption(f"💰 1ロット: ${symbol_info.get('lot_size_usd', 100000):,.0f}")
            with info_cols[2]:
                st.caption(f"📏 最小ロット: {symbol_info.get('volume_min', 0.01)}")
        
        trade_duration = st.slider("取引時間（分）", 1, 60, st.session_state.config.get('trade_duration', 1))
        
        # ロット単位での入力（EXNESSスタイル）
        col1, col2 = st.columns(2)
        with col1:
            # ロット数入力
            lot_size_input = st.number_input(
                "取引量（ロット）",
                min_value=0.01,
                max_value=100.0,
                value=float(st.session_state.config.get('lot_size', 0.01)),
                step=0.01,
                format="%.2f",
                help="EXNESSではロット単位で取引します（例: 0.01ロット = マイクロロット）"
            )
            st.session_state.config['lot_size'] = lot_size_input
        
        with col2:
            # 選択したシンボルの1ロット情報を表示
            if exness_symbols_info and asset in exness_symbols_info:
                symbol_info = exness_symbols_info[asset]
                lot_size_usd = symbol_info.get('lot_size_usd', 100000)
                current_leverage = st.session_state.config.get('leverage', 30)
                # ロット数から投資額を計算: 投資額 = (ロット数 × 1ロットの金額) / レバレッジ
                calculated_investment = (lot_size_input * lot_size_usd) / current_leverage
                st.metric(
                    "必要証拠金（概算）",
                    f"${calculated_investment:,.2f}",
                    help=f"計算式: ({lot_size_input}ロット × ${lot_size_usd:,.2f}) / {current_leverage}x"
                )
            else:
                # デフォルト計算（1ロット = $100,000と仮定）
                default_lot_size = 100000
                current_leverage = st.session_state.config.get('leverage', 30)
                calculated_investment = (lot_size_input * default_lot_size) / current_leverage
                st.metric(
                    "必要証拠金（概算）",
                    f"${calculated_investment:,.2f}",
                    help=f"計算式: ({lot_size_input}ロット × $100,000) / {current_leverage}x"
                )
        
        # 内部的な投資額を計算（後で使用）
        if exness_symbols_info and asset in exness_symbols_info:
            symbol_info = exness_symbols_info[asset]
            lot_size_usd = symbol_info.get('lot_size_usd', 100000)
            current_leverage = st.session_state.config.get('leverage', 30)
            initial_investment = (lot_size_input * lot_size_usd) / current_leverage
        else:
            default_lot_size = 100000
            current_leverage = st.session_state.config.get('leverage', 30)
            initial_investment = (lot_size_input * default_lot_size) / current_leverage
        
        # 投資額を設定に保存（後方互換性のため）
        st.session_state.config['initial_investment'] = initial_investment
        
        # 口座残高入力
        # ボット実行中でEXNESS接続時は、ボットから取得した残高を使用
        current_balance = st.session_state.config.get('account_balance', 1000)
        if st.session_state.bot and st.session_state.bot.price_fetcher.using_exness:
            # ボットが実行中でEXNESS接続時は、リスク管理から残高を取得
            # 残高を同期してから表示
            if hasattr(st.session_state.bot, '_sync_account_balance'):
                st.session_state.bot._sync_account_balance()
            current_balance = st.session_state.bot.risk_manager.account_balance
            st.session_state.config['account_balance'] = current_balance
            # 残高が更新されたことを表示
            st.info(f"💰 現在の残高: ${current_balance:,.2f} (EXNESSから自動取得)")
        
        # 残高をfloat型で表示（小数点以下も表示）
        account_balance = st.number_input(
            "口座残高（USD）", 
            100.0, 
            1_000_000.0, 
            float(current_balance), 
            step=100.0,
            format="%.2f",
            help="EXNESS接続時は「🔄 EXNESS残高を同期」ボタンで自動更新できます。ボット実行中は自動同期されます。"
        )
        leverage = st.number_input("ベースレバレッジ", 1, 1000, int(st.session_state.config.get('leverage', 30)))
        
        # リスク管理設定
        st.subheader("リスク管理")
        max_loss_per_day = st.number_input("1日の最大損失（USD）", 1, 100000, st.session_state.config.get('risk_management', {}).get('max_loss_per_day', 50), step=100)
        stop_loss = st.slider("ストップロス（%）", 0.5, 10.0, float(st.session_state.config.get('risk_management', {}).get('stop_loss_percentage', 2.0)), 0.1)
        take_profit = st.slider("利益確定（%）", 0.5, 20.0, float(st.session_state.config.get('risk_management', {}).get('take_profit_percentage', 3.0)), 0.1)
        
        # 予測設定
        st.subheader("予測設定")
        min_confidence_percent = st.slider("最小信頼度（%）", 0, 100, int(st.session_state.config.get('trading_logic', {}).get('min_confidence', 0.6) * 100), 5)
        min_confidence = min_confidence_percent / 100.0
        prediction_minutes = st.slider(
            "予測期間（分）",
            0.5,
            30.0,
            float(st.session_state.config.get('prediction', {}).get('prediction_minutes', 5.0)),
            0.5
        )

        # シミュレーション設定（データソースがsimulationの場合のみ表示）
        if data_source == 'simulation':
            st.subheader("シミュレーション設定")
            volatility = st.slider(
                "価格変動倍率（ボラティリティ）",
                0.5,
                10.0,
                float(st.session_state.config.get('simulation_volatility', 3.0)),
                0.5,
                help="1.0 = 標準、3.0 = 3倍の変動、5.0 = 5倍の変動。テスト用に大きな変動を見たい場合は高めに設定してください。"
            )
            st.session_state.config['simulation_volatility'] = volatility
            st.info(f"💡 現在の設定: {volatility}x の価格変動\n\n"
                   f"**推奨設定:**\n"
                   f"- テスト用（大きな変動）: 3.0 - 5.0\n"
                   f"- 標準: 1.0 - 2.0\n"
                   f"- 低変動: 0.5 - 1.0")
        
        # 設定を更新
        config_changed = False
        if st.session_state.config.get('asset') != asset:
            config_changed = True
        if st.session_state.config.get('trade_duration') != trade_duration:
            config_changed = True
        if st.session_state.config.get('lot_size') != lot_size_input:
            config_changed = True
        if st.session_state.config.get('account_balance') != float(account_balance):
            config_changed = True
        if st.session_state.config.get('leverage') != float(leverage):
            config_changed = True
        
        st.session_state.config['asset'] = asset
        st.session_state.config['trade_duration'] = trade_duration
        st.session_state.config['initial_investment'] = initial_investment
        st.session_state.config['lot_size'] = lot_size_input  # ロット数を保存
        st.session_state.config['account_balance'] = float(account_balance)
        st.session_state.config['leverage'] = float(leverage)
        # simulation_volatilityは既に上で設定済み（simulationの場合のみ）
        if 'risk_management' not in st.session_state.config:
            st.session_state.config['risk_management'] = {}
        if st.session_state.config['risk_management'].get('max_loss_per_day') != max_loss_per_day:
            config_changed = True
        if st.session_state.config['risk_management'].get('stop_loss_percentage') != stop_loss:
            config_changed = True
        if st.session_state.config['risk_management'].get('take_profit_percentage') != take_profit:
            config_changed = True
        st.session_state.config['risk_management']['max_loss_per_day'] = max_loss_per_day
        st.session_state.config['risk_management']['stop_loss_percentage'] = stop_loss
        st.session_state.config['risk_management']['take_profit_percentage'] = take_profit
        if 'trading_logic' not in st.session_state.config:
            st.session_state.config['trading_logic'] = {}
        if st.session_state.config['trading_logic'].get('min_confidence') != min_confidence:
            config_changed = True
        st.session_state.config['trading_logic']['min_confidence'] = min_confidence
        if 'prediction' not in st.session_state.config:
            st.session_state.config['prediction'] = {}
        if st.session_state.config['prediction'].get('prediction_minutes') != prediction_minutes:
            config_changed = True
        st.session_state.config['prediction']['prediction_minutes'] = prediction_minutes
        
        # 設定が変更された場合は自動保存
        if config_changed:
            _persist_current_state()
        
        st.markdown("---")
        
        # ボット制御
        st.subheader("ボット制御")
        if st.button("▶️ ボット開始", disabled=st.session_state.is_running):
            if not st.session_state.is_running:
                # 遅延インポート（タイムアウト対策）
                from Exness_bot.config import LOG_CONFIG
                from Exness_bot.trading_bot import TradingBot
                bot_config = {
                    'TRADING_CONFIG': copy.deepcopy(st.session_state.config),
                    'LOG_CONFIG': LOG_CONFIG
                }
                bot = TradingBot(bot_config)
                if st.session_state.persisted_state:
                    _restore_bot_state(bot, st.session_state.persisted_state)
                st.session_state.bot = bot
                st.session_state.is_running = True
                st.session_state.bot_thread = threading.Thread(target=_run_bot_thread, args=(bot,), daemon=True)
                st.session_state.bot_thread.start()
                _persist_current_state()
                st.success("ボットを開始しました")
                st.rerun()
        
        if st.button("⏹️ ボット停止", disabled=not st.session_state.is_running):
            if st.session_state.is_running and st.session_state.bot:
                st.session_state.bot.stop()
                st.session_state.is_running = False
                bot_thread = st.session_state.get('bot_thread')
                if bot_thread and bot_thread.is_alive():
                    bot_thread.join(timeout=1)
                st.session_state.bot = None
                st.session_state.bot_thread = None
                _persist_current_state()
                st.success("ボットを停止しました")
                st.rerun()
    
    risk_status = _get_risk_snapshot()
    
    # メインコンテンツ
    leverage_display = float(risk_status.get('current_leverage', st.session_state.config.get('leverage', 30.0)))
    used_margin = float(risk_status.get('used_margin', 0.0))
    available_margin = float(risk_status.get('available_margin', st.session_state.config.get('account_balance', 0.0) - used_margin))
    last_required_margin = float(risk_status.get('last_required_margin', 0.0))
    daily_stats = st.session_state.bot.daily_stats if st.session_state.bot else _default_daily_stats()
    total_trades = daily_stats.get('total_trades', 0)
    winning = daily_stats.get('winning_trades', 0)
    losing = daily_stats.get('losing_trades', 0)
    win_rate = (winning / (winning + losing) * 100) if (winning + losing) > 0 else 0
    profit = daily_stats.get('total_profit', 0)
    loss = daily_stats.get('total_loss', 0)
    net = profit - loss

    top_cols = st.columns(6)
    with top_cols[0]:
        status = "🟢 実行中" if st.session_state.is_running else "🔴 停止中"
        st.metric("ステータス", status)
    with top_cols[1]:
        st.metric("総取引数", total_trades)
    with top_cols[2]:
        st.metric("勝率", f"{win_rate:.1f}%")
    with top_cols[3]:
        st.metric("純利益", f"${net:.2f}")
    with top_cols[4]:
        st.metric("適用レバレッジ", f"{leverage_display:.1f}x")
    with top_cols[5]:
        st.metric("使用証拠金", f"${used_margin:.2f}", f"残り ${available_margin:.2f}")

    if st.session_state.bot:
        data_source_active = "EXNESS API" if st.session_state.bot.price_fetcher.using_exness else "シミュレーション"
    else:
        configured_source = st.session_state.config.get('data_source', 'exness')
        has_credentials = bool(
            (st.session_state.config.get('exness', {}).get('login') and 
             st.session_state.config.get('exness', {}).get('password')) or
            (os.getenv('EXNESS_LOGIN') and os.getenv('EXNESS_PASSWORD'))
        )
        if configured_source == 'exness' and not has_credentials:
            data_source_active = "シミュレーション（認証情報未設定）"
        elif configured_source == 'exness':
            data_source_active = "EXNESS API（準備中）"
        else:
            data_source_active = "シミュレーション"

    sub_cols = st.columns([1, 1, 1.2])
    with sub_cols[0]:
        st.metric("直近必要証拠金", f"${last_required_margin:.2f}")
    with sub_cols[1]:
        st.metric("データソース", data_source_active)
    with sub_cols[2]:
        st.caption("補足: EXNESS marginRate基準")
    
    
    st.markdown("---")
    
    # タブ
    tab1, tab2, tab3, tab4, tab5 = st.tabs(["📊 ダッシュボード", "📈 価格分析", "📋 取引履歴", "📝 ログ", "⚙️ 詳細設定"])
    
    with tab1:
        st.subheader("取引統計")
        
        if st.session_state.bot:
            stats = st.session_state.bot.daily_stats
            
            # データのハッシュを計算して変更を検知
            stats_hash = hash((
                stats.get('total_trades', 0),
                stats.get('winning_trades', 0),
                stats.get('losing_trades', 0),
                stats.get('total_profit', 0),
                stats.get('total_loss', 0)
            ))
            
            # データが変更された場合のみ更新
            if 'last_stats_hash' not in st.session_state:
                st.session_state.last_stats_hash = None
            
            col1, col2 = st.columns(2)
            
            with col1:
                st.write("**取引統計**")
                total_trades = stats.get('total_trades', 0)
                winning_trades = stats.get('winning_trades', 0)
                losing_trades = stats.get('losing_trades', 0)
                win_rate = (winning_trades / (total_trades or 1) * 100)
                
                st.markdown(f"""
                - **総取引数**: {total_trades}
                - **勝ち**: {winning_trades}
                - **負け**: {losing_trades}
                - **勝率**: {win_rate:.1f}%
                """)
            
            with col2:
                st.write("**損益統計**")
                total_profit = stats.get('total_profit', 0)
                total_loss = stats.get('total_loss', 0)
                net_profit = total_profit - total_loss
                
                st.markdown(f"""
                - **総利益**: ${total_profit:,.2f}
                - **総損失**: ${total_loss:,.2f}
                - **純利益**: ${net_profit:,.2f}
                """)
            
            # ハッシュを更新
            st.session_state.last_stats_hash = stats_hash
            
            # リスク管理状態
            if st.session_state.bot.risk_manager:
                st.subheader("リスク管理状態")
                risk_status = st.session_state.bot.risk_manager.get_risk_status()
                
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("日次損失", f"${risk_status['daily_loss']:.2f}", f"/ ${risk_status['max_daily_loss']:.2f}")
                with col2:
                    st.metric("残り許容額", f"${risk_status['remaining_capacity']:.2f}")
                with col3:
                    st.metric("連続損失", f"{risk_status['consecutive_losses']}", f"/ {risk_status['max_consecutive_losses']}")
                
                col4, col5, col6 = st.columns(3)
                with col4:
                    st.metric("口座残高", f"${risk_status['account_balance']:,.2f}")
                with col5:
                    st.metric("使用証拠金", f"${risk_status['used_margin']:.2f}", f"残り ${risk_status['available_margin']:.2f}")
                with col6:
                    st.metric("適用レバレッジ", f"{risk_status['current_leverage']:.1f}x")
            
            # アクティブなポジション
            active_positions = _get_active_positions()
            if active_positions:
                st.subheader("アクティブなポジション")
                st.info("💡 **注意**: 既存のポジションのロット数は変更されません。新しいポジションは現在の設定値（ロット数）で作成されます。")
                
                # サーバーログ表示（デバッグ用）
                with st.expander("🔍 自動更新ログ（デバッグ用）", expanded=False):
                    if 'reload_logs' not in st.session_state:
                        st.session_state.reload_logs = []
                    
                    # 最新20件のログを表示
                    if st.session_state.reload_logs:
                        for log_entry in st.session_state.reload_logs[-20:]:
                            st.text(log_entry)
                    else:
                        st.info("ログがまだありません")
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button("🔄 ログを更新", key="refresh_reload_logs"):
                            st.rerun()
                    with col2:
                        if st.button("🗑️ ログをクリア", key="clear_reload_logs"):
                            st.session_state.reload_logs = []
                            st.rerun()
                
                # 自動更新のためのプレースホルダーとローディング表示
                import time
                auto_refresh_placeholder = st.empty()
                loading_placeholder = st.empty()
                
                # 最後の更新時刻を記録（毎回更新）
                current_update_time = time.time()
                if 'positions_last_update' not in st.session_state:
                    st.session_state.positions_last_update = current_update_time
                
                positions_data = []
                
                # 現在価格を取得（全ポジションで共有）
                asset = st.session_state.bot.trading_config.get('asset', '')
                try:
                    current_price = st.session_state.bot.price_fetcher.get_current_price(asset)
                except:
                    current_price = None
                
                for pos in active_positions:
                    lot_size = pos.get('lot_size', 0.01)
                    entry_price = pos.get('entry_price', 0.0)
                    
                    # エントリー時間の表示（タイムゾーン情報も含める）
                    entry_time = pos['entry_time']
                    if isinstance(entry_time, str):
                        try:
                            entry_time = datetime.fromisoformat(entry_time.replace('Z', '+00:00'))
                        except:
                            entry_time = datetime.now()
                    
                    # 経過時間を計算（分単位）
                    if isinstance(entry_time, datetime):
                        elapsed_seconds = (datetime.now() - entry_time).total_seconds()
                        elapsed_minutes = elapsed_seconds / 60
                        elapsed_str = f"{elapsed_minutes:.1f}分"
                    else:
                        elapsed_str = "不明"
                    
                    # タイムゾーン情報がない場合は、システムのローカル時間として表示
                    if isinstance(entry_time, datetime):
                        if entry_time.tzinfo is None:
                            entry_time_str = entry_time.strftime("%Y-%m-%d %H:%M:%S") + " (ローカル時間)"
                        else:
                            entry_time_str = entry_time.strftime("%Y-%m-%d %H:%M:%S %Z")
                    else:
                        entry_time_str = "不明"
                    
                    # 現在価格と損益を計算
                    if current_price is not None:
                        current_price_str = f"${current_price:.5f}"
                        # 損益計算
                        if pos.get('type') == 'BUY':
                            price_change_pct = ((current_price - entry_price) / entry_price) * 100
                        else:  # SELL
                            price_change_pct = ((entry_price - current_price) / entry_price) * 100
                        
                        # ポジションサイズから損益を計算
                        position_size = pos.get('position_size', 0.0)
                        if position_size > 0:
                            profit_loss = (position_size * price_change_pct) / 100
                        else:
                            # 後方互換性: 投資額とレバレッジから計算
                            investment = pos.get('investment', 0.0)
                            leverage = st.session_state.bot.risk_manager.current_leverage
                            position_size = investment * leverage
                            profit_loss = (position_size * price_change_pct) / 100
                        
                        profit_loss_str = f"${profit_loss:+.2f}"
                        price_change_str = f"{price_change_pct:+.2f}%"
                    else:
                        current_price_str = "取得中..."
                        profit_loss_str = "-"
                        price_change_str = "-"
                    
                    positions_data.append({
                        "ID": pos['id'],
                        "資産": pos['asset'],
                        "タイプ": pos['type'],
                        "エントリー価格": f"${entry_price:.5f}",
                        "現在価格": current_price_str,
                        "価格変動": price_change_str,
                        "損益": profit_loss_str,
                        "経過時間": elapsed_str,
                        "取引量（ロット）": f"{lot_size:.2f}",
                        "投資額": f"${pos['investment']:.2f}",
                        "エントリー時間": entry_time_str,
                        "信頼度": f"{pos['confidence']:.2f}"
                    })
                positions_df = pd.DataFrame(positions_data).astype(str)
                
                # データフレームを表示
                with auto_refresh_placeholder.container():
                    st.dataframe(positions_df, use_container_width=True, hide_index=True)
                
                # 最終更新時刻を表示
                with loading_placeholder.container():
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        # 最終更新時刻を表示（時刻形式）
                        last_update_datetime = datetime.fromtimestamp(st.session_state.positions_last_update)
                        if last_update_datetime.tzinfo is None:
                            last_update_str = last_update_datetime.strftime("%Y-%m-%d %H:%M:%S") + " (ローカル時間)"
                        else:
                            last_update_str = last_update_datetime.strftime("%Y-%m-%d %H:%M:%S %Z")
                        st.caption(f"🔄 最終更新: {last_update_str}")
                    with col2:
                        # 手動更新ボタン
                        if st.button("🔄 更新", key="manual_refresh_positions", use_container_width=True):
                            st.session_state.positions_last_update = time.time()
                            # ログに記録
                            log_msg = f"[{datetime.now().strftime('%H:%M:%S')}] 🔄 手動更新実行"
                            if 'reload_logs' not in st.session_state:
                                st.session_state.reload_logs = []
                            st.session_state.reload_logs.append(log_msg)
                            if len(st.session_state.reload_logs) > 50:
                                st.session_state.reload_logs = st.session_state.reload_logs[-50:]
                            st.rerun()
                
                # 更新時刻を記録（リロードが発生していない場合のみ更新）
                if 'last_reload_time' not in st.session_state or st.session_state.last_reload_time is None:
                    st.session_state.positions_last_update = current_update_time
                elif (current_update_time - st.session_state.last_reload_time) >= 3.0:
                    st.session_state.positions_last_update = current_update_time
            else:
                # ボット実行中の場合は、より詳細な情報を表示
                st.subheader("アクティブなポジション")
                st.info("現在アクティブなポジションはありません")
                
                # ポジションが成立しない理由を分析して表示
                reasons = []
                
                # リスク管理チェック
                if st.session_state.bot.risk_manager:
                    risk_status = st.session_state.bot.risk_manager.get_risk_status()
                    if not risk_status.get('can_trade', False):
                        reason_text = "⚠️ **リスク管理により取引が一時停止されています**\n"
                        if risk_status.get('daily_loss', 0) >= risk_status.get('max_daily_loss', 0):
                            reason_text += f"- 日次損失制限に達しています: ${risk_status.get('daily_loss', 0):.2f} / ${risk_status.get('max_daily_loss', 0):.2f}"
                        elif risk_status.get('consecutive_losses', 0) >= risk_status.get('max_consecutive_losses', 0):
                            reason_text += f"- 連続損失制限に達しています: {risk_status.get('consecutive_losses', 0)} / {risk_status.get('max_consecutive_losses', 0)}"
                            if risk_status.get('cooldown_until'):
                                reason_text += f"\n- クールダウン中: {risk_status.get('cooldown_until')}まで待機"
                        else:
                            reason_text += "- リスク管理により取引がブロックされています"
                        reasons.append(reason_text)
                
                # 最大ポジション数チェック
                max_positions = st.session_state.bot.trading_config.get('trading_logic', {}).get('max_positions', 1)
                current_positions = len(_get_active_positions())
                if current_positions >= max_positions:
                    reasons.append(f"📊 **最大ポジション数に達しています**: {current_positions} / {max_positions}")
                
                # 最新のログから理由を抽出
                if 'logs' in st.session_state and st.session_state.logs:
                    recent_logs = list(reversed(st.session_state.logs[-30:]))  # 最新30件
                    
                    # 価格データ取得エラー
                    price_data_errors = [log for log in recent_logs if '十分な価格データが取得できませんでした' in log or '価格データを取得できませんでした' in log]
                    if price_data_errors:
                        reasons.append("📉 **価格データが取得できません**: EXNESS接続またはデータ取得に問題があります")
                    
                    # 信頼度チェック
                    confidence_logs = [log for log in recent_logs if '信頼度が低いため取引をスキップ' in log]
                    if confidence_logs:
                        # 最新の信頼度ログから数値を抽出
                        latest_confidence_log = confidence_logs[0] if confidence_logs else ""
                        confidence_match = re.search(r'(\d+\.\d+) < (\d+\.\d+)', latest_confidence_log)
                        if confidence_match:
                            current_conf = float(confidence_match.group(1))
                            min_conf = float(confidence_match.group(2))
                            reasons.append(f"📊 **信頼度が低い**: {current_conf:.2%} < {min_conf:.2%} (最小信頼度)")
                    
                    # HOLDシグナル
                    hold_logs = [log for log in recent_logs if 'HOLDシグナル' in log or '分析結果: HOLD' in log]
                    if hold_logs:
                        # 最新の分析結果を取得
                        analysis_logs = [log for log in recent_logs if '分析結果:' in log]
                        if analysis_logs:
                            latest_analysis = analysis_logs[0]
                            reasons.append(f"🟡 **HOLDシグナル**: {latest_analysis.split('分析結果:')[1].strip() if '分析結果:' in latest_analysis else '取引シグナルなし'}")
                    
                    # 投資額/証拠金エラー
                    investment_errors = [log for log in recent_logs if '投資額/証拠金がリスク制限を超えています' in log or '投資額が無効です' in log]
                    if investment_errors:
                        reasons.append("💰 **投資額/証拠金の問題**: リスク制限を超えているか、投資額が無効です")
                    
                    # EXNESS接続エラー
                    exness_errors = [log for log in recent_logs if 'EXNESS接続' in log and ('失敗' in log or 'エラー' in log)]
                    if exness_errors:
                        reasons.append("🔌 **EXNESS接続エラー**: MT5への接続に問題があります")
                
                # 理由を表示
                if reasons:
                    st.markdown("### ❓ ポジションが成立しない理由")
                    for i, reason in enumerate(reasons, 1):
                        st.markdown(f"{i}. {reason}")
                else:
                    # 理由が特定できない場合、最新の分析結果を表示
                    if 'logs' in st.session_state and st.session_state.logs:
                        recent_logs = list(reversed(st.session_state.logs[-10:]))
                        analysis_logs = [log for log in recent_logs if '分析結果:' in log]
                        if analysis_logs:
                            st.info(f"最新の分析結果: {analysis_logs[0]}")
                        else:
                            st.info("取引条件を満たすシグナルがまだ検出されていません。しばらくお待ちください。")
                
                # ボットの状態を表示（デバッグ情報）
                with st.expander("🔍 ボット状態の詳細", expanded=False):
                    st.write("**ボット実行状態:**")
                    st.write(f"- 実行中: {st.session_state.bot.is_running}")
                    st.write(f"- アクティブポジション数: {len(_get_active_positions())}")
                    
                    # リスク管理状態
                    if st.session_state.bot.risk_manager:
                        risk_status = st.session_state.bot.risk_manager.get_risk_status()
                        st.write("**リスク管理状態:**")
                        st.write(f"- 取引可能: {risk_status.get('can_trade', False)}")
                        st.write(f"- 日次損失: ${risk_status.get('daily_loss', 0):.2f} / ${risk_status.get('max_daily_loss', 0):.2f}")
                        st.write(f"- 連続損失: {risk_status.get('consecutive_losses', 0)} / {risk_status.get('max_consecutive_losses', 0)}")
                        st.write(f"- 利用可能証拠金: ${risk_status.get('available_margin', 0):.2f}")
                    
                    # 取引設定
                    st.write("**取引設定:**")
                    asset = st.session_state.bot.trading_config.get('asset', 'N/A')
                    min_confidence = st.session_state.bot.trading_config.get('trading_logic', {}).get('min_confidence', 0.6)
                    max_positions = st.session_state.bot.trading_config.get('trading_logic', {}).get('max_positions', 1)
                    investment = st.session_state.bot.trading_config.get('initial_investment', 10)
                    st.write(f"- 資産: {asset}")
                    st.write(f"- 最小信頼度: {min_confidence:.2%}")
                    st.write(f"- 最大ポジション数: {max_positions}")
                    st.write(f"- 初期投資額: ${investment:.2f}")
                    
                    # データソース
                    data_source = "EXNESS API" if st.session_state.bot.price_fetcher.using_exness else "シミュレーション"
                    st.write(f"- データソース: {data_source}")
                    
                    # 最新のログから取引関連の情報を表示
                    if 'logs' in st.session_state and st.session_state.logs:
                        recent_logs = list(reversed(st.session_state.logs[-20:]))  # 最新20件
                        trading_logs = [log for log in recent_logs if any(keyword in log for keyword in ['取引', 'シグナル', '分析結果', '信頼度', 'リスク管理', 'HOLD', 'スキップ'])]
                        if trading_logs:
                            st.write("**最新の取引ログ:**")
                            for log in trading_logs[:10]:  # 最新10件
                                st.text(log)

            # --- 追加: 最近の取引履歴（最新20件）をダッシュボードに表示 ---
            recent_history = _get_trade_history()
            st.subheader("最近の取引履歴（最新20件）")
            if recent_history:
                # 最新20件を取得（新しい順）
                recent_history_display = []
                for trade in list(reversed(recent_history[-20:])):
                    entry_time = trade['entry_time']
                    if isinstance(entry_time, str):
                        entry_time = _parse_datetime(entry_time) or datetime.now()
                    exit_time = trade.get('exit_time')
                    if isinstance(exit_time, str):
                        exit_time = _parse_datetime(exit_time)
                    recent_history_display.append({
                        "ID": trade['position_id'],
                        "資産": trade['asset'],
                        "タイプ": trade['type'],
                        "エントリー価格": f"${trade['entry_price']:.5f}",
                        "決済価格": f"${trade['exit_price']:.5f}" if exit_time else "-",
                        "価格変動": f"{trade['price_change']:.2f}%",
                        "損益": f"${trade['profit_loss']:.2f}",
                        "エントリー時間": entry_time.strftime("%Y-%m-%d %H:%M:%S"),
                        "決済時間": exit_time.strftime("%Y-%m-%d %H:%M:%S") if exit_time else "",
                        "取引時間(分)": f"{trade.get('duration', 0):.2f}"
                    })
                recent_history_df = pd.DataFrame(recent_history_display).astype(str)
                st.dataframe(recent_history_df, use_container_width=True, hide_index=True)
            else:
                st.info("取引履歴はまだありません。")
        else:
            st.info("ボットが開始されていません。サイドバーからボットを開始してください。")
    
    with tab2:
        st.subheader("価格分析")
        
        asset = st.session_state.config.get('asset', 'EURUSD')
        
        # 価格データを取得
        from Exness_bot.price_fetcher import PriceFetcher
        price_fetcher = PriceFetcher({
            'TRADING_CONFIG': st.session_state.config,
            'EXNESS_CONFIG': st.session_state.config.get('exness')
        })
        price_data = price_fetcher.get_recent_prices(asset, 100)
        
        if not price_data.empty:
            # 価格チャート
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=price_data['timestamp'],
                y=price_data['close'],
                mode='lines',
                name='価格',
                line=dict(color='blue', width=2)
            ))
            fig.update_layout(
                title=f"{asset} 価格チャート",
                xaxis_title="時間",
                yaxis_title="価格",
                height=400,
                hovermode='x unified'
            )
            st.plotly_chart(fig, width="stretch")
            
            # テクニカル分析
            from Exness_bot.technical_analysis import TechnicalAnalyzer
            analyzer = TechnicalAnalyzer(st.session_state.config)
            analysis = analyzer.analyze(price_data)
            
            col1, col2, col3 = st.columns(3)
            with col1:
                signal_emoji = "🟢" if analysis['signal'] == 'BUY' else "🔴" if analysis['signal'] == 'SELL' else "🟡"
                st.metric("シグナル", f"{signal_emoji} {analysis['signal']}")
            with col2:
                st.metric("信頼度", f"{analysis['confidence']:.2%}")
            with col3:
                st.metric("現在価格", f"${analysis['current_price']:.5f}")
            
            # 指標の詳細
            if 'indicators' in analysis:
                st.write("**指標サマリー**")
                indicators_data = {
                    "指標": ["買いシグナル", "売りシグナル", "保留"],
                    "数": [
                        analysis['indicators']['buy_signals'],
                        analysis['indicators']['sell_signals'],
                        analysis['indicators']['hold_signals']
                    ]
                }
                indicators_df = pd.DataFrame(indicators_data).astype(str)
                st.dataframe(indicators_df, use_container_width=True, hide_index=True)
        else:
            st.warning("価格データを取得できませんでした")
    
    with tab3:
        st.subheader("取引履歴")
        
        history = _get_trade_history()
        if history:
            csv_rows = []
            display_rows = []
            for idx, trade in enumerate(history):
                entry_time = trade['entry_time']
                if isinstance(entry_time, str):
                    entry_time = _parse_datetime(entry_time) or datetime.now()
                exit_time = trade.get('exit_time')
                if isinstance(exit_time, str):
                    exit_time = _parse_datetime(exit_time)
                csv_rows.append({
                    "ID": trade['position_id'],
                    "資産": trade['asset'],
                    "タイプ": trade['type'],
                    "エントリー価格": trade['entry_price'],
                    "決済価格": trade['exit_price'],
                    "投資額": trade['investment'],
                    "価格変動(%)": trade['price_change'],
                    "損益(USD)": trade['profit_loss'],
                    "エントリー時間": entry_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "決済時間": exit_time.strftime("%Y-%m-%d %H:%M:%S") if exit_time else ""
                })
                if idx >= len(history) - 50:
                    display_rows.append({
                        "ID": trade['position_id'],
                        "資産": trade['asset'],
                        "タイプ": trade['type'],
                        "エントリー価格": f"${trade['entry_price']:.5f}",
                        "決済価格": f"${trade['exit_price']:.5f}",
                        "投資額": f"${trade['investment']:.2f}",
                        "価格変動": f"{trade['price_change']:.2f}%",
                        "損益": f"${trade['profit_loss']:.2f}",
                        "時間": entry_time.strftime("%Y-%m-%d %H:%M:%S")
                    })
            
            csv_df = pd.DataFrame(csv_rows)
            display_df = pd.DataFrame(display_rows).astype(str)
            
            download_col, reset_col = st.columns([3, 2])
            with download_col:
                csv_data = csv_df.to_csv(index=False).encode('utf-8-sig')
                download_label = "取引履歴をCSVダウンロード"
                if st.session_state.get("download_session_id"):
                    download_label += f"（確認コード: {st.session_state.download_session_id}）"
                downloaded = st.download_button(
                    download_label,
                    csv_data,
                    file_name=f"trading_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime="text/csv",
                    disabled=csv_df.empty,
                    key="download_history_btn"
                )
                if downloaded:
                    st.session_state.history_downloaded = True
                    st.session_state.history_downloaded_count = len(history)
                    st.session_state.current_history_length = len(history)
                    st.session_state.download_session_id = datetime.now().strftime("%Y%m%d%H%M%S")
                    st.session_state.download_verified = False
                    st.session_state.verify_input = ""
                    st.success("取引履歴をダウンロードしました。")
                info_placeholder = st.empty()
                if st.session_state.get("download_session_id") and st.session_state.history_downloaded:
                    info_placeholder.markdown(
                        f"**確認コード:** `{st.session_state.download_session_id}` をコピーし、下の入力欄に貼り付けてください。"
                    )
                else:
                    info_placeholder.markdown("CSVをダウンロードすると確認コードが表示されます。")

                st.session_state.setdefault("verify_input", "")
                verify_required = (
                    len(history) > 0 and
                    st.session_state.history_downloaded and
                    st.session_state.history_downloaded_count == len(history)
                )
                code = st.text_input(
                    "確認コードを入力してください",
                    value=st.session_state.verify_input,
                    placeholder=st.session_state.download_session_id or "ダウンロード後に表示されます",
                    disabled=not verify_required or st.session_state.download_verified,
                    key="verify_code_input",
                    label_visibility="collapsed"
                )
                info_placeholder2 = st.empty()
                if st.session_state.history_downloaded and st.session_state.get("download_session_id"):
                    info_placeholder2.caption("CSVダウンロード直後に表示された確認コードを入力してください。")
                else:
                    info_placeholder2.empty()
                st.session_state.verify_input = code
                if verify_required and not st.session_state.download_verified:
                    if code and st.session_state.download_session_id:
                        if code == st.session_state.download_session_id:
                            st.session_state.download_verified = True
                            st.success("確認コードを認証しました。")
                        else:
                            st.warning("確認コードが一致しません。")
                elif not verify_required:
                    st.session_state.download_verified = False
            with reset_col:
                reset_disabled = (
                    len(history) == 0 or
                    not st.session_state.download_verified or
                    st.session_state.history_downloaded_count != len(history)
                )
                if st.button("取引履歴をリセット", disabled=reset_disabled):
                    _clear_trade_history()
                    st.success("取引履歴をリセットしました。")
                    st.rerun()
                if not st.session_state.history_downloaded:
                    st.caption("最新の取引履歴をCSVダウンロードするとリセットできます。")
                elif st.session_state.history_downloaded_count != len(history):
                    st.caption("新しい取引が追加されています。再度CSVをダウンロードしてください。")
                elif not st.session_state.download_verified:
                    st.caption("CSVダウンロード直後に表示された確認コードを入力してください。")
            
            st.dataframe(display_df, use_container_width=True, hide_index=True)
            
            # 損益チャート
            if len(history) > 0:
                cumulative_profit = []
                cumulative = 0
                for trade in history:
                    cumulative += trade['profit_loss']
                    cumulative_profit.append(cumulative)
                
                fig = go.Figure()
                fig.add_trace(go.Scatter(
                    y=cumulative_profit,
                    mode='lines+markers',
                    name='累積損益',
                    line=dict(color='green' if cumulative_profit[-1] > 0 else 'red', width=2)
                ))
                fig.update_layout(
                    title="累積損益チャート",
                    xaxis_title="取引数",
                    yaxis_title="損益（USD）",
                    height=400
                )
                st.plotly_chart(fig, width="stretch")
        else:
            st.info("取引履歴がありません")
    
    with tab4:
        st.subheader("ログ")
        
        # ログの表示
        if 'logs' in st.session_state and st.session_state.logs:
            # ログを逆順で表示（最新が上）
            logs_to_display = list(reversed(st.session_state.logs[-200:]))  # 最新200件を表示
            
            # ログ表示エリア
            log_text = "\n".join(logs_to_display)
            st.text_area(
                "ログ出力",
                value=log_text,
                height=500,
                disabled=True,
                key="log_display"
            )
            
            # ログ操作ボタン
            col1, col2 = st.columns(2)
            with col1:
                if st.button("🔄 ログを更新"):
                    st.rerun()
            with col2:
                if st.button("🗑️ ログをクリア"):
                    st.session_state.logs = []
                    st.success("ログをクリアしました")
                    st.rerun()
            
            # ログ統計
            if st.session_state.logs:
                error_count = sum(1 for log in st.session_state.logs if "🔴" in log)
                warning_count = sum(1 for log in st.session_state.logs if "⚠️" in log)
                info_count = sum(1 for log in st.session_state.logs if "ℹ️" in log)
                
                st.caption(f"総ログ数: {len(st.session_state.logs)} | "
                          f"エラー: {error_count} | "
                          f"警告: {warning_count} | "
                          f"情報: {info_count}")
        else:
            st.info("ログがまだありません。ボットを開始するとログが表示されます。")
    
    with tab5:
        st.subheader("詳細設定")
        
        # リスク管理設定
        st.markdown("### リスク管理設定")
        detailed_max_loss = st.number_input(
            "1日の最大損失（USD）",
            min_value=1,
            max_value=100000,
            value=int(st.session_state.config.get('risk_management', {}).get('max_loss_per_day', 50)),
            step=100,
            help="1日に許容する最大損失額を設定します。この値を超えると取引が自動的に停止します。"
        )
        st.session_state.config.setdefault('risk_management', {})['max_loss_per_day'] = detailed_max_loss
        
        # 連続損失設定
        max_consecutive_losses = st.number_input(
            "最大連続損失回数",
            min_value=1,
            max_value=100,
            value=int(st.session_state.config.get('risk_management', {}).get('max_consecutive_losses', 3)),
            step=1,
            help="連続して損失が発生した場合、この回数に達すると取引が自動的に停止します。クールダウン期間後に再開されます。"
        )
        st.session_state.config.setdefault('risk_management', {})['max_consecutive_losses'] = max_consecutive_losses
        
        # 連続損失後のクールダウン時間
        loss_cooldown_minutes = st.number_input(
            "連続損失後のクールダウン時間（分）",
            min_value=1,
            max_value=60,
            value=int(st.session_state.config.get('risk_management', {}).get('loss_cooldown_minutes', 5)),
            step=1,
            help="連続損失制限に達した後、取引を再開するまでの待機時間（分）を設定します。"
        )
        st.session_state.config.setdefault('risk_management', {})['loss_cooldown_minutes'] = loss_cooldown_minutes
        
        # 設定が変更された場合、実行中のボットにも反映
        if st.session_state.bot and st.session_state.bot.risk_manager:
            risk_manager = st.session_state.bot.risk_manager
            risk_manager.max_loss_per_day = detailed_max_loss
            risk_manager.max_consecutive_losses = max_consecutive_losses
            risk_manager.loss_cooldown_minutes = loss_cooldown_minutes
        
        # その他の詳細設定
        st.markdown("### その他の設定")
        with st.expander("全設定をJSON形式で表示"):
            st.json(st.session_state.config)
        
        if st.button("設定をリセット"):
            from Exness_bot.config import TRADING_CONFIG
            st.session_state.config = copy.deepcopy(TRADING_CONFIG)
            st.success("設定をリセットしました")
            st.rerun()
        
        if st.button("設定を保存"):
            _persist_current_state()
            st.success("設定を保存しました")

    _persist_current_state()
    
    # 自動リロード（実行中の場合）
    if st.session_state.is_running:
        import time
        
        # 最後のリロード時刻を記録
        if 'last_auto_reload_time' not in st.session_state:
            st.session_state.last_auto_reload_time = time.time()
        
        # データが変更された場合のみリロード（ちらつきを防ぐ）
        current_stats_hash = None
        current_balance_hash = None
        
        if st.session_state.bot:
            stats = st.session_state.bot.daily_stats
            # 残高もハッシュに含める（残高が変更された場合もUIを更新）
            bot_balance = getattr(st.session_state.bot.risk_manager, 'account_balance', 0.0)
            
            # アクティブポジションの詳細情報をハッシュに含める（価格や損益の変更も検知）
            positions_hash_data = []
            active_positions = _get_active_positions()
            if active_positions:
                # ボットが存在しない可能性もあるため安全に資産と価格を取得
                if st.session_state.bot:
                    asset = st.session_state.bot.trading_config.get('asset', '')
                    try:
                        current_price = st.session_state.bot.price_fetcher.get_current_price(asset)
                    except Exception:
                        current_price = None
                else:
                    current_price = None
                
                for pos in active_positions:
                    # ポジションの基本情報
                    pos_id = pos.get('id', '')
                    entry_price = round(pos.get('entry_price', 0.0), 5)
                    entry_time = pos.get('entry_time')
                    
                    # entry_timeが文字列の場合はdatetimeに変換
                    if isinstance(entry_time, str):
                        try:
                            entry_time = datetime.fromisoformat(entry_time.replace('Z', '+00:00'))
                        except Exception:
                            entry_time = datetime.now()
                    
                    # 経過時間を計算（分単位、小数点以下1桁で丸める）
                    if isinstance(entry_time, datetime):
                        elapsed_minutes = round((datetime.now() - entry_time).total_seconds() / 60, 1)
                    else:
                        elapsed_minutes = 0.0
                    
                    # 現在価格が取得できる場合、損益も計算してハッシュに含める
                    if current_price is not None:
                        if pos.get('type') == 'BUY':
                            price_change = round(((current_price - entry_price) / entry_price) * 100, 2)
                        else:  # SELL
                            price_change = round(((entry_price - current_price) / entry_price) * 100, 2)
                    else:
                        price_change = 0.0
                    
                    # ポジションのハッシュデータ（ID、エントリー価格、現在価格、経過時間、価格変動率）
                    # 経過時間を整数秒で丸めて、より頻繁に更新されるようにする
                    positions_hash_data.append((
                        pos_id,
                        entry_price,
                        round(current_price, 5) if current_price is not None else 0.0,
                        int(elapsed_minutes * 10),  # 0.1分単位で丸める（6秒ごとに変更）
                        round(price_change, 1)  # 0.1%単位で丸める
                    ))
            
            # 統計とポジション情報を含むハッシュを計算
            current_stats_hash = hash((
                stats.get('total_trades', 0),
                stats.get('winning_trades', 0),
                stats.get('losing_trades', 0),
                stats.get('total_profit', 0),
                stats.get('total_loss', 0),
                len(_get_active_positions()),
                tuple(positions_hash_data),  # ポジションの詳細情報を含む
                round(bot_balance, 2)  # 残高も含める（小数点以下2桁で丸める）
            ))
            current_balance_hash = round(bot_balance, 2)
        
        if 'last_rerun_hash' not in st.session_state:
            st.session_state.last_rerun_hash = None
        if 'last_balance_hash' not in st.session_state:
            st.session_state.last_balance_hash = None
        
        # データが変更された場合にリロード
        balance_changed = current_balance_hash is not None and current_balance_hash != st.session_state.last_balance_hash
        data_changed = current_stats_hash != st.session_state.last_rerun_hash
        
        # 一定時間（60秒）経過した場合もリロード（ポジションの更新を確実に反映）
        # ただし、無限ループを防ぐため、最小間隔を設ける
        current_time = time.time()
        time_elapsed = current_time - st.session_state.last_auto_reload_time
        
        # 最小リロード間隔を60秒に設定（1分単位の更新）
        min_reload_interval = 60.0
        time_based_reload = time_elapsed >= min_reload_interval
        
        # リロード条件をチェック
        should_reload = False
        reload_reason = []
        
        # データ変更または残高変更の場合は即座にリロード（ただし、最小間隔を守る）
        if data_changed and time_elapsed >= 5.0:  # データ変更でも5秒間隔を守る
            should_reload = True
            reload_reason.append("データ変更")
        elif balance_changed and time_elapsed >= 5.0:  # 残高変更でも5秒間隔を守る
            should_reload = True
            reload_reason.append("残高変更")
        # 時間ベースのリロードは、60秒間隔を守る
        elif time_based_reload:
            should_reload = True
            reload_reason.append("時間ベース")
        
        if should_reload:
            # リロード前に状態を保存
            st.session_state.last_rerun_hash = current_stats_hash
            if current_balance_hash is not None:
                st.session_state.last_balance_hash = current_balance_hash
            st.session_state.last_auto_reload_time = current_time
            st.session_state.last_reload_time = current_time
            # ポジション更新時刻もリセット（リロードが発生したことを記録）
            st.session_state.positions_last_update = current_time
            
            # デバッグログ（サーバーログとUIログに出力）
            log_message = f"[{datetime.now().strftime('%H:%M:%S')}] 🔄 自動リロード実行: {', '.join(reload_reason)} (経過時間: {time_elapsed:.1f}秒)"
            logger.info(log_message)
            
            # UIログにも追加
            if 'reload_logs' not in st.session_state:
                st.session_state.reload_logs = []
            st.session_state.reload_logs.append(log_message)
            # ログが多すぎないように制限
            if len(st.session_state.reload_logs) > 50:
                st.session_state.reload_logs = st.session_state.reload_logs[-50:]
            
            # リロードを実行（無限ループを防ぐため、条件付き）
            try:
                st.rerun()
            except Exception as e:
                # リロードエラーを無視（既にリロード中の可能性）
                error_message = f"[{datetime.now().strftime('%H:%M:%S')}] ⚠️ リロードエラー: {e}"
                logger.warning(error_message)
                if 'reload_logs' not in st.session_state:
                    st.session_state.reload_logs = []
                st.session_state.reload_logs.append(error_message)
                if len(st.session_state.reload_logs) > 50:
                    st.session_state.reload_logs = st.session_state.reload_logs[-50:]
                pass


# Streamlitは自動的にスクリプトを実行するため、main()を直接呼び出す
# if __name__ == "__main__" ブロックは streamlit run では実行されない
main()

