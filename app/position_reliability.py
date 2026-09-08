from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

POSITION_TOLERANCE_SECONDS = 2.0

# 原因码
REASON_MISSING = "missing_position_or_duration"
REASON_EXCEEDS = "position_exceeds_duration"
REASON_OUT_OF_RANGE = "duration_out_of_range"

def evaluate_position_reliability(
    position: Any,
    duration: Any,
    duration_min_seconds: float,
    duration_max_seconds: float,
) -> tuple[bool, str | None]:
    """通用 position 可信度判定（跨平台，不止 QQ音乐）。

    返回 (reliable, reason)：reliable=True 时 reason=None；不可信时 reason 为原因码。
    规则：
      1) position/duration 都存在且 > 0；
      2) position <= duration + 2s 容差；
      3) duration 落在 [duration_min_seconds, duration_max_seconds]。
    任一不满足即不可信。
    """
    try:
        pos = float(position)
        dur = float(duration)
    except (TypeError, ValueError):
        return False, REASON_MISSING
    if not (pos > 0 and dur > 0):
        return False, REASON_MISSING
    if pos > dur + POSITION_TOLERANCE_SECONDS:
        return False, REASON_EXCEEDS
    if not (duration_min_seconds <= dur <= duration_max_seconds):
        return False, REASON_OUT_OF_RANGE
    return True, None

def format_skip_log(
    reason: str,
    position: Any,
    duration: Any,
    duration_min_seconds: float,
    duration_max_seconds: float,
    title: str,
) -> str:
    """构造 [INSERT-SKIP] 结构化单行，沿用项目 print 风格。"""
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    def _num(value: Any) -> str:
        try:
            return f"{float(value):.1f}"
        except (TypeError, ValueError):
            return "none"

    safe_title = str(title or "").replace('"', "'")
    return (
        f"[INSERT-SKIP] {timestamp} reason={reason} "
        f"position={_num(position)} duration={_num(duration)} "
        f"min={duration_min_seconds:g} max={duration_max_seconds:g} "
        f'title="{safe_title}"'
    )
