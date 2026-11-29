"""Hard configuration. Every threshold, size and limit lives here, in code.

The model (Jev or Opus) never reads or writes these values. They are frozen
dataclasses so nothing at runtime can mutate them.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SYMBOL = "XAUUSD"


@dataclass(frozen=True)
class RiskLimits:
    max_drawdown_pct: float = 0.15          # peak-to-trough equity, hard kill
    max_daily_loss_pct: float = 0.03        # realized + unrealized vs. day open
    max_position_oz: float = 50.0           # absolute inventory cap (troy oz)
    max_risk_per_trade_pct: float = 0.01    # equity at risk to the stop, per trade
    max_spread_usd: float = 0.80            # refuse to trade wider than this
    max_snapshot_age_ms: int = 2_000        # stale data -> no trade
    event_blackout_min: int = 30            # no new risk +-N min around tier-1 events
    flatten_before_weekend_min: int = 60    # flatten N min before Friday close


@dataclass(frozen=True)
class GateConfig:
    min_setup_quality: int = 2
    min_direction_conf: float = 0.80        # strictly greater than
    escalate_below_conf: float = 0.60
    kelly_cap: float = 0.25                 # quarter Kelly, never more
    # Until the nightly review has enough resolved trades, Jev's probability is
    # shrunk toward 0.5 before Kelly. See agent/calibration.py.
    min_samples_for_calibration: int = 200
    reentry_cooldown_ms: int = 15 * 60_000   # no new entry within 15 min of any exit


@dataclass(frozen=True)
class CostModel:
    commission_usd_per_oz: float = 0.02
    slippage_usd: float = 0.10              # per fill, adverse
    # Spread is taken from the live book, not assumed.


@dataclass(frozen=True)
class AgentConfig:
    symbol: str = SYMBOL
    risk: RiskLimits = field(default_factory=RiskLimits)
    gate: GateConfig = field(default_factory=GateConfig)
    costs: CostModel = field(default_factory=CostModel)
    live_trading_enabled: bool = False      # flipped only by operator gate G6
    jev_timeout_ms: int = 250
    escalation_model: str = "claude-opus-5-5"
