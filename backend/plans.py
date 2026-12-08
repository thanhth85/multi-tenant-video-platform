"""Versioned commercial assumptions and deterministic storage/billing arithmetic."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

TB = Decimal(10) ** 12
HOT_USD_PER_TB_MONTH = Decimal(40)
ARCHIVE_USD_PER_TB_MONTH = Decimal(15)
EGRESS_USD_PER_TB = Decimal(120)


def money(amount):
    return str(Decimal(amount).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def simulate(plan, cameras, bitrate_mbps, retention_days, mode, event_duty_cycle,
             archive_tb=0, egress_tb=0):
    cameras = int(cameras)
    bitrate = Decimal(str(bitrate_mbps))
    retention = int(retention_days)
    duty = Decimal(str(event_duty_cycle)) if mode == 'event' else Decimal(1)
    archive, egress = Decimal(str(archive_tb)), Decimal(str(egress_tb))
    if (not 0 <= cameras <= int(plan['camera_limit']) or not 0 < bitrate <= 30
            or not 1 <= retention <= int(plan['max_retention_days'])
            or mode not in ('continuous', 'event') or not 0 <= duty <= 1
            or archive < 0 or egress < 0):
        raise ValueError('Outside plan limits or invalid assumption')
    hot_tb = Decimal(cameras) * bitrate * Decimal(1_000_000) / 8 * Decimal(86400) * retention * duty / TB
    hot_over = max(Decimal(0), hot_tb - Decimal(plan['hot_included_tb']))
    estimate = (Decimal(plan['monthly_usd']) + hot_over * HOT_USD_PER_TB_MONTH
                + archive * ARCHIVE_USD_PER_TB_MONTH + egress * EGRESS_USD_PER_TB)
    return {'hot_tb': str(hot_tb.quantize(Decimal('0.001'))),
            'hot_overage_tb': str(hot_over.quantize(Decimal('0.001'))),
            'monthly_usd_estimate': money(estimate),
            'assumptions': {'cameras': cameras, 'bitrate_mbps': str(bitrate),
                            'retention_days': retention, 'record_mode': mode,
                            'event_duty_cycle': str(duty), 'archive_tb': str(archive),
                            'egress_tb': str(egress)}}


def month_bounds(month):
    try:
        year, number = (int(p) for p in month.split('-'))
        if not 2000 <= year <= 2100 or not 1 <= number <= 12 or month != f'{year:04d}-{number:02d}':
            raise ValueError()
        start = datetime(year, number, 1, tzinfo=timezone.utc)
        end = datetime(year + (number == 12), (number % 12) + 1, 1, tzinfo=timezone.utc)
        return start, end
    except (ValueError, TypeError) as exc:
        raise ValueError('Month must be YYYY-MM') from exc


def replay_invoice(plan, month, events):
    """Integrate hot/archive balance over UTC time; replay is independent of ingest order."""
    start, end = month_bounds(month)
    hot = archive = 0
    hot_over_seconds = archive_seconds = egress_bytes = 0
    cursor = start
    for event in sorted(events, key=lambda e: (e['occurred_at'], str(e['event_key']))):
        at = event['occurred_at']
        if at.tzinfo is None:
            raise ValueError('Event timestamps must have a timezone')
        if at >= end:
            break
        if at >= start:
            seconds = Decimal(str((at - cursor).total_seconds()))
            hot_over_seconds += max(0, hot - int(Decimal(plan['hot_included_tb']) * TB)) * seconds
            archive_seconds += archive * seconds
            cursor = at
            egress_bytes += int(event['egress_bytes'])
        hot += int(event['hot_delta_bytes'])
        archive += int(event['archive_delta_bytes'])
        if hot < 0 or archive < 0:
            raise ValueError('Ledger balance cannot be negative')
    seconds = Decimal(str((end - cursor).total_seconds()))
    hot_over_seconds += max(0, hot - int(Decimal(plan['hot_included_tb']) * TB)) * seconds
    archive_seconds += archive * seconds
    month_seconds = Decimal(str((end - start).total_seconds()))
    hot_tb_month = Decimal(hot_over_seconds) / TB / month_seconds
    archive_tb_month = Decimal(archive_seconds) / TB / month_seconds
    egress_tb = Decimal(egress_bytes) / TB
    return {'month': month, 'plan_code': plan['code'], 'plan_version': plan['version'],
            'hot_overage_tb_month': str(hot_tb_month.quantize(Decimal('0.000001'))),
            'archive_tb_month': str(archive_tb_month.quantize(Decimal('0.000001'))),
            'egress_tb': str(egress_tb.quantize(Decimal('0.000001'))),
            'monthly_usd_preview': money(Decimal(plan['monthly_usd'])
                + hot_tb_month * HOT_USD_PER_TB_MONTH
                + archive_tb_month * ARCHIVE_USD_PER_TB_MONTH
                + egress_tb * EGRESS_USD_PER_TB),
            'provisional': True}
