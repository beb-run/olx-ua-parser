"""Typer + Rich CLI for the OLX.ua listing parser."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated, Optional

import typer
import uvicorn
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from olx_parser.client import OlxApiError, OlxBlockedError, OlxClient, load_fixture_offers
from olx_parser.duration import (
    format_account_age,
    format_listing_age,
    parse_duration_days,
    parse_duration_hours,
)
from olx_parser.exporters import export_offers_to_file
from olx_parser.filters import apply_filters_and_sort, offer_listing_age_hours
from olx_parser.models import (
    AgeBasis,
    ConditionFilter,
    FilterAndSortConfig,
    Offer,
    OlxServerSort,
    SearchRequest,
    SellerTypeFilter,
    SortOption,
)
from olx_parser.storage import HistoryStore


app = typer.Typer(
    name="olx-parser",
    help="OLX.ua listing parser with lister account-age sorting and listing-age thresholds.",
    no_args_is_help=True,
)
console = Console()

_CLI_SORT_MAP: dict[str, SortOption] = {
    "account-age-desc": "account_age_desc",
    "account_age_desc": "account_age_desc",
    "account-age-asc": "account_age_asc",
    "account_age_asc": "account_age_asc",
    "listing-age-asc": "listing_age_asc",
    "listing_age_asc": "listing_age_asc",
    "listing-age-desc": "listing_age_desc",
    "listing_age_desc": "listing_age_desc",
    "price-asc": "price_asc",
    "price_asc": "price_asc",
    "price-desc": "price_desc",
    "price_desc": "price_desc",
}


def _format_price(offer: Offer) -> Text:
    txt = Text()
    if offer.free:
        txt.append("Free", style="bold green")
    elif offer.exchange:
        txt.append("Exchange", style="cyan")
    elif offer.price is not None:
        num = f"{offer.price:,.0f}".replace(",", " ")
        cur = offer.currency or "UAH"
        txt.append(f"{num} {cur}", style="bold")
    elif offer.price_display:
        txt.append(offer.price_display)
    else:
        txt.append("—", style="dim")

    if offer.negotiable:
        txt.append(" (neg.)", style="dim")
    if offer.price_delta is not None:
        sign = "+" if offer.price_delta > 0 else ""
        style = "bold green" if offer.price_delta < 0 else "bold red"
        txt.append(f"\n{sign}{offer.price_delta:,.0f}", style=style)
    return txt


def _format_account_cell(offer: Offer) -> Text:
    age_days = offer.seller_account_age_days
    label = format_account_age(age_days)
    if age_days is None:
        style = "dim"
    elif age_days >= 730:
        style = "bold green"
    elif age_days >= 90:
        style = "yellow"
    else:
        style = "bold red"

    txt = Text()
    txt.append(label, style=style)
    if offer.seller_created_at:
        txt.append(f"\nsince {offer.seller_created_at.strftime('%Y-%m')}", style="dim")
    return txt


def _render_offers_table(
    offers: list[Offer],
    *,
    basis: AgeBasis,
    title: str,
) -> Table:
    table = Table(title=title, show_lines=False, header_style="bold cyan", expand=True)
    table.add_column("#", justify="right", style="dim", width=3)
    table.add_column("Title", ratio=3, min_width=24)
    table.add_column("Price", justify="right", no_wrap=True)
    table.add_column("Listing Age", justify="right", no_wrap=True)
    table.add_column("Account Age", justify="right", no_wrap=True)
    table.add_column("Seller", min_width=14)
    table.add_column("City", min_width=10)
    table.add_column("Flags", no_wrap=True)

    for idx, o in enumerate(offers, start=1):
        title_cell = Text()
        title_cell.append(o.title[:68] + ("…" if len(o.title) > 68 else ""), style=f"link {o.url}")

        age_hours = offer_listing_age_hours(o, basis)
        age_cell = Text(format_listing_age(age_hours))
        if basis == "created" and o.refreshed_age_hours is not None and o.listing_age_hours is not None:
            if o.listing_age_hours - o.refreshed_age_hours >= 12.0:
                age_cell.append(f"\nbump {format_listing_age(o.refreshed_age_hours)}", style="dim")

        seller_cell = Text(o.seller_name or "Unknown")
        seller_cell.append(
            f"\n{o.seller_type}",
            style="magenta" if o.seller_type == "business" else "dim",
        )

        flags: list[str] = []
        if o.is_new:
            flags.append("[bold green]NEW[/]")
        if o.delivery_available:
            flags.append("[cyan]DLV[/]")
        if o.is_promoted:
            flags.append("[yellow]TOP[/]")

        table.add_row(
            str(idx),
            title_cell,
            _format_price(o),
            age_cell,
            _format_account_cell(o),
            seller_cell,
            o.city or "—",
            " ".join(flags) or "—",
        )
    return table


@app.command()
def search(
    url: Annotated[Optional[str], typer.Option("--url", "-u", help="Pasted olx.ua search or category URL")] = None,
    query: Annotated[Optional[str], typer.Option("--query", "-q", help="Search keyword(s)")] = None,
    city: Annotated[Optional[str], typer.Option("--city", help="City name or slug (e.g. kyiv, lviv)")] = None,
    category_id: Annotated[Optional[int], typer.Option("--category-id", help="OLX category ID")] = None,
    price_min: Annotated[Optional[float], typer.Option("--price-min", help="Minimum price")] = None,
    price_max: Annotated[Optional[float], typer.Option("--price-max", help="Maximum price")] = None,
    currency: Annotated[Optional[str], typer.Option("--currency", help="Currency filter (UAH, USD, EUR)")] = None,
    exclude: Annotated[Optional[list[str]], typer.Option("--exclude", help="Keyword(s) to exclude (repeatable)")] = None,
    min_age: Annotated[Optional[str], typer.Option("--min-age", help="Min listing age (e.g. '24h', '7d', '2w')")] = None,
    max_age: Annotated[Optional[str], typer.Option("--max-age", help="Max listing age (e.g. '30m', '24h', '7d')")] = None,
    age_basis: Annotated[AgeBasis, typer.Option("--age-basis", help="Timestamp basis: 'created' or 'refreshed'")] = "created",
    min_account_age: Annotated[Optional[str], typer.Option("--min-account-age", help="Min seller account age (e.g. '90d', '1y')")] = None,
    max_account_age: Annotated[Optional[str], typer.Option("--max-account-age", help="Max seller account age (e.g. '2y')")] = None,
    sort: Annotated[str, typer.Option("--sort", "-s", help="Sort: account-age-desc, account-age-asc, listing-age-asc, listing-age-desc, price-asc, price-desc")] = "account-age-desc",
    seller_type: Annotated[SellerTypeFilter, typer.Option("--seller-type", help="Filter: all, private, business")] = "all",
    exclude_promoted: Annotated[bool, typer.Option("--exclude-promoted/--include-promoted", help="Skip paid TOP/promoted ads")] = False,
    delivery_only: Annotated[bool, typer.Option("--delivery-only", help="Only listings with OLX Delivery")] = False,
    condition: Annotated[ConditionFilter, typer.Option("--condition", help="Filter: all, new, used")] = "all",
    only_new: Annotated[bool, typer.Option("--only-new", help="Show only listings not seen in previous SQLite runs")] = False,
    olx_sort: Annotated[OlxServerSort, typer.Option("--olx-sort", help="Server-side OLX fetch order")] = "created_at:desc",
    max_pages: Annotated[int, typer.Option("--max-pages", help="Maximum API pages to fetch")] = 5,
    max_items: Annotated[int, typer.Option("--max-items", help="Maximum listings to fetch")] = 200,
    limit: Annotated[int, typer.Option("--limit", "-n", help="Max rows to display in terminal")] = 50,
    proxy: Annotated[Optional[str], typer.Option("--proxy", help="HTTP/HTTPS/SOCKS5 proxy URL (or OLX_PROXY env)")] = None,
    delay: Annotated[float, typer.Option("--delay", help="Delay between requests in seconds")] = 0.6,
    concurrency: Annotated[int, typer.Option("--concurrency", help="Max concurrent requests")] = 2,
    db: Annotated[Optional[Path], typer.Option("--db", help="Path to SQLite history database")] = None,
    no_history: Annotated[bool, typer.Option("--no-history", help="Skip saving this run to SQLite")] = False,
    export: Annotated[Optional[Path], typer.Option("--export", "-o", help="Export filtered results to .csv or .json")] = None,
    fixture: Annotated[Optional[Path], typer.Option("--fixture", help="Load offers from a local JSON fixture file")] = None,
) -> None:
    """Fetch OLX.ua listings, filter by listing age threshold, and sort by lister account age."""
    if not url and not query and not category_id and not fixture:
        console.print("[red]Error:[/] Provide --url, --query, --category-id, or --fixture.")
        raise typer.Exit(code=2)

    sort_key = _CLI_SORT_MAP.get(sort.strip().lower())
    if not sort_key:
        console.print(f"[red]Error:[/] Invalid --sort {sort!r}. Choices: {', '.join(sorted(set(_CLI_SORT_MAP)))}")
        raise typer.Exit(code=2)

    try:
        min_age_h = parse_duration_hours(min_age, default_unit="h")
        max_age_h = parse_duration_hours(max_age, default_unit="h")
        min_acc_d = parse_duration_days(min_account_age)
        max_acc_d = parse_duration_days(max_account_age)
    except ValueError as exc:
        console.print(f"[red]Invalid duration:[/] {exc}")
        raise typer.Exit(code=2)

    if min_age_h is not None and max_age_h is not None and min_age_h > max_age_h:
        console.print("[red]Error:[/] --min-age cannot be greater than --max-age.")
        raise typer.Exit(code=2)

    req = SearchRequest(
        url=url,
        query=query,
        exclude_words=exclude or [],
        category_id=category_id,
        city=city,
        price_min=price_min,
        price_max=price_max,
        currency=currency,
        seller_type=seller_type,
        delivery_only=delivery_only,
        exclude_promoted=exclude_promoted,
        condition=condition,
        olx_sort=olx_sort,
        max_pages=max_pages,
        max_items=max_items,
        proxy=proxy,
        delay_seconds=delay,
        concurrency=concurrency,
        only_new=only_new,
        max_listing_age_hours_hint=max_age_h if age_basis == "created" else None,
    )

    try:
        if fixture is not None:
            fetch_result = load_fixture_offers(fixture)
        else:
            client = OlxClient(proxy=req.proxy, delay_seconds=req.delay_seconds, concurrency=req.concurrency)
            with console.status("Fetching listings from OLX.ua..."):
                fetch_result = asyncio.run(client.fetch(req))
    except OlxBlockedError as exc:
        console.print(Panel(str(exc), title="OLX.ua Access Blocked (HTTP 403)", border_style="red"))
        raise typer.Exit(code=1)
    except (OlxApiError, ValueError, FileNotFoundError) as exc:
        console.print(f"[red]Error:[/] {exc}")
        raise typer.Exit(code=1)

    for warn in fetch_result.warnings:
        console.print(f"[yellow]Warning:[/] {warn}")

    offers = fetch_result.offers
    run_id: int | None = None
    new_count = len(offers)
    if not no_history:
        store = HistoryStore(db)
        run_id, offers, new_count = store.record_run(
            source_label=fetch_result.source_label,
            request_data=req.model_dump(mode="json", exclude={"proxy"}),
            offers=offers,
            now=fetch_result.fetched_at,
        )

    filter_cfg = FilterAndSortConfig(
        min_listing_age_hours=min_age_h,
        max_listing_age_hours=max_age_h,
        listing_age_basis=age_basis,
        min_account_age_days=min_acc_d,
        max_account_age_days=max_acc_d,
        sort_by=sort_key,
        price_min=fetch_result.effective_price_min if price_min is None else price_min,
        price_max=fetch_result.effective_price_max if price_max is None else price_max,
        currency=fetch_result.effective_currency if currency is None else currency,
        seller_type=(fetch_result.effective_seller_type or seller_type),  # type: ignore[arg-type]
        exclude_promoted=exclude_promoted,
        delivery_only=delivery_only or fetch_result.effective_delivery_only,
        condition=condition,
        only_new=only_new,
        exclude_words=exclude or [],
        city_query=city if (city and not url) else None,
    )

    filtered = apply_filters_and_sort(offers, filter_cfg)

    header = (
        f"OLX.ua · {fetch_result.source_label} · "
        f"{len(filtered)}/{len(offers)} matching ({new_count} new) · sort={sort_key}"
    )
    if run_id is not None:
        header += f" · run #{run_id}"

    if not filtered:
        console.print(Panel("No listings matched the active filters / age thresholds.", title=header, border_style="yellow"))
    else:
        console.print(_render_offers_table(filtered[:limit], basis=age_basis, title=header))
        if len(filtered) > limit:
            console.print(f"[dim]Showing first {limit} of {len(filtered)} matching listings (use --limit to see more).[/]")

    if export is not None:
        out_path = export_offers_to_file(filtered, export)
        console.print(f"[green]Exported {len(filtered)} listings to[/] {out_path}")


@app.command()
def serve(
    host: Annotated[str, typer.Option("--host", help="Bind host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", "-p", help="Bind port")] = 8000,
    db: Annotated[Optional[Path], typer.Option("--db", help="Path to SQLite history database")] = None,
) -> None:
    """Start the local Web UI with interactive listing-age sliders and account-age sorting."""
    from olx_parser.web.app import create_app

    console.print(f"[bold green]Starting OLX.ua Parser Web UI[/] at [link=http://{host}:{port}]http://{host}:{port}[/link]")
    web_app = create_app(db_path=db)
    uvicorn.run(web_app, host=host, port=port, log_level="info")


@app.command()
def history(
    limit: Annotated[int, typer.Option("--limit", "-n", help="Number of recent runs to show")] = 15,
    db: Annotated[Optional[Path], typer.Option("--db", help="Path to SQLite history database")] = None,
) -> None:
    """Show recent search runs and seen-listing stats from SQLite."""
    store = HistoryStore(db)
    runs = store.list_runs(limit=limit)
    total_tracked = store.total_tracked_listings()

    if not runs:
        console.print(f"[dim]No saved runs yet in {store.db_path}.[/]")
        return

    table = Table(
        title=f"OLX.ua Parser History ({total_tracked} unique listings tracked)",
        header_style="bold cyan",
    )
    table.add_column("Run ID", justify="right")
    table.add_column("Timestamp (UTC)")
    table.add_column("Source")
    table.add_column("Fetched", justify="right")
    table.add_column("New", justify="right", style="green")

    for r in runs:
        table.add_row(
            f"#{r.run_id}",
            r.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            r.source_label[:72],
            str(r.total_fetched),
            str(r.new_count),
        )
    console.print(table)


if __name__ == "__main__":
    app()
