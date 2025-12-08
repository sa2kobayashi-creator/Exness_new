"""
EXNESS自動取引
メインの取引ロジックを実装
"""

import time
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd

from .price_fetcher import PriceFetcher
from .risk_manager import RiskManager
from .technical_analysis import TechnicalAnalyzer

logger = logging.getLogger(__name__)


class TradingBot:
    """自動売買ボットのメインクラス"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.trading_config = config.get('TRADING_CONFIG', {})
        self.price_fetcher = PriceFetcher(config)
        self.analyzer = TechnicalAnalyzer(self.trading_config)
        self.risk_manager = RiskManager(self.trading_config)
        self.data_source_setting = self.trading_config.get('data_source', 'exness')
        self._current_price_source = None
        self.exness_margin_info: Optional[Dict] = None
        self.last_margin_refresh: Optional[datetime] = None
        
        self.is_running = False
        self.active_positions: List[Dict] = []
        self.trade_history: List[Dict] = []
        self.daily_stats = {
            'total_trades': 0,
            'winning_trades': 0,
            'losing_trades': 0,
            'total_profit': 0.0,
            'total_loss': 0.0,
            'start_time': datetime.now()
        }
        self.last_balance_sync: Optional[datetime] = None
        self.sync_balance_interval = 10  # 残高同期間隔（秒）- より頻繁に更新
    
    def start(self):
        """ボットを開始"""
        initial_investment = self.trading_config.get('initial_investment', 10)
        logger.info("=== EXNESS自動取引を開始 ===")
        logger.info(f"資産: {self.trading_config.get('asset')}")
        logger.info(f"取引時間: {self.trading_config.get('trade_duration')}分")
        logger.info(f"初期投資額: ${initial_investment} (型: {type(initial_investment).__name__})")
        logger.info(f"データソース設定: {self.data_source_setting.upper()}")
        
        # EXNESSから残高を同期（データソースがEXNESSの場合）
        if self.data_source_setting == 'exness':
            self._sync_account_balance()
        
        logger.info("ベースレバレッジ: %.1fx / 口座残高: $%.2f",
                    self.risk_manager.base_leverage,
                    self.risk_manager.account_balance)
        
        # 設定の検証
        if not initial_investment or initial_investment <= 0:
            logger.error(f"初期投資額が無効です: {initial_investment}")
            raise ValueError(f"初期投資額が無効です: {initial_investment}")
        
        self.is_running = True
        # daily_statsは既に初期化されているので、リセットは不要
        # ただし、日付が変わった場合はリセットが必要
        if self.daily_stats.get('start_time'):
            start_date = self.daily_stats['start_time'].date() if isinstance(self.daily_stats['start_time'], datetime) else datetime.fromisoformat(str(self.daily_stats['start_time'])).date()
            if start_date != datetime.now().date():
                # 日付が変わった場合はリセット
                self.daily_stats = {
                    'total_trades': 0,
                    'winning_trades': 0,
                    'losing_trades': 0,
                    'total_profit': 0.0,
                    'total_loss': 0.0,
                    'start_time': datetime.now()
                }
                logger.info("日付が変わったため、統計をリセットしました")
        self.risk_manager.reset_daily_stats()
        
        try:
            while self.is_running:
                self._trading_loop()
                # 取引時間に応じてチェック間隔を調整
                # 取引時間が1分以下の場合は、より頻繁にチェック（5秒ごと）
                # 取引時間が1分より長い場合は、デフォルトの60秒
                trade_duration = self.trading_config.get('trade_duration', 1)
                if trade_duration <= 1:
                    # 1分以下の場合、5秒ごとにチェック（より頻繁にチェックして確実に決済）
                    check_interval = 5
                elif trade_duration <= 5:
                    # 5分以下の場合、30秒ごとにチェック
                    check_interval = 30
                else:
                    # 5分より長い場合、デフォルトの60秒
                    check_interval = self.trading_config.get('trading_logic', {}).get('trade_interval', 60)
                time.sleep(check_interval)
        except KeyboardInterrupt:
            logger.info("ユーザーによる停止")
            self.stop()
        except Exception as e:
            logger.error(f"エラーが発生しました: {e}", exc_info=True)
            self.stop()
    
    def stop(self):
        """ボットを停止"""
        logger.info("ボットを停止しています...")
        self.is_running = False
        
        # アクティブなポジションをクローズ
        for position in self.active_positions:
            self._close_position(position)
        
        # 統計を表示
        self._print_statistics()
    
    def _trading_loop(self):
        """メインの取引ループ"""
        asset = self.trading_config.get('asset')

        # EXNESSから残高を同期（定期的に）
        if self.data_source_setting == 'exness':
            self._sync_account_balance_if_needed()

        # 既存ポジションのチェックを最初に実行（リスク制限で取引できない場合でも決済は実行）
        # アクティブポジションがある場合は必ずチェック
        if self.active_positions:
            logger.debug(f"アクティブポジションをチェック中: {len(self.active_positions)}件")
            # ポジションの詳細をログに出力
            for pos in self.active_positions:
                entry_time = pos.get('entry_time')
                if isinstance(entry_time, str):
                    logger.warning(f"⚠️ ポジション {pos['id']} のentry_timeが文字列です: {entry_time}")
                elif isinstance(entry_time, datetime):
                    elapsed = (datetime.now() - entry_time).total_seconds() / 60
                    logger.debug(f"  ポジション {pos['id']}: エントリー={entry_time.strftime('%H:%M:%S')}, 経過={elapsed:.2f}分, 設定時間={pos.get('duration', 1)}分")
        self._check_active_positions()
        
        # リスクチェック
        if not self.risk_manager.can_trade():
            logger.warning("リスク管理により取引を一時停止")
            # リスク管理で取引できない場合でも、既存ポジションのチェックは継続
            # （決済は実行する必要があるため）
            if self.active_positions:
                logger.debug("リスク管理で取引停止中ですが、既存ポジションのチェックを継続します")
                self._check_active_positions()
            return
        
        # 最大ポジション数チェック
        max_positions = self.trading_config.get('trading_logic', {}).get('max_positions', 1)
        if len(self.active_positions) >= max_positions:
            logger.debug("最大ポジション数に達しています")
            # 既存ポジションのみ管理する
            self._check_active_positions()
            return
        
        # EXNESSのmarginRateを反映
        self._update_instrument_margin_info(asset)

        # 価格データを取得
        prediction_minutes = self.trading_config.get('prediction', {}).get('prediction_minutes', 5)
        price_data = self.price_fetcher.get_recent_prices(asset, count=100)
        self._log_data_source_transition()
        
        if price_data.empty or len(price_data) < 30:
            logger.warning("十分な価格データが取得できませんでした")
            return
        
        # テクニカル分析を実行
        analysis = self.analyzer.analyze(price_data)
        
        logger.info(f"分析結果: {analysis['signal']} (信頼度: {analysis['confidence']:.2f})")
        
        # 最小信頼度チェック
        min_confidence = self.trading_config.get('trading_logic', {}).get('min_confidence', 0.6)
        if analysis['confidence'] < min_confidence:
            logger.debug(f"信頼度が低いため取引をスキップ: {analysis['confidence']:.2f} < {min_confidence}")
            return
        
        # 取引シグナルに基づいて取引を実行
        if analysis['signal'] == 'BUY':
            self._execute_buy_trade(asset, analysis)
        elif analysis['signal'] == 'SELL':
            self._execute_sell_trade(asset, analysis)
        else:
            logger.debug("HOLDシグナル - 取引なし")
        
        # アクティブなポジションをチェック
        self._check_active_positions()
    
    def _execute_buy_trade(self, asset: str, analysis: Dict):
        """買い取引を実行"""
        investment = float(self.trading_config.get('initial_investment', 10))
        
        # 投資額の検証
        if investment <= 0:
            logger.error(f"投資額が無効です: ${investment}")
            return
        
        # リスク管理チェック
        if not self.risk_manager.check_investment(investment):
            logger.warning(f"投資額/証拠金がリスク制限を超えています: ${investment}")
            return
        
        required_margin = self.risk_manager.last_required_margin or self.risk_manager.calculate_required_margin(investment)
        current_leverage = self.risk_manager.current_leverage
        
        # デバッグ情報をログに出力
        logger.debug(f"取引パラメータ: 投資額=${investment:.2f}, レバレッジ={current_leverage:.1f}x, "
                    f"必要証拠金=${required_margin:.4f}, 利用可能証拠金=${self.risk_manager.available_margin:.2f}")
        
        # ロット数を取得
        lot_size = self.trading_config.get('lot_size', 0.01)
        
        # 銘柄情報を取得して1ロットの金額を計算
        lot_size_usd = 100000  # デフォルト
        if self.data_source_setting == 'exness' and self.price_fetcher.using_exness:
            instrument_details = self.price_fetcher.exness_connector.get_instrument_details(asset)
            if instrument_details:
                lot_size_usd = instrument_details.get('lot_size_usd', 100000)
        
        # ポジションサイズを計算: ロット数 × 1ロットの金額
        position_size = float(lot_size) * lot_size_usd
        
        position = {
            'id': f"BUY_{int(time.time())}",
            'asset': asset,
            'type': 'BUY',
            'entry_price': analysis['current_price'],
            'investment': investment,  # 必要証拠金（投資額）
            'lot_size': float(lot_size),  # ロット数
            'position_size': position_size,  # ポジションサイズ（ロット数 × 1ロットの金額）
            'entry_time': datetime.now(),
            'duration': self.trading_config.get('trade_duration', 1),
            'confidence': analysis['confidence'],
            'analysis': analysis,
            'margin': required_margin
        }
        
        # 実際の取引実行
        logger.info(f"買い取引を実行: {asset} @ ${position['entry_price']:.5f}, "
                   f"ロット数: {lot_size:.2f}, ポジションサイズ: ${position_size:,.2f}, "
                   f"投資額（証拠金）: ${investment:.2f}, 必要証拠金: ${required_margin:.4f}, レバレッジ: {current_leverage:.1f}x")
        
        # EXNESSに実際の注文を送信（データソースがEXNESSの場合）
        mt5_ticket = None
        if self.data_source_setting == 'exness' and self.price_fetcher.using_exness:
            logger.info(f"EXNESSへの注文送信を試行: {asset} BUY {lot_size:.2f}ロット")
            mt5_ticket = self._place_order_to_exness(asset, 'BUY', investment, current_leverage, position['entry_price'])
            if mt5_ticket:
                position['mt5_ticket'] = mt5_ticket
                logger.info(f"EXNESS注文が実行されました: ticket={mt5_ticket}")
            else:
                logger.warning("EXNESS注文の実行に失敗しました。シミュレーションモードで続行します。")
        else:
            logger.debug(f"EXNESS接続状態: data_source={self.data_source_setting}, using_exness={self.price_fetcher.using_exness}")
        
        self.active_positions.append(position)
        self.risk_manager.reserve_margin(required_margin)
        self.risk_manager.record_trade(investment)
        
        # EXNESS取引の場合、残高を同期して証拠金が引かれた状態を反映
        if self.data_source_setting == 'exness' and self.price_fetcher.using_exness and mt5_ticket:
            # 注文成功後、残高が更新されるまで待機してから残高を同期（複数回試行）
            for retry in range(5):  # リトライ回数を増やす
                time.sleep(3)  # 3秒待機（EXNESS側の更新を待つ）
                if self._sync_account_balance():
                    logger.info(f"取引開始後の残高同期成功（リトライ {retry + 1}/5）")
                    # EXNESSの実際の使用証拠金を取得して同期
                    self._sync_margin_from_exness()
                    break
                else:
                    logger.warning(f"取引開始後の残高同期失敗（リトライ {retry + 1}/5）")
    
    def _execute_sell_trade(self, asset: str, analysis: Dict):
        """売り取引を実行"""
        investment = float(self.trading_config.get('initial_investment', 10))
        
        # 投資額の検証
        if investment <= 0:
            logger.error(f"投資額が無効です: ${investment}")
            return
        
        # リスク管理チェック
        if not self.risk_manager.check_investment(investment):
            logger.warning(f"投資額/証拠金がリスク制限を超えています: ${investment}")
            return
        
        required_margin = self.risk_manager.last_required_margin or self.risk_manager.calculate_required_margin(investment)
        current_leverage = self.risk_manager.current_leverage
        
        # デバッグ情報をログに出力
        logger.debug(f"取引パラメータ: 投資額=${investment:.2f}, レバレッジ={current_leverage:.1f}x, "
                    f"必要証拠金=${required_margin:.4f}, 利用可能証拠金=${self.risk_manager.available_margin:.2f}")
        
        # ロット数を取得
        lot_size = self.trading_config.get('lot_size', 0.01)
        
        # 銘柄情報を取得して1ロットの金額を計算
        lot_size_usd = 100000  # デフォルト
        if self.data_source_setting == 'exness' and self.price_fetcher.using_exness:
            instrument_details = self.price_fetcher.exness_connector.get_instrument_details(asset)
            if instrument_details:
                lot_size_usd = instrument_details.get('lot_size_usd', 100000)
        
        # ポジションサイズを計算: ロット数 × 1ロットの金額
        position_size = float(lot_size) * lot_size_usd
        
        position = {
            'id': f"SELL_{int(time.time())}",
            'asset': asset,
            'type': 'SELL',
            'entry_price': analysis['current_price'],
            'investment': investment,  # 必要証拠金（投資額）
            'lot_size': float(lot_size),  # ロット数
            'position_size': position_size,  # ポジションサイズ（ロット数 × 1ロットの金額）
            'entry_time': datetime.now(),
            'duration': self.trading_config.get('trade_duration', 1),
            'confidence': analysis['confidence'],
            'analysis': analysis,
            'margin': required_margin
        }
        
        # 実際の取引実行
        logger.info(f"売り取引を実行: {asset} @ ${position['entry_price']:.5f}, "
                   f"ロット数: {lot_size:.2f}, ポジションサイズ: ${position_size:,.2f}, "
                   f"投資額（証拠金）: ${investment:.2f}, 必要証拠金: ${required_margin:.4f}, レバレッジ: {current_leverage:.1f}x")
        
        # EXNESSに実際の注文を送信（データソースがEXNESSの場合）
        mt5_ticket = None
        if self.data_source_setting == 'exness' and self.price_fetcher.using_exness:
            logger.info(f"EXNESSへの注文送信を試行: {asset} SELL {lot_size:.2f}ロット")
            mt5_ticket = self._place_order_to_exness(asset, 'SELL', investment, current_leverage, position['entry_price'])
            if mt5_ticket:
                position['mt5_ticket'] = mt5_ticket
                logger.info(f"EXNESS注文が実行されました: ticket={mt5_ticket}")
            else:
                logger.warning("EXNESS注文の実行に失敗しました。シミュレーションモードで続行します。")
        else:
            logger.debug(f"EXNESS接続状態: data_source={self.data_source_setting}, using_exness={self.price_fetcher.using_exness}")
        
        self.active_positions.append(position)
        self.risk_manager.reserve_margin(required_margin)
        self.risk_manager.record_trade(investment)
        
        # EXNESS取引の場合、残高を同期して証拠金が引かれた状態を反映
        if self.data_source_setting == 'exness' and self.price_fetcher.using_exness and mt5_ticket:
            # 注文成功後、残高が更新されるまで待機してから残高を同期（複数回試行）
            for retry in range(5):  # リトライ回数を増やす
                time.sleep(3)  # 3秒待機（EXNESS側の更新を待つ）
                if self._sync_account_balance():
                    logger.info(f"取引開始後の残高同期成功（リトライ {retry + 1}/5）")
                    # EXNESSの実際の使用証拠金を取得して同期
                    self._sync_margin_from_exness()
                    break
                else:
                    logger.warning(f"取引開始後の残高同期失敗（リトライ {retry + 1}/5）")
    
    def _check_active_positions(self):
        """アクティブなポジションをチェックして決済"""
        if not self.active_positions:
            return
        
        current_time = datetime.now()
        asset = self.trading_config.get('asset')
        current_price = self.price_fetcher.get_current_price(asset)
        
        positions_to_close = []
        
        for position in self.active_positions[:]:  # コピーを作成して安全に反復
            # entry_timeが文字列の場合はdatetimeオブジェクトに変換
            entry_time = position.get('entry_time')
            if isinstance(entry_time, str):
                try:
                    # ISO形式の文字列をパース
                    if 'T' in entry_time:
                        entry_time = datetime.fromisoformat(entry_time.replace('Z', '+00:00'))
                    else:
                        # その他の形式を試行
                        entry_time = datetime.strptime(entry_time, "%Y-%m-%d %H:%M:%S")
                except (ValueError, AttributeError) as e:
                    logger.error(f"entry_timeのパースに失敗: {entry_time}, エラー: {e}")
                    # パースに失敗した場合は現在時刻を使用（安全のため）
                    entry_time = current_time
                    position['entry_time'] = entry_time
            elif not isinstance(entry_time, datetime):
                # datetimeオブジェクトでない場合は現在時刻を使用
                logger.warning(f"entry_timeが不正な型です: {type(entry_time)}, 現在時刻を使用します")
                entry_time = current_time
                position['entry_time'] = entry_time
            
            elapsed_time = (current_time - entry_time).total_seconds() / 60
            duration = position.get('duration', 1)
            
            # デバッグログ（経過時間を常にログ出力して確認）
            logger.debug(f"ポジションチェック: {position['id']} | エントリー: {entry_time.strftime('%Y-%m-%d %H:%M:%S')} | 現在: {current_time.strftime('%Y-%m-%d %H:%M:%S')} | 経過: {elapsed_time:.2f}分 / 設定: {duration}分")
            
            # 取引時間が経過したかチェック（最優先）
            # 経過時間が設定時間以上の場合にクローズ
            # 1分の取引時間の場合、1分（60秒）経過したら確実にクローズ
            if elapsed_time >= duration:
                logger.info(f"✅ 取引時間経過: {position['id']} (経過時間: {elapsed_time:.2f}分 / 設定: {duration}分)")
                positions_to_close.append(position)
                continue
            
            # デバッグログ（1分の取引時間の場合、50秒以上経過したらログを出力）
            if duration <= 1 and elapsed_time >= 0.83:  # 50秒以上経過
                logger.info(f"⏰ ポジション監視中: {position['id']} (経過時間: {elapsed_time:.2f}分 / 設定: {duration}分) - まもなく決済されます")
            
            # 価格が取得できない場合は時間ベースのクローズのみ実行
            if current_price is None:
                logger.debug(f"現在価格が取得できません: {asset}。時間ベースのクローズのみ実行します。")
                continue
            
            # ストップロス/利益確定チェック
            if position['type'] == 'BUY':
                price_change = ((current_price - position['entry_price']) / position['entry_price']) * 100
            else:  # SELL
                price_change = ((position['entry_price'] - current_price) / position['entry_price']) * 100
            
            risk_config = self.trading_config.get('risk_management', {})
            stop_loss = risk_config.get('stop_loss_percentage', 2)
            take_profit = risk_config.get('take_profit_percentage', 3)
            
            if price_change <= -stop_loss:
                logger.warning(f"ストップロス: {position['id']} ({price_change:.2f}%)")
                positions_to_close.append(position)
            elif price_change >= take_profit:
                logger.info(f"利益確定: {position['id']} ({price_change:.2f}%)")
                positions_to_close.append(position)
        
        # ポジションをクローズ
        for position in positions_to_close:
            self._close_position(position, current_price)
    
    def _close_position(self, position: Dict, exit_price: Optional[float] = None):
        """ポジションをクローズ"""
        if exit_price is None:
            exit_price = self.price_fetcher.get_current_price(position['asset'])
            if exit_price is None:
                exit_price = position['entry_price']
                logger.warning(f"現在価格が取得できなかったため、エントリー価格を使用: {position['id']}")
        
        # 損益計算（レバレッジを考慮）
        entry_price = position['entry_price']
        investment = position['investment']
        current_leverage = self.risk_manager.current_leverage
        
        # ポジションサイズを取得（ロット数から計算された値を使用）
        position_size = position.get('position_size')
        if not position_size:
            # 後方互換性: ロット数が保存されていない場合は投資額から計算
            position_size = investment * current_leverage
        
        # ロット数を取得
        lot_size = position.get('lot_size', 0.01)
        
        if position['type'] == 'BUY':
            price_change = ((exit_price - entry_price) / entry_price) * 100
        else:  # SELL
            price_change = ((entry_price - exit_price) / entry_price) * 100
        
        # 損益計算: ポジションサイズ × 価格変動率
        # ポジションサイズ = ロット数 × 1ロットの金額
        profit_loss = (position_size * price_change) / 100
        
        logger.debug(f"損益計算: {position['id']} | "
                    f"タイプ: {position['type']} | "
                    f"エントリー: ${entry_price:.5f} | "
                    f"エグジット: ${exit_price:.5f} | "
                    f"価格変動: {price_change:.2f}% | "
                    f"ロット数: {lot_size:.2f} | "
                    f"投資額（証拠金）: ${investment:.2f} | "
                    f"レバレッジ: {current_leverage:.1f}x | "
                    f"ポジションサイズ: ${position_size:.2f} | "
                    f"損益: ${profit_loss:.2f}")
        
        trade_result = {
            'position_id': position['id'],
            'asset': position['asset'],
            'type': position['type'],
            'entry_price': position['entry_price'],
            'exit_price': exit_price,
            'investment': position['investment'],
            'price_change': price_change,
            'profit_loss': profit_loss,
            'entry_time': position['entry_time'],
            'exit_time': datetime.now(),
            'duration': (datetime.now() - position['entry_time']).total_seconds() / 60
        }
        
        self.trade_history.append(trade_result)
        self.active_positions.remove(position)
        self.risk_manager.release_margin(position.get('margin', 0.0))
        
        # 統計を更新（daily_statsが正しく初期化されていることを確認）
        if not isinstance(self.daily_stats, dict):
            logger.error("daily_statsが辞書型ではありません。再初期化します。")
            self.daily_stats = {
                'total_trades': 0,
                'winning_trades': 0,
                'losing_trades': 0,
                'total_profit': 0.0,
                'total_loss': 0.0,
                'start_time': datetime.now()
            }
        
        # キーが存在しない場合は初期化
        if 'total_trades' not in self.daily_stats:
            self.daily_stats['total_trades'] = 0
        if 'winning_trades' not in self.daily_stats:
            self.daily_stats['winning_trades'] = 0
        if 'losing_trades' not in self.daily_stats:
            self.daily_stats['losing_trades'] = 0
        if 'total_profit' not in self.daily_stats:
            self.daily_stats['total_profit'] = 0.0
        if 'total_loss' not in self.daily_stats:
            self.daily_stats['total_loss'] = 0.0
        
        old_total_trades = self.daily_stats['total_trades']
        old_total_profit = self.daily_stats['total_profit']
        old_total_loss = self.daily_stats['total_loss']
        
        self.daily_stats['total_trades'] = old_total_trades + 1
        if profit_loss > 0:
            self.daily_stats['winning_trades'] = self.daily_stats['winning_trades'] + 1
            self.daily_stats['total_profit'] = old_total_profit + profit_loss
            logger.debug(f"統計更新: 利益 ${profit_loss:.2f} を追加。総利益: ${old_total_profit:.2f} -> ${self.daily_stats['total_profit']:.2f}")
        elif profit_loss < 0:
            self.daily_stats['losing_trades'] = self.daily_stats['losing_trades'] + 1
            self.daily_stats['total_loss'] = old_total_loss + abs(profit_loss)
            logger.debug(f"統計更新: 損失 ${abs(profit_loss):.2f} を追加。総損失: ${old_total_loss:.2f} -> ${self.daily_stats['total_loss']:.2f}")
        else:
            # profit_loss == 0 の場合は引き分けとして扱う
            logger.debug(f"統計更新: 損益なし (${profit_loss:.2f})")
        
        # リスク管理を更新
        self.risk_manager.record_result(profit_loss)
        
        net_profit = self.daily_stats['total_profit'] - self.daily_stats['total_loss']
        logger.info(f"ポジションクローズ: {position['id']} | "
                   f"損益: ${profit_loss:.2f} ({price_change:.2f}%) | "
                   f"総利益: ${self.daily_stats['total_profit']:.2f} | "
                   f"総損失: ${self.daily_stats['total_loss']:.2f} | "
                   f"純利益: ${net_profit:.2f}")
        
        # EXNESSに実際の決済注文を送信（データソースがEXNESSの場合）
        if self.data_source_setting == 'exness' and self.price_fetcher.using_exness:
            mt5_ticket = position.get('mt5_ticket')
            if mt5_ticket:
                logger.info(f"EXNESSポジションのクローズを試行: ticket={mt5_ticket}")
                success = self._close_order_on_exness(mt5_ticket)
                if success:
                    logger.info(f"EXNESSポジションをクローズしました: ticket={mt5_ticket}, 損益: ${profit_loss:.2f}")
                    # 決済が成功した場合、残高が更新されるまで待機してから残高を同期（複数回試行）
                    for retry in range(5):  # リトライ回数を増やす
                        time.sleep(3)  # 3秒待機（EXNESS側の更新を待つ）
                        if self._sync_account_balance():
                            logger.info(f"決済後の残高同期成功（リトライ {retry + 1}/5）")
                            # EXNESSの実際の使用証拠金を取得して同期
                            self._sync_margin_from_exness()
                            break
                        else:
                            logger.warning(f"決済後の残高同期失敗（リトライ {retry + 1}/5）")
                else:
                    logger.warning(f"EXNESSポジションのクローズに失敗しました: ticket={mt5_ticket}")
            else:
                # チケットがない場合（シミュレーションモードまたは注文失敗時）
                logger.info(f"EXNESSポジションのチケットが見つかりません: {position['id']} (シミュレーションモードで決済)")
                # シミュレーションモードでも残高を同期（損益を反映）
                self._sync_account_balance()
        else:
            # シミュレーションモードの場合も残高を同期（損益を反映）
            if self.data_source_setting == 'exness':
                logger.info("シミュレーションモード: 残高を同期します")
                self._sync_account_balance()
    
    def _sync_account_balance(self):
        """EXNESSからアカウント残高を取得して同期"""
        try:
            logger.debug("EXNESS残高同期を開始...")
            account_info = self.price_fetcher.exness_connector.get_account_info()
            if account_info:
                old_balance = self.risk_manager.account_balance
                new_balance = account_info['balance']
                equity = account_info.get('equity', new_balance)  # 純資産（未決済損益を含む）
                margin = account_info.get('margin', 0.0)  # 使用証拠金
                free_margin = account_info.get('free_margin', 0.0)  # 自由証拠金
                
                # 残高を更新
                self.risk_manager.account_balance = new_balance
                
                # 設定も更新
                self.trading_config['account_balance'] = new_balance
                
                # Streamlitのsession_stateも更新（UIに反映するため）
                # バックグラウンドスレッドからはアクセスできないため、エラーを無視
                # get_script_run_ctx()を呼び出すと警告が出力されるため、直接session_stateにアクセスを試みる
                try:
                    # streamlitがインポート可能かどうかを確認
                    try:
                        import streamlit as st
                    except ImportError:
                        # streamlitがインポートできない場合はスキップ
                        return
                    
                    # get_script_run_ctx()を呼び出さずに、直接session_stateにアクセスを試みる
                    # エラーが発生した場合はスキップ
                    try:
                        # session_stateにアクセスを試みる（コンテキストがない場合はRuntimeErrorが発生）
                        if hasattr(st, 'session_state') and st.session_state is not None:
                            if 'config' in st.session_state:
                                st.session_state.config['account_balance'] = new_balance
                    except (RuntimeError, AttributeError):
                        # session_stateへのアクセスに失敗した場合（コンテキストがない場合）、スキップ
                        pass
                except Exception:
                    # すべてのエラーをキャッチしてスキップ
                    pass
                
                if abs(new_balance - old_balance) > 0.01:  # 0.01ドル以上の変化がある場合
                    logger.info("✅ EXNESS残高を同期: $%.2f -> $%.2f (変化: $%.2f) [純資産: $%.2f, 使用証拠金: $%.2f, 自由証拠金: $%.2f]",
                               old_balance, new_balance, new_balance - old_balance, equity, margin, free_margin)
                else:
                    logger.debug("EXNESS残高を同期: $%.2f (変化なし) [純資産: $%.2f, 使用証拠金: $%.2f, 自由証拠金: $%.2f]", 
                               new_balance, equity, margin, free_margin)
                
                self.last_balance_sync = datetime.now()
                return True
            else:
                logger.error("❌ EXNESSアカウント情報が取得できませんでした")
                return False
        except Exception as exc:
            logger.error("❌ EXNESS残高の同期に失敗: %s", exc, exc_info=True)
            return False
    
    def _sync_margin_from_exness(self):
        """EXNESSから実際の使用証拠金を取得して同期"""
        try:
            account_info = self.price_fetcher.exness_connector.get_account_info()
            if account_info:
                exness_margin = account_info.get('margin', 0.0)  # EXNESSの実際の使用証拠金
                old_used_margin = self.risk_manager.used_margin
                
                # EXNESSの実際の使用証拠金を反映
                self.risk_manager.used_margin = exness_margin
                
                if abs(exness_margin - old_used_margin) > 0.01:
                    logger.info("✅ EXNESS使用証拠金を同期: $%.2f -> $%.2f (変化: $%.2f)",
                               old_used_margin, exness_margin, exness_margin - old_used_margin)
                else:
                    logger.debug("EXNESS使用証拠金を同期: $%.2f (変化なし)", exness_margin)
                
                return True
            else:
                logger.warning("EXNESSアカウント情報が取得できず、使用証拠金を同期できませんでした")
                return False
        except Exception as exc:
            logger.error("❌ EXNESS使用証拠金の同期に失敗: %s", exc, exc_info=True)
            return False
    
    def _sync_account_balance_if_needed(self):
        """必要に応じてEXNESSから残高と使用証拠金を同期"""
        if self.last_balance_sync is None:
            self._sync_account_balance()
            # 使用証拠金も同期
            if self.data_source_setting == 'exness' and self.price_fetcher.using_exness:
                self._sync_margin_from_exness()
        else:
            elapsed = (datetime.now() - self.last_balance_sync).total_seconds()
            if elapsed >= self.sync_balance_interval:
                self._sync_account_balance()
                # 使用証拠金も同期
                if self.data_source_setting == 'exness' and self.price_fetcher.using_exness:
                    self._sync_margin_from_exness()

    def _print_statistics(self):
        """統計情報を表示"""
        stats = self.daily_stats
        win_rate = (stats['winning_trades'] / stats['total_trades'] * 100) if stats['total_trades'] > 0 else 0
        net_profit = stats['total_profit'] - stats['total_loss']
        
        logger.info("=== 取引統計 ===")
        logger.info(f"総取引数: {stats['total_trades']}")
        logger.info(f"勝ち: {stats['winning_trades']} | 負け: {stats['losing_trades']}")
        logger.info(f"勝率: {win_rate:.2f}%")
        logger.info(f"総利益: ${stats['total_profit']:.2f}")
        logger.info(f"総損失: ${stats['total_loss']:.2f}")
        logger.info(f"純利益: ${net_profit:.2f}")
        logger.info("使用証拠金: $%.2f / 利用可能証拠金: $%.2f / レバレッジ: %.1fx",
                    self.risk_manager.used_margin,
                    self.risk_manager.available_margin,
                    self.risk_manager.current_leverage)

    def _log_data_source_transition(self):
        """データソースの切り替わりを検知してログを残す"""
        active_source = "EXNESS API" if self.price_fetcher.using_exness else "シミュレーション"
        if active_source != self._current_price_source:
            logger.info("価格データソース: %s", active_source)
            self._current_price_source = active_source

    def _update_instrument_margin_info(self, asset: str):
        """EXNESSのmarginRate情報を取得してリスク管理へ渡す"""
        connector = getattr(self.price_fetcher, "exness_connector", None)
        if not connector or not connector.is_configured:
            return

        refresh = False
        if self.last_margin_refresh is None:
            refresh = True
        elif datetime.now() - self.last_margin_refresh > timedelta(minutes=30):
            refresh = True

        details = connector.get_instrument_details(asset)
        if not details:
            return

        margin_rate = None
        for key in ('marginrate', 'margin_rate'):
            if key in details and details[key]:
                margin_rate = float(details[key])
                break

        if not margin_rate:
            return

        self.exness_margin_info = details
        self.last_margin_refresh = datetime.now()
        self.risk_manager.update_margin_rate(margin_rate)

    def _place_order_to_exness(self, asset: str, order_type: str, investment: float, 
                               leverage: float, entry_price: float) -> Optional[int]:
        """
        EXNESSに注文を送信
        
        Args:
            asset: 資産名
            order_type: 注文タイプ（'BUY' または 'SELL'）
            investment: 投資額（USD）- ロット数から計算された値
            leverage: レバレッジ
            entry_price: エントリー価格
        
        Returns:
            MT5のチケット番号、失敗した場合はNone
        """
        try:
            # ロット数を取得（設定から直接取得）
            lot_size = self.trading_config.get('lot_size', 0.01)
            volume = float(lot_size)
            
            # ロット数が設定されていない場合は、投資額から逆算
            if volume <= 0:
                # 銘柄情報を取得して1ロットの金額を計算
                instrument_details = self.price_fetcher.exness_connector.get_instrument_details(asset)
                if not instrument_details:
                    logger.error(f"銘柄情報が取得できません: {asset}")
                    return None
                
                lot_size_usd = instrument_details.get('lot_size_usd', 100000)  # デフォルト: $100,000
                if lot_size_usd <= 0:
                    lot_size_usd = 100000
                
                # 投資額からロット数を計算: 投資額 = (ロット数 × 1ロットの金額) / レバレッジ
                # ロット数 = (投資額 × レバレッジ) / 1ロットの金額
                position_size = investment * leverage
                volume = position_size / lot_size_usd
            
            # 最小ロット数（通常0.01ロット）
            min_volume = 0.01
            if volume < min_volume:
                logger.warning(f"計算されたロット数が最小値未満です: {volume:.4f} < {min_volume}。最小ロット数を使用します。")
                volume = min_volume
            
            # ロット数を0.01の倍数に丸める
            volume = round(volume / 0.01) * 0.01
            
            # ストップロスとテイクプロフィットを計算
            risk_config = self.trading_config.get('risk_management', {})
            stop_loss_pct = risk_config.get('stop_loss_percentage', 2.0)
            take_profit_pct = risk_config.get('take_profit_percentage', 3.0)
            
            if order_type == 'BUY':
                sl = entry_price * (1 - stop_loss_pct / 100)
                tp = entry_price * (1 + take_profit_pct / 100)
            else:  # SELL
                sl = entry_price * (1 + stop_loss_pct / 100)
                tp = entry_price * (1 - take_profit_pct / 100)
            
            # EXNESSに注文を送信
            logger.debug(f"EXNESS注文送信パラメータ: symbol={asset}, order_type={order_type}, volume={volume:.2f}, "
                        f"entry_price={entry_price:.5f}, sl={sl:.5f}, tp={tp:.5f}")
            result = self.price_fetcher.exness_connector.place_order(
                symbol=asset,
                order_type=order_type,
                volume=volume,
                price=None,  # 成行注文
                sl=sl,
                tp=tp,
                comment=f"AutoTrade_{order_type}_{int(time.time())}"
            )
            
            if result:
                logger.info(f"EXNESS注文を送信しました: {order_type} {volume:.2f}ロット @ {entry_price:.5f} "
                           f"(ticket={result['ticket']}, SL={sl:.5f}, TP={tp:.5f})")
                return result['ticket']
            else:
                # より詳細なエラー情報を取得
                connector = self.price_fetcher.exness_connector
                if not connector.is_configured:
                    logger.error(f"EXNESS接続が設定されていません: {asset} {order_type}")
                elif not connector.is_connected:
                    logger.error(f"EXNESSに接続されていません: {asset} {order_type}")
                else:
                    logger.error(f"EXNESS注文の送信に失敗しました: {asset} {order_type} (volume={volume:.2f})")
                return None
                
        except Exception as exc:
            logger.error(f"EXNESS注文送信エラー: {exc}", exc_info=True)
            return None

    def _close_order_on_exness(self, ticket: int) -> bool:
        """
        EXNESSのポジションをクローズ
        
        Args:
            ticket: MT5のチケット番号
        
        Returns:
            成功した場合True
        """
        try:
            return self.price_fetcher.exness_connector.close_position(ticket)
        except Exception as exc:
            logger.error(f"EXNESSポジションクローズエラー: {exc}", exc_info=True)
            return False

