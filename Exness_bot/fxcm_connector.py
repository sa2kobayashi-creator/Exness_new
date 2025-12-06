"""
FXCM API接続モジュール

デモ口座/リアル口座双方に対応した価格データ取得ヘルパー。
"""

from __future__ import annotations

import logging
import os
from threading import Lock
from typing import Dict, Optional

import pandas as pd
import time

try:
    import fxcmpy  # type: ignore
except ImportError:  # pragma: no cover - オプション依存
    fxcmpy = None  # type: ignore

logger = logging.getLogger(__name__)


class FXCMConfigurationError(RuntimeError):
    """FXCM接続に必要な設定が不足している場合に送出される例外"""


class FXCMConnectionError(RuntimeError):
    """FXCM接続で発生した汎用エラー"""


class FXCMConnector:
    """FXCM API (fxcmpy) への接続とデータ取得を担当"""

    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.access_token = self.config.get('access_token') or os.getenv('FXCM_ACCESS_TOKEN', '')
        self.server = (self.config.get('server')
                       or os.getenv('FXCM_SERVER', 'demo')).lower()
        self.log_level = self.config.get('log_level', 'error')
        self.max_candles = int(self.config.get('max_candles', 500))
        default_map = {
            'EURUSD': 'EUR/USD',
            'GBPUSD': 'GBP/USD',
            'USDJPY': 'USD/JPY',
            'AUDUSD': 'AUD/USD',
            'USDCHF': 'USD/CHF',
            'USDCAD': 'USD/CAD',
            'NZDUSD': 'NZD/USD',
            'BTCUSD': 'BTC/USD',
            'ETHUSD': 'ETH/USD',
        }
        self.instrument_map = {**default_map, **self.config.get('instrument_map', {})}
        self._connection: Optional['fxcmpy.fxcmpy'] = None  # type: ignore
        self._lock = Lock()
        self._instrument_cache: Optional[pd.DataFrame] = None
        self._instrument_cache_ts: Optional[float] = None

    @property
    def is_configured(self) -> bool:
        """必要な依存とアクセストークンが揃っているか"""
        return bool(self.access_token) and fxcmpy is not None

    def _ensure_connection(self):
        if not self.is_configured:
            missing = []
            if not self.access_token:
                missing.append("アクセストークン")
            if fxcmpy is None:
                missing.append("fxcmpyライブラリ")
            raise FXCMConfigurationError("FXCM接続準備が不足しています: " + ", ".join(missing))

        with self._lock:
            if self._connection is not None and self._connection.is_connected():
                return

            try:
                self._connection = fxcmpy.fxcmpy(  # type: ignore
                    access_token=self.access_token,
                    log_level=self.log_level,
                    server=self.server,
                    log_file=None,
                )
                logger.info("FXCM APIに接続しました (server=%s)", self.server)
            except Exception as exc:  # pragma: no cover - 外部API依存
                raise FXCMConnectionError(f"FXCMへの接続に失敗しました: {exc}") from exc

    def disconnect(self):
        with self._lock:
            if self._connection is not None:
                try:
                    self._connection.close()
                finally:
                    self._connection = None
                    self._instrument_cache = None
                    self._instrument_cache_ts = None
                logger.info("FXCM APIから切断しました")

    def get_price_data(self, asset: str, minutes: float, frequency_seconds: int) -> pd.DataFrame:
        """
        指定期間の価格データを取得

        Args:
            asset: TRADING_CONFIGで指定される資産名（例: EURUSD）
            minutes: 取得したい過去分数
            frequency_seconds: 期待するサンプリング間隔（秒）
        """
        self._ensure_connection()
        instrument = self._map_asset(asset)
        number = self._estimate_candles(minutes, frequency_seconds)
        period = self._select_period(frequency_seconds)

        try:
            raw_df = self._connection.get_candles(  # type: ignore
                instrument,
                period=period,
                number=number,
            )
        except Exception as exc:  # pragma: no cover - 外部API依存
            raise FXCMConnectionError(f"FXCMデータ取得に失敗しました: {exc}") from exc

        if raw_df is None or raw_df.empty:
            return pd.DataFrame()

        df = raw_df.reset_index().rename(columns={'date': 'timestamp'})
        df['timestamp'] = pd.to_datetime(df['timestamp']).dt.tz_localize(None)

        def _avg(cols):
            return df[cols].mean(axis=1)

        df_parsed = pd.DataFrame({
            'timestamp': df['timestamp'],
            'open': _avg(['bidopen', 'askopen']),
            'high': _avg(['bidhigh', 'askhigh']),
            'low': _avg(['bidlow', 'asklow']),
            'close': _avg(['bidclose', 'askclose']),
            'volume': df.get('tickqty', 0),
        })

        return df_parsed.dropna()

    def get_instrument_details(self, asset: str, refresh: bool = False) -> Optional[Dict]:
        """銘柄の詳細情報（marginRate等）を取得"""
        if not self.is_configured:
            return None

        self._ensure_connection()
        instrument = self._map_asset(asset)

        if refresh or self._instrument_cache is None:
            try:
                self._instrument_cache = self._connection.get_instruments()  # type: ignore
                self._instrument_cache_ts = time.time()
            except Exception as exc:  # pragma: no cover - 外部依存
                logger.error("FXCM銘柄情報の取得に失敗: %s", exc)
                return None

        df = self._instrument_cache
        if df is None or df.empty:
            return None

        row = df[df['instrument'] == instrument]
        if row.empty:
            return None

        record = row.iloc[0].to_dict()
        normalized = {str(k).lower(): v for k, v in record.items()}
        normalized['instrument'] = record.get('instrument', instrument)
        return normalized


    def _map_asset(self, asset: str) -> str:
        symbol = asset.upper()
        if symbol in self.instrument_map:
            return self.instrument_map[symbol]
        if '/' in symbol:
            return symbol
        # 例: USDJPY -> USD/JPY
        return f"{symbol[:3]}/{symbol[3:]}"

    def _estimate_candles(self, minutes: float, frequency_seconds: int) -> int:
        base = max(minutes * 60 / max(frequency_seconds, 1), 30)
        return min(int(base) + 10, self.max_candles)

    def _select_period(self, frequency_seconds: int) -> str:
        minutes = frequency_seconds / 60
        if minutes <= 1:
            return 'm1'
        if minutes <= 5:
            return 'm5'
        if minutes <= 15:
            return 'm15'
        if minutes <= 30:
            return 'm30'
        if minutes <= 60:
            return 'H1'
        if minutes <= 240:
            return 'H4'
        return 'D1'

    def __del__(self):  # pragma: no cover - 終了処理
        try:
            self.disconnect()
        except Exception:
            pass


