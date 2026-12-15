"""Integration tests for the FastAPI Web UI endpoints."""

from fastapi.testclient import TestClient

from olx_parser.web.app import create_app


def test_web_ui_sample_runs_and_export(tmp_path):
    app = create_app(db_path=tmp_path / "web.db")
    client = TestClient(app)

    # Index page serves HTML with dual slider elements
    home = client.get("/")
    assert home.status_code == 200
    assert "listingAgeMinSlider" in home.text
    assert "listingAgeMaxSlider" in home.text
    assert "minAccountAgeSlider" in home.text

    # Load sample dataset
    sample_resp = client.post("/api/sample")
    assert sample_resp.status_code == 200
    sample_data = sample_resp.json()
    assert sample_data["run_id"] == 1
    assert sample_data["total_fetched"] == 15
    assert sample_data["new_count"] == 15

    # Second sample load marks items as already seen (new_count == 0)
    sample_resp2 = client.post("/api/sample")
    assert sample_resp2.status_code == 200
    assert sample_resp2.json()["new_count"] == 0

    # List & reload runs
    runs_resp = client.get("/api/runs")
    assert runs_resp.status_code == 200
    assert len(runs_resp.json()) == 2

    run1_resp = client.get("/api/runs/1")
    assert run1_resp.status_code == 200
    assert len(run1_resp.json()["offers"]) == 15

    # Export filtered view as CSV and JSON
    csv_resp = client.post(
        "/api/export",
        json={"format": "csv", "offers": sample_data["offers"][:3]},
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "seller_account_age_days" in csv_resp.text

    json_resp = client.post(
        "/api/export",
        json={"format": "json", "offers": sample_data["offers"][:2]},
    )
    assert json_resp.status_code == 200
    assert len(json_resp.json()) == 2
