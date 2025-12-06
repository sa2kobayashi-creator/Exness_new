"""
価格データ取得モジュール
EXNESS MT5 APIまたはシミュレーションデータから価格を取得
"""

import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .exness_connector import (
    EXNESSConnector,
    EXNESSConfigurationError,
    EXNESSConnectionError,
)

logger = logging.getLogger(__name__)


class PriceFetcher:
    """価格データを取得するクラス"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.trading_config = config.get('TRADING_CONFIG', config)
        self.price_history: List[Dict] = []
        self.max_history_size = 2000
        self.base_frequency_seconds = self._determine_frequency_seconds()
        self.data_source = self.trading_config.get('data_source', 'exness').lower()
        # シミュレーションのボラティリティ設定（デフォルト: 1.0、大きいほど変動が大きい）
        self.simulation_volatility = float(self.trading_config.get('simulation_volatility', 1.0))
        exness_config = (
            config.get('EXNESS_CONFIG')
            or self.trading_config.get('exness')
            or self.config.get('exness')
            or {}
        )
        self.exness_connector = EXNESSConnector(exness_config)
        self.active_source = 'simulation'
    
    def fetch_price_data(self, asset: str, minutes: int = 60) -> pd.DataFrame:
        """
        価格データを取得
        
        デフォルトではEXNESS MT5 APIを利用し、取得できない場合はシミュレーションにフォールバックします。
        """
        if self.data_source == 'exness':
            exness_df = self._fetch_from_exness(asset, minutes)
            if exness_df is not None and not exness_df.empty:
                self.active_source = 'exness'
                return exness_df
            logger.warning("EXNESSデータ取得に失敗したためシミュレーションにフォールバックします。")
        
        self.active_source = 'simulation'
        return self._generate_simulation_data(asset, minutes, self.base_frequency_seconds)
    
    def _determine_frequency_seconds(self) -> int:
        """取引時間に応じてシミュレーションの頻度を決定"""
        duration_minutes = float(self.trading_config.get('trade_duration', 1))
        if duration_minutes <= 0.5:
            return 30
        elif duration_minutes <= 1:
            return 45
        else:
            return 60
    
    def _generate_simulation_data(self, asset: str, minutes: float, freq_seconds: int) -> pd.DataFrame:
        """シミュレーション用の価格データを生成"""
        end_time = datetime.now()
        start_time = end_time - timedelta(minutes=minutes)
        
        freq = f'{freq_seconds}S'
        timestamps = pd.date_range(start=start_time, end=end_time, freq=freq)
        if len(timestamps) == 0:
            timestamps = pd.date_range(start=end_time - timedelta(minutes=5), end=end_time, freq=freq)
        
        base_prices = {
            'EURUSD': 1.1000,
            'GBPUSD': 1.2700,
            'USDJPY': 150.00,
            'GBPJPY': 190.00,  # 高ボラティリティ
            'AUDJPY': 98.00,   # 高ボラティリティ
            'EURJPY': 165.00,  # 高ボラティリティ
            'BTCUSD': 45000.00,
            'ETHUSD': 2500.00,
        }
        base_price = base_prices.get(asset, 1.0000)
        
        np.random.seed(int(time.time()) % 10_000)
        data = []
        price = base_price
        
        # ボラティリティを設定値で調整
        base_volatility = 0.0015  # ベースボラティリティ
        volatility_multiplier = self.simulation_volatility
        
        # 資産ごとのボラティリティ調整（暗号通貨はより高い変動）
        asset_volatility_multiplier = {
            'BTCUSD': 3.0,
            'ETHUSD': 3.0,
            'GBPJPY': 2.0,
            'AUDJPY': 2.0,
            'EURJPY': 1.5,
            'USDJPY': 1.2,
            'GBPUSD': 1.2,
            'EURUSD': 1.0,
        }
        asset_multiplier = asset_volatility_multiplier.get(asset, 1.0)
        final_volatility_multiplier = volatility_multiplier * asset_multiplier
        
        trend_slope = np.random.uniform(-0.0004 * final_volatility_multiplier, 0.0004 * final_volatility_multiplier)
        volatility = np.random.uniform(0.0008 * final_volatility_multiplier, 0.0025 * final_volatility_multiplier)
        momentum = 0.0
        change_interval = max(10, len(timestamps) // 6)
        
        for i, ts in enumerate(timestamps):
            if i % change_interval == 0:
                trend_slope = np.random.uniform(-0.0006 * final_volatility_multiplier, 0.0006 * final_volatility_multiplier)
                volatility = np.random.uniform(0.0006 * final_volatility_multiplier, 0.0020 * final_volatility_multiplier)
                momentum = np.random.uniform(-0.0003 * final_volatility_multiplier, 0.0003 * final_volatility_multiplier)
            
            momentum = 0.7 * momentum + trend_slope
            noise = np.random.normal(0, volatility)
            price += momentum + noise
            price = max(price, 0.0001)
            
            high = price * (1 + abs(np.random.normal(0, volatility * 1.5)))
            low = price * (1 - abs(np.random.normal(0, volatility * 1.5)))
            open_price = data[-1]['close'] if data else price
            volume = max(np.random.normal(5000, 1200), 1000)
            
            data.append({
                'timestamp': ts,
                'open': open_price,
                'high': high,
                'low': low,
                'close': price,
                'volume': volume
            })
        
        df = pd.DataFrame(data)
        return df
    
    def get_recent_prices(self, asset: str, count: int = 100) -> pd.DataFrame:
        """最近の価格データを取得"""
        trade_duration = float(self.trading_config.get('trade_duration', 1))
        minutes = max(trade_duration * count * (self.base_frequency_seconds / 60.0), trade_duration * 10)
        return self.fetch_price_data(asset, minutes)
    
    def update_price_history(self, price_data: Dict):
        """価格履歴を更新"""
        self.price_history.append(price_data)
        if len(self.price_history) > self.max_history_size:
            self.price_history.pop(0)
    
    def get_current_price(self, asset: str) -> Optional[float]:
        """現在の価格を取得"""
        # 実際の実装では、リアルタイムAPIから取得
        recent_data = self.get_recent_prices(asset, 1)
        if not recent_data.empty:
            return float(recent_data['close'].iloc[-1])
        return None

    @property
    def using_exness(self) -> bool:
        return self.active_source == 'exness'

    def _fetch_from_exness(self, asset: str, minutes: int) -> Optional[pd.DataFrame]:
        if not self.exness_connector.is_configured:
            logger.debug("EXNESSログイン情報またはMetaTrader5ライブラリが設定されていません。")
            return None
        try:
            return self.exness_connector.get_price_data(asset, minutes, self.base_frequency_seconds)
        except (EXNESSConfigurationError, EXNESSConnectionError) as exc:
            logger.error("EXNESSデータ取得エラー: %s", exc)
            return None
        except Exception as exc:  # pragma: no cover - 安全策
            logger.error("予期せぬEXNESSエラー: %s", exc, exc_info=True)
            return None


class WebSocketPriceFetcher(PriceFetcher):
    """WebSocketを使用したリアルタイム価格取得（将来の実装用）"""
    
    def __init__(self, config: Dict):
        super().__init__(config)
        self.ws = None
        self.is_connected = False
    
    def connect(self, asset: str):
        """WebSocket接続を確立"""
        # 実装が必要
        # EXNESSや他ブローカーのWebSocketエンドポイントに接続
        logger.info(f"WebSocket接続を開始: {asset}")
        pass
    
    def disconnect(self):
        """WebSocket接続を切断"""
        if self.ws:
            self.ws.close()
            self.is_connected = False
        logger.info("WebSocket接続を切断")
    
    def on_price_update(self, price_data: Dict):
        """価格更新時のコールバック"""
        self.update_price_history(price_data)

