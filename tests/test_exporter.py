from __future__ import annotations

import pytest

from rsync_net_exporter.exporter import FileSystemMetric, parse_quota, set_metrics
from rsync_net_exporter.prom import (
    BILLED_USAGE,
    CUSTOM_SNAPSHOTS,
    FILES_USED,
    FILESYSTEM_USAGE,
    FREE_SNAPSHOTS,
    HARD_QUOTA,
    SOFT_QUOTA,
)


@pytest.fixture(autouse=True)
def clear_metrics() -> None:
    for metric in (
        BILLED_USAGE,
        CUSTOM_SNAPSHOTS,
        FILES_USED,
        FILESYSTEM_USAGE,
        FREE_SNAPSHOTS,
        HARD_QUOTA,
        SOFT_QUOTA,
    ):
        metric.clear()


def test_parse_quota_reads_rows_and_optional_custom_snapshots() -> None:
    output = """Disk Quotas for account
Filesystem Usage Soft Quota Hard Quota Files Billed Usage Free Snaps Custom Snaps
home 10.5 20 25 100 12.5 3 2
archive 5 10 15 50 6 1
"""

    assert parse_quota(output) == [
        {
            "name": "home",
            "usage": 10.5,
            "soft_quota": 20.0,
            "hard_quota": 25.0,
            "files": 100,
            "billed_usage": 12.5,
            "free_snaps": 3.0,
            "custom_snaps": 2.0,
        },
        {
            "name": "archive",
            "usage": 5.0,
            "soft_quota": 10.0,
            "hard_quota": 15.0,
            "files": 50,
            "billed_usage": 6.0,
            "free_snaps": 1.0,
            "custom_snaps": None,
        },
    ]


def test_parse_quota_rejects_output_without_filesystem_rows() -> None:
    with pytest.raises(ValueError, match="No filesystem quota rows"):
        parse_quota("Disk Quotas for account\nFilesystem Usage Soft Quota\n")


def test_parse_quota_rejects_truncated_data_row() -> None:
    output = """home 10 20 25 100 12 3 2
archive 5 10 15 50
"""

    with pytest.raises(ValueError, match="Incomplete quota row"):
        parse_quota(output)


def test_set_metrics_removes_filesystems_missing_from_latest_scrape() -> None:
    old: FileSystemMetric = {
        "name": "old",
        "usage": 1.0,
        "soft_quota": 2.0,
        "hard_quota": 3.0,
        "files": 4,
        "billed_usage": 5.0,
        "free_snaps": 6.0,
        "custom_snaps": 7.0,
    }
    new: FileSystemMetric = {
        "name": "new",
        "usage": 1.0,
        "soft_quota": 2.0,
        "hard_quota": 3.0,
        "files": 4,
        "billed_usage": 5.0,
        "free_snaps": 6.0,
        "custom_snaps": None,
    }

    set_metrics([old])
    set_metrics([new])

    usage_samples = next(iter(FILESYSTEM_USAGE.collect())).samples
    custom_snapshot_samples = next(iter(CUSTOM_SNAPSHOTS.collect())).samples
    assert [(sample.labels["name"], sample.value) for sample in usage_samples] == [("new", 1.0)]
    assert custom_snapshot_samples == []
    assert SOFT_QUOTA.labels(name="new")._value.get() == 2.0
    assert HARD_QUOTA.labels(name="new")._value.get() == 3.0
    assert FILES_USED.labels(name="new")._value.get() == 4
    assert BILLED_USAGE.labels(name="new")._value.get() == 5.0
    assert FREE_SNAPSHOTS.labels(name="new")._value.get() == 6.0
