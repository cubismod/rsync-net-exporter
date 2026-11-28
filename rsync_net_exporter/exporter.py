from __future__ import annotations

import logging
import time
from contextlib import suppress
from typing import TypedDict

import click
from dotenv import load_dotenv
from fabric import Connection
from prometheus_client import Gauge, start_http_server

from rsync_net_exporter.prom import (
    BILLED_USAGE,
    CUSTOM_SNAPSHOTS,
    FILES_USED,
    FILESYSTEM_USAGE,
    FREE_SNAPSHOTS,
    HARD_QUOTA,
    SOFT_QUOTA,
)

load_dotenv()

LOGGER = logging.getLogger(__name__)


class FileSystemMetric(TypedDict):
    name: str
    usage: float
    soft_quota: float
    hard_quota: float
    files: int
    billed_usage: float
    free_snaps: float
    custom_snaps: float | None


SCRAPE_SUCCESS = Gauge("rne_scrape_success", "Whether the last rsync.net quota scrape succeeded")
SCRAPE_DURATION = Gauge("rne_scrape_duration_seconds", "Duration of the last rsync.net quota scrape")
LAST_SCRAPE_TIMESTAMP = Gauge(
    "rne_last_scrape_timestamp_seconds", "Unix timestamp of the last successful rsync.net quota scrape"
)


def parse_quota(output: str) -> list[FileSystemMetric]:
    """Parse the whitespace-delimited rows printed by rsync.net's ``quota`` command."""
    metrics: list[FileSystemMetric] = []

    for line_number, line in enumerate(output.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("*"):
            continue

        parts = line.split()
        if parts[0].lower() in {"disk", "filesystem"}:
            continue
        if len(parts) < 7:
            if len(parts) > 1:
                try:
                    float(parts[1])
                except ValueError:
                    continue
                raise ValueError(f"Incomplete quota row at line {line_number}: {line}")  # noqa: TRY003
            continue
        if len(parts) > 8:
            raise ValueError(f"Unexpected quota row at line {line_number}: expected 7 or 8 columns")  # noqa: TRY003

        try:
            row: FileSystemMetric = {
                "name": parts[0],
                "usage": float(parts[1]),
                "soft_quota": float(parts[2]),
                "hard_quota": float(parts[3]),
                "files": int(parts[4]),
                "billed_usage": float(parts[5]),
                "free_snaps": float(parts[6]),
                "custom_snaps": float(parts[7]) if len(parts) == 8 else None,
            }
        except ValueError as error:
            raise ValueError(f"Invalid quota row at line {line_number}: {line}") from error  # noqa: TRY003
        metrics.append(row)

    if not metrics:
        raise ValueError("No filesystem quota rows found in quota command output")  # noqa: TRY003
    return metrics


def get_quota(user: str | None, endpoint: str) -> list[FileSystemMetric]:
    result = Connection(host=endpoint, user=user).run("quota", hide=True)
    return parse_quota(result.stdout)


def set_metrics(metrics: list[FileSystemMetric]) -> None:
    """Replace filesystem samples so removed filesystems do not remain stale."""
    metric_gauges: tuple[Gauge, ...] = (
        FILESYSTEM_USAGE,
        SOFT_QUOTA,
        HARD_QUOTA,
        FILES_USED,
        BILLED_USAGE,
        FREE_SNAPSHOTS,
        CUSTOM_SNAPSHOTS,
    )
    for gauge in metric_gauges:
        gauge.clear()

    for metric in metrics:
        labels = {"name": metric["name"]}
        FILESYSTEM_USAGE.labels(**labels).set(metric["usage"])
        SOFT_QUOTA.labels(**labels).set(metric["soft_quota"])
        HARD_QUOTA.labels(**labels).set(metric["hard_quota"])
        FILES_USED.labels(**labels).set(metric["files"])
        BILLED_USAGE.labels(**labels).set(metric["billed_usage"])
        FREE_SNAPSHOTS.labels(**labels).set(metric["free_snaps"])
        custom_snaps = metric.get("custom_snaps")
        if custom_snaps is not None:
            CUSTOM_SNAPSHOTS.labels(**labels).set(custom_snaps)


def scrape_once(user: str | None, endpoint: str) -> None:
    started = time.monotonic()
    try:
        metrics = get_quota(user, endpoint)
        set_metrics(metrics)
    except Exception:
        SCRAPE_SUCCESS.set(0)
        LOGGER.exception("Failed to scrape rsync.net quota from %s", endpoint)
        raise
    else:
        SCRAPE_SUCCESS.set(1)
        LAST_SCRAPE_TIMESTAMP.set(time.time())
    finally:
        SCRAPE_DURATION.set(time.monotonic() - started)


@click.command()
@click.option("--endpoint", envvar="RNE_ENDPOINT", required=True, help="rsync.net SSH hostname or endpoint")
@click.option("--user", envvar="RNE_USER", default=None, help="rsync.net SSH username")
@click.option(
    "--port",
    type=click.IntRange(min=1, max=65535),
    default=8000,
    envvar="RNE_EXPORTER_PORT",
    show_default=True,
    help="Port for the Prometheus metrics endpoint",
)
@click.option(
    "--interval",
    type=click.IntRange(min=1),
    default=300,
    envvar="RNE_SCRAPE_INTERVAL",
    show_default=True,
    help="Seconds between quota scrapes",
)
def exporter(endpoint: str, user: str | None, interval: int, port: int) -> None:
    """Export rsync.net quota metrics for Prometheus."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    start_http_server(port)
    LOGGER.info("Serving Prometheus metrics on port %d", port)

    while True:
        with suppress(Exception):
            # scrape_once logs the failure and updates the health gauge.
            scrape_once(user, endpoint)
        time.sleep(interval)


if __name__ == "__main__":
    exporter()
