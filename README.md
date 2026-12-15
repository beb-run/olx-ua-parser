# OLX.ua Listing Parser

A fast, modular **OLX.ua** listing parser with both a **Python CLI** and a **local Web UI**. Built around two core market-research & trust-filtering workflows:

- **Sort by lister's account age** (`user.created`) — surface established sellers first (or newest accounts first) with deterministic tie-breaking.
- **Listing age threshold** — filter listings by original post age (`created_time`) or refresh/bump age (`last_refresh_time`) via CLI flags (`--min-age`, `--max-age`) or a live dual-thumb slider in the Web UI.

## Features

- **Dual Input Modes**: Paste any `olx.ua` search/category URL (with OLX friendly-links slug resolution) or search by keyword, city/region, radius, category ID, and price range.
- **Marketplace Filters**: Private vs. business sellers, exclude promoted/TOP ads (plus automatic cross-page deduplication), OLX Delivery only, condition (`new`/`used`), excluded keywords, and minimum seller account age.
- **SQLite History & Incremental Tracking**: Persists seen listings across runs, highlights newly appeared ads (`--only-new`), and detects asking-price drops (`price_delta`).
- **Proxy & Polite Rate Limiting**: HTTP/HTTPS/SOCKS5 proxy support (`--proxy` / `OLX_PROXY`), configurable request delay with jitter, concurrency limit, and exponential backoff on `429`/`5xx`.
- **CSV & JSON Export**: Export filtered/sorted results directly from CLI or Web UI.
- **Offline Sample Fixture Mode**: Explore the CLI, Web UI sliders, and SQLite tracking immediately with `--fixture` or the Web UI's **Load Sample Dataset** button.

## Installation

Requires Python 3.11+ and [`uv`](https://docs.astral.sh/uv/) (or standard `pip`).

```bash
git clone https://github.com/beb-run/olx-ua-parser.git
cd olx-ua-parser
uv venv
uv pip install -e ".[dev]"
```

## CLI Usage

```bash
# Search by keyword, keep listings posted within the last 72 hours, oldest seller accounts first
uv run olx-parser search --query "iphone 15" --city kyiv --max-age 72h --sort account-age-desc

# Paste any OLX.ua search URL, filter stale listings (>= 14 days old) from private sellers
uv run olx-parser search \
  --url "https://www.olx.ua/uk/elektronika/telefony-i-aksesuary/mobilnye-telefony-smartfony/kiev/?search%5Bfilter_float_price:to%5D=20000" \
  --min-age 14d \
  --seller-type private \
  --exclude-promoted \
  --delivery-only

# Use an HTTP or SOCKS5 proxy (required if running from a datacenter/VPS IP)
uv run olx-parser search --query "macbook" --proxy "socks5://user:pass@host:1080" --export results.csv

# Run offline using the bundled realistic OLX.ua fixture
uv run olx-parser search --fixture olx_parser/fixtures/sample_offers.json --max-age 7d --sort account-age-desc

# View saved SQLite run history
uv run olx-parser history
```

## Local Web UI

```bash
uv run olx-parser serve --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000` in your browser to:
- Run keyword or pasted-URL searches (or click **Load Sample Dataset** to try it immediately).
- Drag the **Listing Age Threshold** dual-range slider (`Min Age` ↔ `Max Age`) and **Min Seller Account Age** slider to re-filter results live without extra OLX requests.
- Switch between `Posted Date (created_time)` and `Refreshed Date (last_refresh_time)`.
- Sort by **Seller Account Age** (Oldest First / Newest First), Listing Age, or Price.
- Reload past runs from SQLite and export the filtered view as CSV or JSON.

## Windows Standalone `.exe`

A standalone 64-bit Windows executable (`olx-ua-parser.exe`) bundles Python, all dependencies, the Web UI assets, and the sample fixture into a single file.

- **Download from GitHub**: Every push to `main` builds a fresh native Windows binary via GitHub Actions (**Actions → CI & Windows .exe Build → `olx-ua-parser-windows-x64` artifact**), and tagged releases (`v*`) attach `olx-ua-parser.exe` directly to **Releases**.
- **Double-click `olx-ua-parser.exe`** in Windows Explorer → automatically starts the local Web UI (`http://127.0.0.1:8000`) and opens it in your default browser.
- **Run from PowerShell / Command Prompt** with CLI arguments:
  ```powershell
  .\olx-ua-parser.exe search --query "iphone 15" --city kyiv --max-age 24h --sort account-age-desc
  .\olx-ua-parser.exe history
  .\olx-ua-parser.exe --help
  ```
- SQLite history on Windows is stored automatically under `%LOCALAPPDATA%\olx-ua-parser\history.db`.

### Building the `.exe` Locally

- **On Windows (PowerShell)**:
  ```powershell
  .\scripts\build_exe.ps1
  ```
- **On Linux/macOS (Docker + Wine)**:
  ```bash
  ./scripts/build_exe_docker.sh
  ```

The compiled executable is written to `dist/olx-ua-parser.exe`.

## Notes on CloudFront WAF / Proxies

OLX.ua's public JSON endpoint (`/api/v1/offers/`) works directly from residential IPs (such as a home connection in Ukraine), while cloud/datacenter IPs typically receive `HTTP 403` from CloudFront WAF. If you run from a VPS or cloud machine, configure `--proxy` or the `OLX_PROXY` environment variable.

## Running Tests

```bash
uv run pytest -v
```

## Disclaimer & License

This independent project is not affiliated with or endorsed by OLX. It reads only publicly accessible listing data from `/api/v1/offers/` without bypassing authentication or anti-bot checks. Users are responsible for complying with OLX.ua's Terms of Use and applicable data-protection laws.

Released under the [MIT License](LICENSE).
