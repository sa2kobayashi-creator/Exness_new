"""
EXNESS自動取引
"""

from .trading_bot import TradingBot
from .config import TRADING_CONFIG, LOG_CONFIG, SELENIUM_CONFIG

__version__ = '1.0.0'
__all__ = ['TradingBot', 'TRADING_CONFIG', 'LOG_CONFIG', 'SELENIUM_CONFIG']

