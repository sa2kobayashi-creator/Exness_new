"""
リスク管理モジュール
取引のリスクを管理し、過度な損失を防ぐ
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class RiskManager:
    """リスク管理を行うクラス"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.risk_config = config.get('risk_management', {})
        
        self.daily_loss = 0.0
        self.daily_trades = 0
        self.consecutive_losses = 0
        self.last_reset_date = datetime.now().date()
        self.last_loss_time = None
        
        self.max_loss_per_day = self.risk_config.get('max_loss_per_day', 50)
        self.max_loss_percentage = self.risk_config.get('max_loss_percentage', 10)
        self.max_consecutive_losses = self.risk_config.get('max_consecutive_losses', 3)
        self.loss_cooldown_minutes = self.risk_config.get('loss_cooldown_minutes', 5)

        # 証拠金・レバレッジ関連
        self.account_balance = float(config.get('account_balance', 1000.0))
        self.base_leverage = max(float(config.get('leverage', 30.0)), 1.0)
        self.dynamic_margin_rate: Optional[float] = None
        self.dynamic_leverage: Optional[float] = None
        self.used_margin = 0.0
        self.last_required_margin = 0.0
    
    @property
    def current_leverage(self) -> float:
        if self.dynamic_leverage and self.dynamic_leverage > 0:
            return self.dynamic_leverage
        return self.base_leverage

    @property
    def available_margin(self) -> float:
        return max(self.account_balance - self.used_margin, 0.0)
    
    def reset_daily_stats(self):
        """日次統計をリセット"""
        today = datetime.now().date()
        if today != self.last_reset_date:
            self.daily_loss = 0.0
            self.daily_trades = 0
            self.consecutive_losses = 0
            self.last_reset_date = today
            self.last_loss_time = None
            logger.info("日次統計をリセットしました")
    
    def reset_margin_state(self):
        """証拠金の使用状況をリセット"""
        self.used_margin = 0.0
        self.last_required_margin = 0.0
    
    def can_trade(self) -> bool:
        """取引可能かどうかをチェック"""
        self.reset_daily_stats()
        
        # 日次損失制限チェック
        if self.daily_loss >= self.max_loss_per_day:
            logger.warning(f"日次損失制限に達しました: ${self.daily_loss:.2f} >= ${self.max_loss_per_day}")
            return False
        
        # 連続損失チェック
        if self.consecutive_losses >= self.max_consecutive_losses:
            if self.last_loss_time:
                cooldown = timedelta(minutes=self.loss_cooldown_minutes)
                if datetime.now() - self.last_loss_time >= cooldown:
                    logger.info("連続損失クールダウンが終了したため取引を再開します")
                    self.consecutive_losses = 0
                    self.last_loss_time = None
                else:
                    logger.warning(f"連続損失制限に達しました: {self.consecutive_losses} >= {self.max_consecutive_losses}")
                    return False
            else:
                logger.warning(f"連続損失制限に達しました: {self.consecutive_losses} >= {self.max_consecutive_losses}")
                return False
        
        return True
    
    def calculate_required_margin(self, investment: float) -> float:
        """必要証拠金を計算（投資額 / レバレッジ）"""
        leverage = max(self.current_leverage, 1.0)
        required_margin = investment / leverage
        logger.debug(f"証拠金計算: 投資額=${investment:.2f}, レバレッジ={leverage:.1f}x, 必要証拠金=${required_margin:.4f}")
        return required_margin

    def can_allocate_margin(self, required_margin: float) -> bool:
        remaining_loss_capacity = self.max_loss_per_day - self.daily_loss
        if remaining_loss_capacity <= 0:
            logger.warning("損失許容額が残っていません")
            return False

        if required_margin > self.available_margin:
            logger.warning("必要証拠金が利用可能額を超えています: $%.2f > $%.2f", required_margin, self.available_margin)
            return False

        if required_margin > self.account_balance:
            logger.warning("必要証拠金が口座残高を超えています: $%.2f > $%.2f", required_margin, self.account_balance)
            return False

        return True

    def check_investment(self, investment: float) -> bool:
        """投資額・証拠金条件を総合的にチェック"""
        # max_investmentの制限を削除（EXNESSでは利用可能な証拠金があれば取引可能）
        # 代わりに、利用可能な証拠金と口座残高をチェック
        max_investment = self.config.get('max_investment')
        
        # max_investmentが明示的に設定されている場合のみチェック
        # ただし、口座残高の90%を超える場合は警告（安全のため）
        if max_investment is not None and investment > max_investment:
            # 口座残高の90%を超える場合は警告のみ（ブロックしない）
            if investment > self.account_balance * 0.9:
                logger.warning("投資額が口座残高の90%を超えています: $%.2f > $%.2f (口座残高の90%%)", 
                             investment, self.account_balance * 0.9)
            else:
                logger.warning("投資額が最大値を超えています: $%.2f > $%.2f", investment, max_investment)
                return False

        remaining_loss_capacity = self.max_loss_per_day - self.daily_loss
        
        # レバレッジとストップロスを考慮した最大損失見積もり
        # ストップロスが設定されている場合、実際の最大損失は投資額より小さくなる
        risk_config = self.config.get('risk_management', {})
        stop_loss_percentage = risk_config.get('stop_loss_percentage', 2.0)
        leverage = max(self.current_leverage, 1.0)
        
        # レバレッジを考慮した最大損失見積もり
        # ストップロスが2%の場合、レバレッジ200xなら、投資額$100に対して最大損失は約$4
        # 計算式: (投資額 × ストップロス% × レバレッジ) / 100
        # ただし、証拠金が尽きる前に強制ロスカットされるため、最大損失は投資額（証拠金）まで
        estimated_max_loss = min(investment, (investment * stop_loss_percentage * leverage) / 100)
        
        if estimated_max_loss > remaining_loss_capacity:
            logger.warning("見積もり最大損失が残りの損失許容額を超えています: "
                          "投資額=$%.2f, レバレッジ=%.1fx, ストップロス=%.1f%%, "
                          "見積もり最大損失=$%.2f > 残り損失許容額=$%.2f", 
                          investment, leverage, stop_loss_percentage, 
                          estimated_max_loss, remaining_loss_capacity)
            logger.info("ヒント: 1日の最大損失制限を増やすか、投資額を減らしてください。")
            return False

        required_margin = self.calculate_required_margin(investment)
        if not self.can_allocate_margin(required_margin):
            return False

        self.last_required_margin = required_margin
        return True
    
    def reserve_margin(self, required_margin: float):
        self.used_margin += required_margin
        self.last_required_margin = required_margin
    
    def release_margin(self, released_margin: float):
        self.used_margin = max(self.used_margin - released_margin, 0.0)
    
    def record_trade(self, investment: float):
        """取引を記録"""
        self.daily_trades += 1
    
    def record_result(self, profit_loss: float):
        """取引結果を記録"""
        if profit_loss < 0:
            self.daily_loss += abs(profit_loss)
            self.consecutive_losses += 1
            self.last_loss_time = datetime.now()
        else:
            self.consecutive_losses = 0
            self.last_loss_time = None
        
        logger.debug(
            "リスク管理更新: 日次損失=$%.2f, 連続損失=%s, 使用証拠金=$%.2f",
            self.daily_loss,
            self.consecutive_losses,
            self.used_margin,
        )
    
    def update_margin_rate(self, margin_rate: Optional[float]):
        """EXNESSのmarginRateから動的レバレッジを更新"""
        if margin_rate and margin_rate > 0:
            self.dynamic_margin_rate = margin_rate
            self.dynamic_leverage = 1.0 / margin_rate
            logger.info("EXNESS marginRate=%.4f -> レバレッジ=%.1fx を適用します", margin_rate, self.dynamic_leverage)
    
    def get_risk_status(self) -> Dict:
        """リスク状態を取得"""
        return {
            'daily_loss': self.daily_loss,
            'max_daily_loss': self.max_loss_per_day,
            'remaining_capacity': self.max_loss_per_day - self.daily_loss,
            'consecutive_losses': self.consecutive_losses,
            'max_consecutive_losses': self.max_consecutive_losses,
            'cooldown_minutes': self.loss_cooldown_minutes,
            'last_loss_time': self.last_loss_time.isoformat() if self.last_loss_time else None,
            'can_trade': self.can_trade(),
            'account_balance': self.account_balance,
            'used_margin': self.used_margin,
            'available_margin': self.available_margin,
            'base_leverage': self.base_leverage,
            'current_leverage': self.current_leverage,
            'margin_rate': self.dynamic_margin_rate,
            'last_required_margin': self.last_required_margin,
        }

