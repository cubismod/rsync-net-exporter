# rsync.net Prometheus Exporter

A small Prometheus exporter that connects to an rsync.net account over SSH, runs its `quota` command, and exposes filesystem quota and snapshot metrics on `/metrics`.

## Requirements

- Python 3.10 or newer, or Docker
- SSH access to your rsync.net account (public-key authentication recommended)
- The remote account must be able to run `quota`

## Run locally

Install the package and its command with `uv`:

```bash
uv sync --no-dev
export RNE_ENDPOINT=storage.rsync.net
export RNE_USER=your-rsync-net-username
uv run rsync-net-exporter
```

The exporter listens on `http://0.0.0.0:8000/metrics` by default. It uses the SSH keys and SSH configuration available to the process. You can also provide options directly:

```bash
uv run rsync-net-exporter --endpoint storage.rsync.net --user your-rsync-net-username --port 9108 --interval 300
```

`--endpoint` is required; the other options have defaults. The equivalent environment variables are `RNE_USER`, `RNE_EXPORTER_PORT`, and `RNE_SCRAPE_INTERVAL`. Scrape interval and port must be positive (port range 1–65535).

## Run with Docker

Build the image from the repository root:

```bash
docker build -t rsync-net-exporter .
```

Provide an SSH key/configuration to the container and set the account details. For example, mount a dedicated SSH directory containing the key and a verified `known_hosts` entry:

```bash
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -p 8000:8000 \
  -e HOME=/ssh \
  -e RNE_ENDPOINT=storage.rsync.net \
  -e RNE_USER=your-rsync-net-username \
  -v "$HOME/.ssh:/ssh:ro" \
  rsync-net-exporter
```

Use a dedicated key directory rather than mounting unrelated credentials. The container does not prompt for missing settings; `RNE_ENDPOINT` is required.

## Prometheus configuration

```yaml
scrape_configs:
  - job_name: rsync-net
    static_configs:
      - targets: ["rsync-net-exporter:8000"]
```

## Metrics

Filesystem metrics have a `name` label taken from each row in the remote `quota` output. Numeric values are exported as reported by that command; the exporter does not convert storage units.

| Metric | Meaning |
| --- | --- |
| `rne_filesystem_usage` | Filesystem usage |
| `rne_filesystem_soft_quota` | Soft quota |
| `rne_filesystem_hard_quota` | Hard quota |
| `rne_filesystem_files_used` | Number of files |
| `rne_filesystem_billed_usage` | Billed usage |
| `rne_filesystem_free_snapshots` | Free snapshots |
| `rne_filesystem_custom_snapshots` | Custom snapshots (only when the quota output includes this value) |
| `rne_scrape_success` | `1` after a successful scrape, otherwise `0` |
| `rne_scrape_duration_seconds` | Duration of the most recent scrape |
| `rne_last_scrape_timestamp_seconds` | Unix timestamp of the last successful scrape |

If a scrape fails, the exporter logs the error, sets `rne_scrape_success` to `0`, keeps the last successful filesystem samples, and retries after the configured interval. Filesystems no longer returned by a successful scrape are removed from the exported metrics.

## Development

```bash
uv sync --all-groups
make test
make check
```
