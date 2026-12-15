"""FastAPI backend serving the local OLX.ua Parser Web UI and JSON/CSV endpoints."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from olx_parser.client import OlxApiError, OlxBlockedError, OlxClient, load_fixture_offers
from olx_parser.exporters import offers_to_csv, offers_to_json
from olx_parser.models import Offer, RunSummary, SearchRequest, SearchResponse
from olx_parser.storage import HistoryStore


def _package_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "olx_parser"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


STATIC_DIR = _package_root() / "web" / "static"
SAMPLE_FIXTURE_PATH = _package_root() / "fixtures" / "sample_offers.json"


class ExportPayload(BaseModel):
    """Payload sent by the Web UI to export the currently filtered/sorted listings."""

    format: Literal["csv", "json"] = "csv"
    offers: list[Offer] = Field(default_factory=list)


def create_app(*, db_path: str | Path | None = None, client: OlxClient | None = None) -> FastAPI:
    """Create a configured FastAPI application instance."""
    app = FastAPI(title="OLX.ua Listing Parser", version="0.1.0")
    store = HistoryStore(db_path)

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "tracked_listings": store.total_tracked_listings(),
        }

    @app.post("/api/search", response_model=SearchResponse)
    async def run_search(req: SearchRequest) -> SearchResponse:
        if not req.url and not req.query and req.category_id is None:
            raise HTTPException(
                status_code=422,
                detail="Provide a search keyword, category ID, or pasted olx.ua search URL.",
            )

        olx_client = client or OlxClient(
            proxy=req.proxy,
            delay_seconds=req.delay_seconds,
            concurrency=req.concurrency,
        )
        try:
            fetch_result = await olx_client.fetch(req)
        except OlxBlockedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (OlxApiError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        run_id, enriched, new_count = store.record_run(
            source_label=fetch_result.source_label,
            request_data=req.model_dump(mode="json", exclude={"proxy"}),
            offers=fetch_result.offers,
            now=fetch_result.fetched_at,
        )

        return SearchResponse(
            run_id=run_id,
            source_label=fetch_result.source_label,
            fetched_at=fetch_result.fetched_at,
            total_fetched=len(enriched),
            new_count=new_count,
            warnings=fetch_result.warnings,
            offers=enriched,
        )

    @app.post("/api/sample", response_model=SearchResponse)
    async def load_sample() -> SearchResponse:
        """Load the bundled realistic OLX.ua fixture through the normalizer + SQLite pipeline."""
        try:
            fetch_result = load_fixture_offers(SAMPLE_FIXTURE_PATH, shift_to_now=True)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

        run_id, enriched, new_count = store.record_run(
            source_label="Sample OLX.ua Dataset (Smartphones & Electronics)",
            request_data={"mode": "sample_fixture"},
            offers=fetch_result.offers,
            now=fetch_result.fetched_at,
        )

        return SearchResponse(
            run_id=run_id,
            source_label="Sample OLX.ua Dataset (Smartphones & Electronics)",
            fetched_at=fetch_result.fetched_at,
            total_fetched=len(enriched),
            new_count=new_count,
            warnings=[
                "Loaded bundled sample OLX.ua listings. Drag the age sliders or switch sort order to explore."
            ],
            offers=enriched,
        )

    @app.get("/api/runs", response_model=list[RunSummary])
    async def list_runs(limit: int = 25) -> list[RunSummary]:
        return store.list_runs(limit=min(max(1, limit), 100))

    @app.get("/api/runs/{run_id}", response_model=SearchResponse)
    async def get_run(run_id: int) -> SearchResponse:
        loaded = store.get_run(run_id)
        if loaded is None:
            raise HTTPException(status_code=404, detail=f"Run #{run_id} not found.")
        summary, offers = loaded
        return SearchResponse(
            run_id=summary.run_id,
            source_label=summary.source_label,
            fetched_at=summary.created_at,
            total_fetched=len(offers),
            new_count=summary.new_count,
            warnings=[],
            offers=offers,
        )

    @app.post("/api/export")
    async def export_filtered(payload: ExportPayload) -> Response:
        if payload.format == "csv":
            content = offers_to_csv(payload.offers, include_bom=True)
            return Response(
                content=content.encode("utf-8"),
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="olx-ua-listings.csv"'},
            )
        content = offers_to_json(payload.offers)
        return Response(
            content=content.encode("utf-8"),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="olx-ua-listings.json"'},
        )

    return app


app = create_app()
