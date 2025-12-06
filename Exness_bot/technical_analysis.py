"""
テクニカル分析モジュール
価格データから予測シグナルを生成
"""

import pandas as pd
import numpy as np
from typing import Dict, Tuple, List
from datetime import datetime, timedelta


class TechnicalAnalyzer:
    """テクニカル分析を行うクラス"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.prediction_config = config.get('prediction', {})
        self.min_confidence_threshold = config.get('trading_logic', {}).get('min_confidence', 0.6)
    
    def calculate_sma(self, prices: pd.Series, period: int) -> pd.Series:
        """単純移動平均（SMA）を計算"""
        return prices.rolling(window=period).mean()
    
    def calculate_ema(self, prices: pd.Series, period: int) -> pd.Series:
        """指数移動平均（EMA）を計算"""
        return prices.ewm(span=period, adjust=False).mean()
    
    def calculate_rsi(self, prices: pd.Series, period: int = 14) -> pd.Series:
        """RSI（相対力指数）を計算"""
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def calculate_macd(self, prices: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Dict[str, pd.Series]:
        """MACDを計算"""
        ema_fast = self.calculate_ema(prices, fast)
        ema_slow = self.calculate_ema(prices, slow)
        macd_line = ema_fast - ema_slow
        signal_line = self.calculate_ema(macd_line, signal)
        histogram = macd_line - signal_line
        
        return {
            'macd': macd_line,
            'signal': signal_line,
            'histogram': histogram
        }
    
    def calculate_bollinger_bands(self, prices: pd.Series, period: int = 20, std_dev: int = 2) -> Dict[str, pd.Series]:
        """ボリンジャーバンドを計算"""
        sma = self.calculate_sma(prices, period)
        std = prices.rolling(window=period).std()
        
        upper_band = sma + (std * std_dev)
        lower_band = sma - (std * std_dev)
        
        return {
            'upper': upper_band,
            'middle': sma,
            'lower': lower_band
        }
    
    def analyze(self, price_data: pd.DataFrame) -> Dict:
        """
        価格データを分析して予測シグナルを生成
        
        Args:
            price_data: 価格データ（'timestamp', 'open', 'high', 'low', 'close', 'volume'）
        
        Returns:
            分析結果と予測シグナル
        """
        if len(price_data) < 30:
            return {
                'signal': 'HOLD',
                'confidence': 0.0,
                'reason': 'データ不足'
            }
        
        close_prices = price_data['close']
        current_price = close_prices.iloc[-1]
        
        signals = []
        confidence_scores = []
        
        # SMA分析
        if 'SMA' in self.prediction_config.get('indicators', []):
            sma_signals = self._analyze_sma(close_prices)
            signals.extend(sma_signals['signals'])
            confidence_scores.append(sma_signals['confidence'])
        
        # RSI分析
        if 'RSI' in self.prediction_config.get('indicators', []):
            rsi_period = self.prediction_config.get('rsi_period', 14)
            rsi_signals = self._analyze_rsi(close_prices, rsi_period)
            signals.extend(rsi_signals['signals'])
            confidence_scores.append(rsi_signals['confidence'])
        
        # MACD分析
        if 'MACD' in self.prediction_config.get('indicators', []):
            macd_config = self.prediction_config
            macd_signals = self._analyze_macd(close_prices, macd_config)
            signals.extend(macd_signals['signals'])
            confidence_scores.append(macd_signals['confidence'])
        
        # ボリンジャーバンド分析
        if 'BB' in self.prediction_config.get('indicators', []):
            bb_signals = self._analyze_bollinger_bands(close_prices)
            signals.extend(bb_signals['signals'])
            confidence_scores.append(bb_signals['confidence'])
        
        # シグナルの集計
        buy_count = signals.count('BUY')
        sell_count = signals.count('SELL')
        hold_count = signals.count('HOLD')
        
        # 最終シグナル決定
        if buy_count > sell_count and buy_count > hold_count:
            final_signal = 'BUY'
            confidence = np.mean(confidence_scores) if confidence_scores else 0.5
        elif sell_count > buy_count and sell_count > hold_count:
            final_signal = 'SELL'
            confidence = np.mean(confidence_scores) if confidence_scores else 0.5
        else:
            # 追加のトレンド判定で方向を決定
            recent_trend = close_prices.iloc[-1] - close_prices.iloc[-6] if len(close_prices) >= 6 else 0
            if recent_trend > 0:
                final_signal = 'BUY'
                confidence = max(self.min_confidence_threshold + 0.05, 0.65)
            elif recent_trend < 0:
                final_signal = 'SELL'
                confidence = max(self.min_confidence_threshold + 0.05, 0.65)
            else:
                final_signal = 'HOLD'
                confidence = 0.35
        
        return {
            'signal': final_signal,
            'confidence': float(confidence),
            'current_price': float(current_price),
            'indicators': {
                'buy_signals': buy_count,
                'sell_signals': sell_count,
                'hold_signals': hold_count
            },
            'timestamp': datetime.now().isoformat()
        }
    
    def _analyze_sma(self, prices: pd.Series) -> Dict:
        """SMAによる分析"""
        periods = self.prediction_config.get('sma_periods', [5, 10, 20])
        
        if len(prices) < max(periods):
            return {'signals': ['HOLD'], 'confidence': 0.0}
        
        short_period = min(periods)
        long_period = max(periods)
        short_series = self.calculate_sma(prices, short_period)
        long_series = self.calculate_sma(prices, long_period)
        
        current_price = prices.iloc[-1]
        short_sma = short_series.iloc[-1]
        long_sma = long_series.iloc[-1]
        prev_short = short_series.iloc[-2] if len(short_series.dropna()) > 1 else short_sma
        prev_long = long_series.iloc[-2] if len(long_series.dropna()) > 1 else long_sma
        
        divergence = short_sma - long_sma
        prev_divergence = prev_short - prev_long
        trend_strength = abs(divergence) / long_sma if long_sma else 0
        
        if divergence > 0 and prev_divergence <= 0:
            confidence = min(0.6 + trend_strength * 20, 0.85)
            return {'signals': ['BUY'], 'confidence': confidence}
        if divergence < 0 and prev_divergence >= 0:
            confidence = min(0.6 + trend_strength * 20, 0.85)
            return {'signals': ['SELL'], 'confidence': confidence}
        
        if current_price > short_sma > long_sma:
            confidence = min(0.55 + trend_strength * 15, 0.8)
            return {'signals': ['BUY'], 'confidence': confidence}
        if current_price < short_sma < long_sma:
            confidence = min(0.55 + trend_strength * 15, 0.8)
            return {'signals': ['SELL'], 'confidence': confidence}
        
        return {'signals': ['HOLD'], 'confidence': 0.35}
    
    def _analyze_rsi(self, prices: pd.Series, period: int) -> Dict:
        """RSIによる分析"""
        if len(prices) < period + 1:
            return {'signals': ['HOLD'], 'confidence': 0.0}
        
        rsi = self.calculate_rsi(prices, period)
        current_rsi = rsi.iloc[-1]
        
        # RSI < 30: 買われすぎ（買いシグナル）
        # RSI > 70: 売られすぎ（売りシグナル）
        if current_rsi < 30:
            return {'signals': ['BUY'], 'confidence': 0.8}
        elif current_rsi > 70:
            return {'signals': ['SELL'], 'confidence': 0.8}
        elif 30 <= current_rsi <= 45:
            return {'signals': ['BUY'], 'confidence': 0.55}
        elif 55 <= current_rsi <= 70:
            return {'signals': ['SELL'], 'confidence': 0.55}
        else:
            return {'signals': ['HOLD'], 'confidence': 0.3}
    
    def _analyze_macd(self, prices: pd.Series, config: Dict) -> Dict:
        """MACDによる分析"""
        fast = config.get('macd_fast', 12)
        slow = config.get('macd_slow', 26)
        signal = config.get('macd_signal', 9)
        
        if len(prices) < slow + signal:
            return {'signals': ['HOLD'], 'confidence': 0.0}
        
        macd_data = self.calculate_macd(prices, fast, slow, signal)
        macd_line = macd_data['macd'].iloc[-1]
        signal_line = macd_data['signal'].iloc[-1]
        histogram = macd_data['histogram'].iloc[-1]
        prev_histogram = macd_data['histogram'].iloc[-2] if len(macd_data['histogram']) > 1 else 0
        
        # MACDラインがシグナルラインを上抜け（ゴールデンクロス）
        if macd_line > signal_line and histogram > prev_histogram:
            confidence = min(0.65 + abs(histogram) * 2, 0.85)
            return {'signals': ['BUY'], 'confidence': confidence}
        # MACDラインがシグナルラインを下抜け（デッドクロス）
        elif macd_line < signal_line and histogram < prev_histogram:
            confidence = min(0.65 + abs(histogram) * 2, 0.85)
            return {'signals': ['SELL'], 'confidence': confidence}
        else:
            return {'signals': ['HOLD'], 'confidence': 0.3}
    
    def _analyze_bollinger_bands(self, prices: pd.Series) -> Dict:
        """ボリンジャーバンドによる分析"""
        period = self.prediction_config.get('bb_period', 20)
        std = self.prediction_config.get('bb_std', 2)
        
        if len(prices) < period:
            return {'signals': ['HOLD'], 'confidence': 0.0}
        
        bb = self.calculate_bollinger_bands(prices, period, std)
        current_price = prices.iloc[-1]
        upper = bb['upper'].iloc[-1]
        lower = bb['lower'].iloc[-1]
        middle = bb['middle'].iloc[-1]
        
        # 価格が下限バンドに触れたら買いシグナル
        if current_price <= lower:
            return {'signals': ['BUY'], 'confidence': 0.7}
        # 価格が上限バンドに触れたら売りシグナル
        elif current_price >= upper:
            return {'signals': ['SELL'], 'confidence': 0.7}
        # 価格が中央線より上なら上昇トレンド
        elif current_price > middle:
            return {'signals': ['BUY'], 'confidence': 0.5}
        else:
            return {'signals': ['HOLD'], 'confidence': 0.3}

