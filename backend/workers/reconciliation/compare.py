"""Pure comparison of TenantDB usage, balances, and ready recording bytes."""


def compare_row(hot_events, archive_events, hot_balance, archive_balance, recording_bytes):
    checks = (
        ('hot_bytes', hot_events, hot_balance,
         'Sum of usage_events.hot_delta_bytes differs from usage_balances.hot_bytes'),
        ('archive_bytes', archive_events, archive_balance,
         'Sum of usage_events.archive_delta_bytes differs from usage_balances.archive_bytes'),
        ('recording_bytes', recording_bytes, archive_balance,
         'Sum of ready recordings.size_bytes differs from usage_balances.archive_bytes'),
    )
    return [{'kind': kind, 'expected_bytes': int(expected), 'actual_bytes': int(actual), 'detail': detail}
            for kind, expected, actual, detail in checks if int(expected) != int(actual)]
