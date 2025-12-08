"""
EXNESS API接続モジュール

MetaTrader 5 APIを使用してEXNESSのデモ口座/リアル口座から価格データを取得するヘルパー。
"""

from __future__ import annotations

import logging
import os
from threading import Lock
from typing import Dict, Optional
from datetime import datetime, timedelta

import pandas as pd
import time

try:
    import MetaTrader5 as mt5  # type: ignore
except ImportError:  # pragma: no cover - オプション依存
    mt5 = None  # type: ignore

logger = logging.getLogger(__name__)


class EXNESSConfigurationError(RuntimeError):
    """EXNESS接続に必要な設定が不足している場合に送出される例外"""


class EXNESSConnectionError(RuntimeError):
    """EXNESS接続で発生した汎用エラー"""


class EXNESSConnector:
    """EXNESS MetaTrader 5 APIへの接続とデータ取得を担当"""

    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.login = int(self.config.get('login') or os.getenv('EXNESS_LOGIN', '0'))
        self.password = self.config.get('password') or os.getenv('EXNESS_PASSWORD', '')
        self.server = self.config.get('server') or os.getenv('EXNESS_SERVER', 'Exness-Demo')
        self.path = self.config.get('path') or os.getenv('MT5_PATH', '')
        self.max_candles = int(self.config.get('max_candles', 500))
        self.account_type = (self.config.get('account_type') or os.getenv('EXNESS_ACCOUNT_TYPE', 'forex')).lower()
        
        # 資産名のマッピング（MT5形式）
        # アカウントタイプに応じてシンボル名を自動調整
        # Forexアカウント: シンボル名に 'm' サフィックスが付く場合がある（例: USDJPYm）
        # Standardアカウント: 通常のシンボル名（例: USDJPY）
        if self.account_type == 'forex':
            # Forexアカウント用のマッピング（'m' サフィックス付き）
            default_map = {
                'EURUSD': 'EURUSDm',
                'GBPUSD': 'GBPUSDm',
                'USDJPY': 'USDJPYm',
                'AUDUSD': 'AUDUSDm',
                'USDCHF': 'USDCHFm',
                'USDCAD': 'USDCADm',
                'NZDUSD': 'NZDUSDm',
                'GBPJPY': 'GBPJPYm',
                'AUDJPY': 'AUDJPYm',
                'EURJPY': 'EURJPYm',
                'BTCUSD': 'BTCUSD',
                'ETHUSD': 'ETHUSD',
            }
        else:
            # Standardアカウント用のマッピング（通常のシンボル名）
            default_map = {
                'EURUSD': 'EURUSD',
                'GBPUSD': 'GBPUSD',
                'USDJPY': 'USDJPY',
                'AUDUSD': 'AUDUSD',
                'USDCHF': 'USDCHF',
                'USDCAD': 'USDCAD',
                'NZDUSD': 'NZDUSD',
                'GBPJPY': 'GBPJPY',
                'AUDJPY': 'AUDJPY',
                'EURJPY': 'EURJPY',
                'BTCUSD': 'BTCUSD',
                'ETHUSD': 'ETHUSD',
            }
        
        # カスタムマッピングが指定されている場合は上書き
        custom_map = self.config.get('instrument_map', {})
        if custom_map:
            default_map.update(custom_map)
        
        self.instrument_map = default_map
        self._is_connected = False
        self._lock = Lock()
        self._instrument_cache: Optional[pd.DataFrame] = None
        self._instrument_cache_ts: Optional[float] = None
        self._symbol_cache: Dict[str, str] = {}  # 資産名 -> 実際のシンボル名のマッピング

    @property
    def is_configured(self) -> bool:
        """必要な依存と認証情報が揃っているか"""
        return bool(self.login and self.password) and mt5 is not None

    @property
    def is_connected(self) -> bool:
        """EXNESS MT5に接続されているか"""
        return self._is_connected

    def _ensure_connection(self):
        if not self.is_configured:
            missing = []
            if not self.login or not self.password:
                missing.append("ログイン情報（login/password）")
            if mt5 is None:
                missing.append("MetaTrader5ライブラリ")
            raise EXNESSConfigurationError("EXNESS接続準備が不足しています: " + ", ".join(missing))

        with self._lock:
            # 既に接続済みか確認（account_info()で接続状態を確認）
            try:
                if self._is_connected:
                    account_info = mt5.account_info()
                    if account_info is not None:
                        # 接続が有効
                        return
                    else:
                        # 切断されている可能性がある
                        logger.warning("EXNESS接続が切断された可能性があります。再接続を試みます...")
                        self._is_connected = False
            except:
                # エラーが発生した場合は再接続を試みる
                self._is_connected = False

            try:
                # MT5を初期化（パスが空の場合は引数なしで呼び出す）
                # 注意: MT5が既に起動している場合、initialize()はFalseを返すことがあるが、
                # terminal_info()が取得できれば接続は成功している
                if self.path:
                    init_result = mt5.initialize(path=self.path)
                else:
                    # パスが指定されていない場合、MT5の自動検出を試みる
                    init_result = mt5.initialize()
                
                # 初期化が失敗しても、ターミナル情報が取得できれば接続は成功
                terminal_info = mt5.terminal_info()
                if terminal_info is None:
                    error_code = mt5.last_error()
                    error_msg = f"MT5初期化に失敗しました: {error_code}"
                    if error_code[0] == -10005:  # IPC timeout
                        error_msg += "\nヒント: MetaTrader 5を手動で起動してログインしてから再度お試しください。"
                    raise EXNESSConnectionError(error_msg)
                
                # ログイン（既にログイン済みの場合はスキップ）
                account_info = mt5.account_info()
                if account_info is None or account_info.login != self.login:
                    # ログインが必要
                    if not mt5.login(self.login, password=self.password, server=self.server):
                        error_code = mt5.last_error()
                        mt5.shutdown()
                        raise EXNESSConnectionError(f"EXNESSログインに失敗しました: {error_code}")
                
                # 接続状態を再確認
                account_info = mt5.account_info()
                if account_info is None:
                    raise EXNESSConnectionError("EXNESSアカウント情報が取得できませんでした")
                
                self._is_connected = True
                logger.info("EXNESS MT5に接続しました (server=%s, account=%d, account_type=%s)", 
                           self.server, account_info.login, self.account_type.upper())
            except Exception as exc:  # pragma: no cover - 外部API依存
                self._is_connected = False
                raise EXNESSConnectionError(f"EXNESSへの接続に失敗しました: {exc}") from exc

    def disconnect(self):
        with self._lock:
            if self._is_connected:
                try:
                    mt5.shutdown()
                finally:
                    self._is_connected = False
                    self._instrument_cache = None
                    self._instrument_cache_ts = None
                    self._symbol_cache.clear()  # シンボルキャッシュもクリア
                logger.info("EXNESS MT5から切断しました")

    def get_price_data(self, asset: str, minutes: float, frequency_seconds: int) -> pd.DataFrame:
        """
        価格データを取得
        
        Args:
            asset: 資産名（例: 'EURUSD'）
            minutes: 取得する期間（分）
            frequency_seconds: ローソク足の時間間隔（秒）
        
        Returns:
            価格データのDataFrame（'timestamp', 'open', 'high', 'low', 'close', 'volume'）
        """
        # 接続を確保（切断されていた場合は再接続を試みる）
        try:
            self._ensure_connection()
        except EXNESSConnectionError:
            # 再接続を1回試みる
            logger.warning("接続エラーが発生しました。再接続を試みます...")
            self._is_connected = False
            time.sleep(1)  # 少し待機
            self._ensure_connection()
        
        # キャッシュからシンボル名を取得
        if asset in self._symbol_cache:
            symbol = self._symbol_cache[asset]
        else:
            symbol = self.instrument_map.get(asset, asset)
        
        try:
            # シンボルが利用可能か確認
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                # キャッシュが無効な可能性があるので、再検索
                logger.debug("シンボルが見つかりません: %s。代替名を試します...", symbol)
                # 大文字に変換して再試行
                symbol_upper = symbol.upper()
                symbol_info = mt5.symbol_info(symbol_upper)
                if symbol_info is not None:
                    symbol = symbol_upper
                    self._symbol_cache[asset] = symbol
                    logger.info("シンボル名を修正しました: %s -> %s", self.instrument_map.get(asset, asset), symbol)
                else:
                    # 利用可能なシンボルを検索
                    found_symbol = self._find_symbol(asset)
                    if found_symbol:
                        symbol = found_symbol
                        self._symbol_cache[asset] = symbol
                        symbol_info = mt5.symbol_info(symbol)
                        logger.info("類似シンボルを見つけました: %s -> %s (キャッシュに保存)", asset, symbol)
                    else:
                        # 利用可能なシンボル一覧を取得してエラーメッセージに含める
                        available_symbols = self._get_available_symbols(asset)
                        error_msg = f"シンボルが見つかりません: {symbol}"
                        if available_symbols:
                            error_msg += f"\n利用可能な類似シンボル: {', '.join(available_symbols[:10])}"
                        raise EXNESSConnectionError(error_msg)
            else:
                # シンボルが見つかった場合、キャッシュに保存（まだ保存されていない場合）
                if asset not in self._symbol_cache:
                    self._symbol_cache[asset] = symbol
            
            # シンボルが有効でない場合は有効化を試みる
            if not symbol_info.visible:
                if not mt5.symbol_select(symbol, True):
                    logger.warning("シンボルの有効化に失敗: %s", symbol)
            
            # MT5の時間フレームに変換
            timeframe = self._seconds_to_timeframe(frequency_seconds)
            
            # 取得するローソク足の本数
            count = max(int(minutes * 60 / frequency_seconds), 1)
            count = min(count, self.max_candles)
            
            # 価格データを取得（最新から取得）
            rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
            
            # 別の方法を試す（過去の日時から取得）
            if rates is None or len(rates) == 0:
                from datetime import datetime, timedelta
                from_time = datetime.now() - timedelta(minutes=minutes)
                rates = mt5.copy_rates_from(symbol, timeframe, from_time, count)
            
            if rates is None or len(rates) == 0:
                logger.warning("EXNESSから価格データが取得できませんでした: %s", symbol)
                raise EXNESSConnectionError(f"データ取得失敗: {symbol}")
            
            # DataFrameに変換
            df = pd.DataFrame(rates)
            df['time'] = pd.to_datetime(df['time'], unit='s')
            df = df.rename(columns={
                'time': 'timestamp',
                'open': 'open',
                'high': 'high',
                'low': 'low',
                'close': 'close',
                'tick_volume': 'volume'
            })
            
            # 必要な列のみを選択
            df = df[['timestamp', 'open', 'high', 'low', 'close', 'volume']].copy()
            df = df.sort_values('timestamp').reset_index(drop=True)
            
            logger.debug("EXNESSから %d 本のローソク足を取得: %s", len(df), symbol)
            return df
            
        except Exception as exc:  # pragma: no cover - 外部API依存
            logger.error("EXNESSデータ取得エラー: %s", exc)
            raise EXNESSConnectionError(f"EXNESSデータ取得に失敗しました: {exc}") from exc

    def _seconds_to_timeframe(self, seconds: int) -> int:
        """秒数をMT5の時間フレーム定数に変換"""
        if seconds < 60:
            return mt5.TIMEFRAME_M1
        elif seconds < 300:
            return mt5.TIMEFRAME_M5
        elif seconds < 900:
            return mt5.TIMEFRAME_M15
        elif seconds < 3600:
            return mt5.TIMEFRAME_H1
        else:
            return mt5.TIMEFRAME_D1

    def _find_symbol(self, asset: str) -> Optional[str]:
        """
        資産名から利用可能なシンボルを検索
        
        Args:
            asset: 資産名（例: 'USDJPY'）
        
        Returns:
            見つかったシンボル名、見つからない場合はNone
        """
        # 様々な形式を試す
        variations = [
            asset.upper(),
            asset.upper().replace('/', ''),
            asset.upper().replace('_', ''),
            f"{asset[:3]}/{asset[3:]}".upper() if len(asset) == 6 else None,
            f"{asset[:3]}_{asset[3:]}".upper() if len(asset) == 6 else None,
        ]
        
        for var in variations:
            if var and mt5.symbol_info(var) is not None:
                return var
        
        # 部分一致で検索
        all_symbols = mt5.symbols_get()
        if all_symbols:
            asset_upper = asset.upper()
            for sym in all_symbols:
                sym_name = sym.name.upper()
                # USDJPY -> USDJPY, USD/JPY, USD_JPY などを検索
                if (asset_upper in sym_name or 
                    sym_name.replace('/', '').replace('_', '') == asset_upper.replace('/', '').replace('_', '')):
                    return sym.name
        
        return None

    def _get_available_symbols(self, asset: str, limit: int = 20) -> list:
        """
        資産に関連する利用可能なシンボル一覧を取得
        
        Args:
            asset: 資産名（例: 'USDJPY'）
            limit: 返すシンボルの最大数
        
        Returns:
            利用可能なシンボル名のリスト
        """
        try:
            all_symbols = mt5.symbols_get()
            if not all_symbols:
                return []
            
            asset_upper = asset.upper()
            # 通貨ペアの部分を抽出（例: USDJPY -> USD, JPY）
            if len(asset_upper) == 6:
                base = asset_upper[:3]
                quote = asset_upper[3:]
            else:
                base = asset_upper[:3] if len(asset_upper) >= 3 else asset_upper
                quote = asset_upper[3:] if len(asset_upper) > 3 else ""
            
            matching_symbols = []
            for sym in all_symbols:
                sym_name = sym.name.upper()
                # ベース通貨またはクォート通貨を含むシンボルを検索
                if base in sym_name or (quote and quote in sym_name):
                    matching_symbols.append(sym.name)
                    if len(matching_symbols) >= limit:
                        break
            
            return matching_symbols
        except Exception as exc:
            logger.debug("利用可能なシンボル一覧の取得に失敗: %s", exc)
            return []

    def get_instrument_details(self, asset: str) -> Optional[Dict]:
        """
        銘柄の詳細情報を取得（レバレッジ、証拠金情報など）
        
        Args:
            asset: 資産名
        
        Returns:
            銘柄情報の辞書（marginRate, leverage等を含む）
        """
        # 接続を確保（切断されていた場合は再接続を試みる）
        try:
            self._ensure_connection()
        except EXNESSConnectionError:
            # 再接続を1回試みる
            logger.warning("接続エラーが発生しました。再接続を試みます...")
            self._is_connected = False
            time.sleep(1)  # 少し待機
            self._ensure_connection()
        
        # キャッシュからシンボル名を取得
        if asset in self._symbol_cache:
            symbol = self._symbol_cache[asset]
        else:
            symbol = self.instrument_map.get(asset, asset)
        
        try:
            symbol_info = mt5.symbol_info(symbol)
            if symbol_info is None:
                logger.debug("EXNESS銘柄情報が取得できませんでした: %s。代替名を試します...", symbol)
                # 大文字に変換して再試行
                symbol_upper = symbol.upper()
                symbol_info = mt5.symbol_info(symbol_upper)
                if symbol_info is not None:
                    symbol = symbol_upper
                    self._symbol_cache[asset] = symbol
                else:
                    # 利用可能なシンボルを検索
                    found_symbol = self._find_symbol(asset)
                    if found_symbol:
                        symbol = found_symbol
                        self._symbol_cache[asset] = symbol
                        symbol_info = mt5.symbol_info(symbol)
                    else:
                        logger.warning("EXNESS銘柄情報が取得できませんでした: %s", symbol)
                        return None
            else:
                # シンボルが見つかった場合、キャッシュに保存（まだ保存されていない場合）
                if asset not in self._symbol_cache:
                    self._symbol_cache[asset] = symbol
            
            # レバレッジ情報を取得
            account_info = mt5.account_info()
            leverage = account_info.leverage if account_info else 1
            
            # 証拠金計算に必要な情報
            contract_size = symbol_info.trade_contract_size
            margin_initial = symbol_info.margin_initial if hasattr(symbol_info, 'margin_initial') else 0
            
            # 1ロットの金額を計算
            # 1ロット = contract_size通貨単位
            # 標準ロット: 100,000通貨単位
            # ミニロット: 10,000通貨単位
            # マイクロロット: 1,000通貨単位
            lot_size = contract_size  # 1ロットの通貨単位
            
            # 1ロットのUSD換算を計算
            current_price = None
            currency_profit = symbol_info.currency_profit if hasattr(symbol_info, 'currency_profit') else 'USD'
            currency_base = symbol_info.currency_base if hasattr(symbol_info, 'currency_base') else ''
            
            try:
                tick = mt5.symbol_info_tick(symbol)
                if tick:
                    current_price = (tick.bid + tick.ask) / 2
            except:
                pass
            
            # 1ロットのUSD換算を計算
            if current_price:
                # クォート通貨がUSDの場合（例: EURUSD, GBPUSD）
                # 1ロット = 100,000 EUR × 現在価格 = 100,000 × 1.10 = $110,000
                if currency_profit == 'USD':
                    lot_size_usd = lot_size * current_price
                # ベース通貨がUSDの場合（例: USDJPY）
                # 1ロット = 100,000 USD = $100,000
                elif currency_base == 'USD':
                    lot_size_usd = lot_size
                else:
                    # その他の場合、簡易的にcontract_sizeを使用
                    lot_size_usd = lot_size * current_price
            else:
                # 価格が取得できない場合、デフォルト値を使用
                if currency_profit == 'USD':
                    # クォート通貨がUSDの場合、概算として1.0を仮定
                    lot_size_usd = lot_size * 1.0
                elif currency_base == 'USD':
                    lot_size_usd = lot_size
                else:
                    lot_size_usd = lot_size
            
            details = {
                'symbol': symbol,
                'leverage': leverage,
                'contract_size': contract_size,
                'lot_size': lot_size,  # 1ロットの通貨単位
                'lot_size_usd': lot_size_usd,  # 1ロットのUSD換算（概算）
                'margin_initial': margin_initial,
                'margin_rate': 1.0 / leverage if leverage > 0 else 0.0,
                'point': symbol_info.point,
                'digits': symbol_info.digits,
                'spread': symbol_info.spread,
                'currency_profit': symbol_info.currency_profit if hasattr(symbol_info, 'currency_profit') else 'USD',
            }
            
            logger.debug("EXNESS銘柄情報を取得: %s (leverage=%d, margin_rate=%.4f)", 
                        symbol, leverage, details['margin_rate'])
            return details
            
        except Exception as exc:  # pragma: no cover - 外部API依存
            logger.error("EXNESS銘柄情報の取得に失敗: %s", exc)
            return None

    def get_current_price(self, asset: str) -> Optional[float]:
        """現在の価格を取得"""
        self._ensure_connection()
        
        symbol = self.instrument_map.get(asset, asset)
        
        try:
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                return None
            return float(tick.bid)  # または tick.ask
        except Exception as exc:
            logger.error("EXNESS現在価格取得エラー: %s", exc)
            return None

    def _categorize_symbol(self, symbol_name: str) -> str:
        """
        シンボル名からカテゴリを判定
        
        Args:
            symbol_name: シンボル名（例: 'EURUSD', 'BTCUSD', 'XAUUSD'）
        
        Returns:
            カテゴリ名（'major', 'minor', 'crypto', 'metals', 'indices', 'stocks', 'energy', 'exotic'）
        """
        name_upper = symbol_name.upper()
        
        # 仮想通貨
        crypto_keywords = ['BTC', 'ETH', 'LTC', 'XRP', 'BCH', 'EOS', 'XLM', 'ADA', 'DOT', 'LINK', 'SOL', 'DOGE', 'MATIC', 'AVAX', 'UNI', 'ATOM', 'FIL', 'TRX', 'ETC', 'XMR', 'DASH', 'ZEC', 'ALGO', 'VET', 'THETA', 'AAVE', 'MKR', 'COMP', 'SNX', 'SUSHI', 'CRV', 'YFI', '1INCH', 'ENJ', 'MANA', 'SAND', 'AXS', 'GALA', 'CHZ', 'FLOW', 'ICP', 'NEAR', 'APT', 'ARB', 'OP', 'SUI', 'SEI', 'TIA', 'INJ', 'FET', 'RENDER', 'PEPE', 'FLOKI', 'BONK', 'WIF', 'JTO', 'PYTH', 'JUP', 'WLD', 'ONDO', 'AI', 'XAI', 'TAO', 'FET', 'AGIX', 'OCEAN', 'RNDR', 'AKT', 'LPT', 'LINK', 'GRT', 'BAT', 'ZRX', 'KNC', 'BAND', 'NMR', 'UMA', 'API3', 'ANT', 'MASK', 'LRC', 'ENS', 'IMX', 'ARB', 'OP', 'MATIC', 'AVAX', 'FTM', 'CELO', 'ONE', 'HARMONY', 'NEAR', 'AURORA', 'ROSE', 'GLMR', 'MOVR', 'ASTR', 'SDN', 'ACA', 'DOT', 'KSM', 'WND', 'PHA', 'CRU', 'LIT', 'EFI', 'COTI', 'CHR', 'RMRK', 'UNQ', 'BSX', 'AUDIO', 'RARI', 'YGG', 'SAND', 'MANA', 'ENJ', 'AXS', 'GALA', 'CHZ', 'FLOW', 'ICP', 'SUI', 'SEI', 'TIA', 'INJ', 'FET', 'RENDER', 'PEPE', 'FLOKI', 'BONK', 'WIF', 'JTO', 'PYTH', 'JUP', 'WLD', 'ONDO', 'AI', 'XAI', 'TAO']
        if any(keyword in name_upper for keyword in crypto_keywords):
            return 'crypto'
        
        # 貴金属
        metals_keywords = ['XAU', 'GOLD', 'XAG', 'SILVER', 'XPT', 'PLATINUM', 'XPD', 'PALLADIUM']
        if any(keyword in name_upper for keyword in metals_keywords):
            return 'metals'
        
        # メジャーペア（主要通貨ペア）
        major_pairs = ['EURUSD', 'GBPUSD', 'USDJPY', 'USDCHF', 'AUDUSD', 'USDCAD', 'NZDUSD']
        if any(pair in name_upper for pair in major_pairs):
            return 'major'
        
        # マイナーペア（クロス通貨ペア）
        minor_keywords = ['EUR', 'GBP', 'JPY', 'CHF', 'AUD', 'CAD', 'NZD', 'SGD', 'HKD', 'NOK', 'SEK', 'DKK', 'ZAR', 'MXN', 'TRY', 'PLN', 'CZK', 'HUF', 'RON', 'BGN']
        if len(name_upper) == 6 and all(c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' for c in name_upper):
            # 6文字の通貨ペア（例: EURGBP, GBPJPY）
            if name_upper not in [p.replace('/', '') for p in major_pairs]:
                return 'minor'
        
        # インデックス
        indices_keywords = ['US30', 'US500', 'NAS100', 'UK100', 'GER30', 'FRA40', 'JPN225', 'AUS200', 'SPX', 'DJI', 'NDX', 'FTSE', 'DAX', 'CAC', 'NIKKEI', 'ASX', 'VIX', 'INDEX']
        if any(keyword in name_upper for keyword in indices_keywords):
            return 'indices'
        
        # 株式
        stocks_keywords = ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'TSLA', 'META', 'NVDA', 'NFLX', 'DIS', 'BA', 'JPM', 'V', 'MA', 'PG', 'JNJ', 'WMT', 'HD', 'MCD', 'KO', 'PEP', 'COST', 'NKE', 'SBUX', 'T', 'VZ', 'CMCSA', 'INTC', 'AMD', 'PYPL', 'ADBE', 'CRM', 'ORCL', 'IBM', 'CSCO', 'QCOM', 'TXN', 'AVGO', 'AMAT', 'LRCX', 'KLAC', 'MU', 'WDC', 'STX', 'HPE', 'HPQ', 'DELL', 'LEN', 'DHI', 'PHM', 'TOL', 'KBH', 'RYL', 'NVR', 'MTH', 'MHO', 'LGIH', 'CVCO', 'GRBK', 'DFH', 'BZH', 'BCC', 'BECN', 'BLDR', 'CBSH', 'CCS', 'CTX', 'DHI', 'EXP', 'FBHS', 'FND', 'FWRD', 'GFF', 'GVA', 'HBP', 'HIL', 'HOV', 'JELD', 'KBH', 'LGIH', 'LEN', 'MBC', 'MDC', 'MHO', 'MLI', 'MTH', 'NVR', 'OC', 'PHM', 'PWR', 'ROAD', 'RYL', 'SKY', 'SMID', 'STRL', 'TEX', 'TOL', 'TPC', 'TREX', 'UFPI', 'USCR', 'USLM', 'VMC', 'WDC', 'WIRE', 'WSO', 'X', 'ZEUS']
        if any(keyword in name_upper for keyword in stocks_keywords):
            return 'stocks'
        
        # エネルギー
        energy_keywords = ['OIL', 'CRUDE', 'BRENT', 'WTI', 'NATGAS', 'GAS', 'HEATING', 'GASOLINE']
        if any(keyword in name_upper for keyword in energy_keywords):
            return 'energy'
        
        # その他（エキゾチック）
        return 'exotic'

    def get_available_symbols_list(self, category: Optional[str] = None) -> List[Dict]:
        """
        EXNESSから利用可能なシンボル一覧を取得
        
        Args:
            category: カテゴリでフィルタ（'major', 'minor', 'crypto', 'metals', 'indices', 'stocks', 'energy', 'exotic'）
        
        Returns:
            シンボル情報のリスト（各シンボルにname, description, category等を含む）
        """
        self._ensure_connection()
        
        try:
            all_symbols = mt5.symbols_get()
            if not all_symbols:
                return []
            
            symbols_list = []
            for sym in all_symbols:
                # カテゴリを判定
                symbol_category = self._categorize_symbol(sym.name)
                
                # カテゴリでフィルタ（指定されている場合）
                if category and symbol_category != category:
                    continue
                
                # 1ロットの金額を計算
                contract_size = sym.trade_contract_size if hasattr(sym, 'trade_contract_size') else 100000
                lot_size = contract_size  # 1ロットの通貨単位
                
                # 1ロットのUSD換算を計算
                currency_profit = sym.currency_profit if hasattr(sym, 'currency_profit') else 'USD'
                currency_base = sym.currency_base if hasattr(sym, 'currency_base') else ''
                
                # 現在価格を取得（可能な場合）
                current_price = None
                try:
                    tick = mt5.symbol_info_tick(sym.name)
                    if tick:
                        current_price = (tick.bid + tick.ask) / 2
                except:
                    pass
                
                # 1ロットのUSD換算
                if current_price:
                    if currency_profit == 'USD':
                        # クォート通貨がUSD（例: EURUSD）
                        lot_size_usd = lot_size * current_price
                    elif currency_base == 'USD':
                        # ベース通貨がUSD（例: USDJPY）
                        lot_size_usd = lot_size
                    else:
                        lot_size_usd = lot_size * current_price
                else:
                    # 価格が取得できない場合、デフォルト値を使用
                    if currency_profit == 'USD':
                        lot_size_usd = lot_size * 1.0  # 概算
                    elif currency_base == 'USD':
                        lot_size_usd = lot_size
                    else:
                        lot_size_usd = lot_size
                
                symbols_list.append({
                    'name': sym.name,
                    'description': sym.description if hasattr(sym, 'description') else sym.name,
                    'category': symbol_category,
                    'contract_size': contract_size,
                    'lot_size': contract_size,  # 1ロット = contract_size通貨単位
                    'lot_size_usd': lot_size_usd,  # 1ロットのUSD換算（概算）
                    'digits': sym.digits if hasattr(sym, 'digits') else 5,
                    'point': sym.point if hasattr(sym, 'point') else 0.00001,
                })
            
            # 名前でソート
            symbols_list.sort(key=lambda x: x['name'])
            return symbols_list
            
        except Exception as exc:
            logger.error("EXNESSシンボル一覧の取得に失敗: %s", exc)
            return []

    def get_account_info(self) -> Optional[Dict]:
        """
        EXNESSアカウント情報を取得
        
        Returns:
            アカウント情報の辞書（balance, equity, margin, free_margin, profit等を含む）
        """
        self._ensure_connection()
        
        try:
            account_info = mt5.account_info()
            if account_info is None:
                logger.warning("EXNESSアカウント情報が取得できませんでした")
                return None
            
            info = {
                'login': account_info.login,
                'balance': float(account_info.balance),
                'equity': float(account_info.equity),
                'margin': float(account_info.margin),
                'free_margin': float(account_info.margin_free),
                'margin_level': float(account_info.margin_level) if account_info.margin_level > 0 else 0.0,
                'profit': float(account_info.profit),
                'leverage': int(account_info.leverage),
                'currency': account_info.currency,
                'server': account_info.server,
                'company': account_info.company,
            }
            
            logger.debug("EXNESSアカウント情報を取得: balance=$%.2f, equity=$%.2f, margin=$%.2f, free_margin=$%.2f",
                        info['balance'], info['equity'], info['margin'], info['free_margin'])
            return info
            
        except Exception as exc:
            logger.error("EXNESSアカウント情報の取得に失敗: %s", exc)
            return None

    def place_order(self, symbol: str, order_type: str, volume: float, price: Optional[float] = None, 
                   sl: Optional[float] = None, tp: Optional[float] = None, comment: str = "") -> Optional[Dict]:
        """
        EXNESSに注文を実行
        
        Args:
            symbol: シンボル名（例: 'EURUSDm'）
            order_type: 注文タイプ（'BUY' または 'SELL'）
            volume: ロット数（例: 0.01 = マイクロロット）
            price: 注文価格（Noneの場合は成行注文）
            sl: ストップロス価格
            tp: テイクプロフィット価格
            comment: 注文コメント
        
        Returns:
            注文結果の辞書（ticket, volume, price等を含む）
        """
        self._ensure_connection()
        
        # 自動取引が有効かチェック
        terminal_info = mt5.terminal_info()
        if terminal_info is None:
            logger.warning("MT5ターミナル情報が取得できません")
        else:
            if not terminal_info.trade_allowed:
                logger.error("❌ MT5で自動取引が無効になっています。MT5ターミナルで「ツール」→「オプション」→「エキスパートアドバイザー」タブで「自動取引を許可する」にチェックを入れてください。")
                return None
        
        # キャッシュからシンボル名を取得
        if symbol in self._symbol_cache:
            mt5_symbol = self._symbol_cache[symbol]
        else:
            mt5_symbol = self.instrument_map.get(symbol, symbol)
        
        try:
            symbol_info = mt5.symbol_info(mt5_symbol)
            if symbol_info is None:
                logger.error(f"シンボルが見つかりません: {mt5_symbol}")
                return None
            
            # シンボルが有効でない場合は有効化
            if not symbol_info.visible:
                if not mt5.symbol_select(mt5_symbol, True):
                    logger.error(f"シンボルの有効化に失敗: {mt5_symbol}")
                    return None
            
            # 注文タイプをMT5の定数に変換
            if order_type.upper() == 'BUY':
                order_type_mt5 = mt5.ORDER_TYPE_BUY
            elif order_type.upper() == 'SELL':
                order_type_mt5 = mt5.ORDER_TYPE_SELL
            else:
                logger.error(f"無効な注文タイプ: {order_type}")
                return None
            
            # 注文リクエストを作成
            if price is None:
                # 成行注文
                if order_type_mt5 == mt5.ORDER_TYPE_BUY:
                    price = mt5.symbol_info_tick(mt5_symbol).ask
                else:
                    price = mt5.symbol_info_tick(mt5_symbol).bid
                request = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": mt5_symbol,
                    "volume": volume,
                    "type": order_type_mt5,
                    "price": price,
                    "deviation": 20,
                    "magic": 234000,
                    "comment": comment or f"AutoTrade_{order_type}",
                    "type_time": mt5.ORDER_TIME_GTC,
                    "type_filling": mt5.ORDER_FILLING_IOC,
                }
            else:
                # 指値注文
                request = {
                    "action": mt5.TRADE_ACTION_PENDING,
                    "symbol": mt5_symbol,
                    "volume": volume,
                    "type": order_type_mt5,
                    "price": price,
                    "sl": sl or 0,
                    "tp": tp or 0,
                    "deviation": 20,
                    "magic": 234000,
                    "comment": comment or f"AutoTrade_{order_type}",
                    "type_time": mt5.ORDER_TIME_GTC,
                }
            
            # ストップロスとテイクプロフィットを設定
            if sl:
                request["sl"] = sl
            if tp:
                request["tp"] = tp
            
            # 注文を送信
            price_debug = f"{price:.5f}" if price is not None else "None"
            logger.debug(f"EXNESS注文リクエスト送信: {order_type} {volume}ロット @ {price_debug} (symbol={mt5_symbol})")
            result = mt5.order_send(request)
            
            if result is None:
                error_info = mt5.last_error()
                if isinstance(error_info, tuple):
                    error_code = error_info[0]
                    error_description = error_info[1]
                else:
                    error_code = error_info
                    error_description = str(error_code)
                logger.error(f"❌ EXNESS注文送信エラー: エラーコード={error_code}, 説明={error_description}")
                price_str = f"{price:.5f}" if price else "None"
                logger.error(f"   注文パラメータ: symbol={mt5_symbol}, order_type={order_type}, volume={volume}, price={price_str}")
                return None
            
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                # MT5のリターンコードの説明を取得
                retcode_descriptions = {
                    10004: "TRADE_RETCODE_REQUOTE - 再見積もり",
                    10006: "TRADE_RETCODE_REJECT - 注文が拒否されました",
                    10007: "TRADE_RETCODE_CANCEL - 注文がキャンセルされました",
                    10008: "TRADE_RETCODE_PLACED - 注文が配置されました",
                    10009: "TRADE_RETCODE_DONE - 注文が実行されました",
                    10010: "TRADE_RETCODE_DONE_PARTIAL - 部分的な注文が実行されました",
                    10011: "TRADE_RETCODE_ERROR - 一般的なエラー",
                    10012: "TRADE_RETCODE_TIMEOUT - タイムアウト",
                    10013: "TRADE_RETCODE_INVALID - 無効なリクエスト",
                    10014: "TRADE_RETCODE_INVALID_VOLUME - 無効なボリューム",
                    10015: "TRADE_RETCODE_INVALID_PRICE - 無効な価格",
                    10016: "TRADE_RETCODE_INVALID_STOPS - 無効なストップロス/テイクプロフィット",
                    10017: "TRADE_RETCODE_TRADE_DISABLED - 取引が無効",
                    10018: "TRADE_RETCODE_MARKET_CLOSED - 市場が閉鎖",
                    10019: "TRADE_RETCODE_NO_MONEY - 資金不足",
                    10020: "TRADE_RETCODE_PRICE_CHANGED - 価格が変更されました",
                    10021: "TRADE_RETCODE_PRICE_OFF - 価格がオフ",
                    10022: "TRADE_RETCODE_INVALID_EXPIRATION - 無効な有効期限",
                    10023: "TRADE_RETCODE_ORDER_CHANGED - 注文が変更されました",
                    10024: "TRADE_RETCODE_TOO_MANY_REQUESTS - リクエストが多すぎます",
                    10025: "TRADE_RETCODE_NO_CHANGES - 変更なし",
                    10026: "TRADE_RETCODE_SERVER_DISABLES_AT - サーバーが自動取引を無効化",
                    10027: "TRADE_RETCODE_CLIENT_DISABLES_AT - クライアントが自動取引を無効化",
                    10028: "TRADE_RETCODE_LOCKED - ロックされています",
                    10029: "TRADE_RETCODE_FROZEN - 凍結されています",
                    10030: "TRADE_RETCODE_INVALID_FILL - 無効なフィル",
                    10031: "TRADE_RETCODE_CONNECTION - 接続エラー",
                    10032: "TRADE_RETCODE_ONLY_REAL - リアルアカウントのみ",
                    10033: "TRADE_RETCODE_LIMIT_ORDERS - 注文制限",
                    10034: "TRADE_RETCODE_LIMIT_VOLUME - ボリューム制限",
                    10035: "TRADE_RETCODE_INVALID_ORDER - 無効な注文",
                    10036: "TRADE_RETCODE_POSITION_CLOSED - ポジションがクローズされました",
                }
                retcode_desc = retcode_descriptions.get(result.retcode, f"不明なエラーコード ({result.retcode})")
                logger.error(f"❌ EXNESS注文が拒否されました: {result.retcode} ({retcode_desc}) - {result.comment}")
                price_str = f"{price:.5f}" if price else "None"
                logger.error(f"   注文パラメータ: symbol={mt5_symbol}, order_type={order_type}, volume={volume}, price={price_str}")
                logger.error(f"   リクエスト詳細: {request}")
                return None
            
            # SL/TPの表示用文字列を準備
            sl_str = f"{sl:.5f}" if sl else "0"
            tp_str = f"{tp:.5f}" if tp else "0"
            price_info = f"{price:.5f}" if price is not None else "None"
            logger.info(f"✅ EXNESS注文が実行されました: {order_type} {volume}ロット @ {price_info} "
                       f"(ticket={result.order}, volume={result.volume}, price={result.price}, "
                       f"SL={sl_str}, TP={tp_str})")
            
            return {
                'ticket': result.order,
                'volume': result.volume,
                'price': result.price,
                'symbol': mt5_symbol,
                'type': order_type,
                'comment': result.comment,
            }
            
        except Exception as exc:
            logger.error(f"EXNESS注文実行エラー: {exc}", exc_info=True)
            return None

    def close_position(self, ticket: int) -> bool:
        """
        ポジションをクローズ
        
        Args:
            ticket: ポジションのチケット番号
        
        Returns:
            成功した場合True
        """
        self._ensure_connection()
        
        try:
            # ポジション情報を取得
            positions = mt5.positions_get(ticket=ticket)
            if not positions or len(positions) == 0:
                logger.warning(f"ポジションが見つかりません: ticket={ticket}")
                return False
            
            position = positions[0]
            symbol = position.symbol
            volume = position.volume
            order_type = position.type
            
            # クローズ注文のタイプを決定
            if order_type == mt5.ORDER_TYPE_BUY:
                close_type = mt5.ORDER_TYPE_SELL
                price = mt5.symbol_info_tick(symbol).bid
            else:
                close_type = mt5.ORDER_TYPE_BUY
                price = mt5.symbol_info_tick(symbol).ask
            
            # クローズ注文を送信
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": volume,
                "type": close_type,
                "position": ticket,
                "price": price,
                "deviation": 20,
                "magic": 234000,
                "comment": "AutoTrade_Close",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            
            result = mt5.order_send(request)
            
            if result is None:
                error_code = mt5.last_error()
                logger.error(f"❌ EXNESSポジションクローズエラー: {error_code}")
                return False
            
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                logger.error(f"❌ EXNESSポジションクローズが拒否されました: {result.retcode} - {result.comment}")
                return False
            
            logger.info(f"✅ EXNESSポジションをクローズしました: ticket={ticket}, price={result.price:.5f}, volume={result.volume:.2f}")
            return True
            
        except Exception as exc:
            logger.error(f"EXNESSポジションクローズエラー: {exc}", exc_info=True)
            return False

    def get_positions(self) -> List[Dict]:
        """
        現在のポジション一覧を取得
        
        Returns:
            ポジション情報のリスト
        """
        self._ensure_connection()
        
        try:
            positions = mt5.positions_get()
            if positions is None:
                return []
            
            positions_list = []
            for pos in positions:
                positions_list.append({
                    'ticket': pos.ticket,
                    'symbol': pos.symbol,
                    'type': 'BUY' if pos.type == mt5.ORDER_TYPE_BUY else 'SELL',
                    'volume': pos.volume,
                    'price_open': pos.price_open,
                    'price_current': pos.price_current,
                    'profit': pos.profit,
                    'swap': pos.swap,
                    'comment': pos.comment,
                })
            
            return positions_list
            
        except Exception as exc:
            logger.error(f"EXNESSポジション取得エラー: {exc}", exc_info=True)
            return []

