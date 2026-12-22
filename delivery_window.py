from datetime import datetime
from typing import Any, Dict, Optional

from homeassistant.util import dt as dt_util


def _parse(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = dt_util.parse_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
    return parsed


def get_delivery_window(
    shipment: Dict[str, Any],
) -> tuple[Optional[datetime], Optional[datetime]]:
    frame = shipment.get("estimatedDeliveryTimeFrame")
    if not isinstance(frame, dict):
        frame = {}
    start = _parse(frame.get("estimatedFrom")) or _parse(
        shipment.get("estimatedTimeOfDelivery")
    )
    end = _parse(frame.get("estimatedThrough"))
    return start, end


def delivery_window_active(shipment: Dict[str, Any], now: datetime) -> bool:
    start, end = get_delivery_window(shipment)
    if start is None or end is None:
        return False
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt_util.get_default_time_zone())
    return start <= now <= end


def _format_moment(value: datetime) -> str:
    return value.strftime("%d.%m.%Y, %H:%M")


def format_delivery_window(shipment: Dict[str, Any]) -> Optional[str]:
    start, end = get_delivery_window(shipment)
    if start is None and end is None:
        remark = shipment.get("estimatedTimeOfDeliveryRemark")
        return remark if isinstance(remark, str) and remark else None
    if start is not None:
        start = dt_util.as_local(start)
    if end is not None:
        end = dt_util.as_local(end)
    if start is not None and end is not None:
        if start.date() == end.date():
            return f"{_format_moment(start)} - {end:%H:%M}"
        return f"{_format_moment(start)} - {_format_moment(end)}"
    return _format_moment(start or end)
