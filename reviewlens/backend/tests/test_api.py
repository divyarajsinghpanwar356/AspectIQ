"""Integration test for FastAPI endpoints using an isolated SQLite DB and MockProvider."""

import io

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import app
from app.routers import analysis as analysis_router


def test_end_to_end_api_with_mock_provider(monkeypatch):
    # Isolated in-memory SQLite database shared across connections
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autocommit=False, autoflush=False
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings():
        return Settings(llm_provider="mock", database_url="sqlite://")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    # Point background task session factory at the test DB
    monkeypatch.setattr(analysis_router, "SessionLocal", TestingSessionLocal)

    try:
        with TestClient(app) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["provider"] == "mock"

            # 1. Create two products
            p1 = client.post("/api/products", json={"name": "Phone One", "category": "Smartphone"}).json()
            p2 = client.post("/api/products", json={"name": "Phone Two", "category": "Smartphone"}).json()

            # 2. Upload CSVs
            csv_1 = (
                "review_text,rating\n"
                '"Amazing camera photos in daylight and great battery life all day.",5\n'
                '"The camera is crisp though the battery drains fast during gaming.",3\n'
            )
            csv_2 = (
                "review_text,rating\n"
                '"Camera photos are blurry and grainy, but the battery lasts two days.",4\n'
            )
            up1 = client.post(
                f"/api/products/{p1['id']}/reviews/upload",
                files={"file": ("p1.csv", io.BytesIO(csv_1.encode()), "text/csv")},
            )
            assert up1.status_code == 201
            assert up1.json()["cleaning_report"]["kept"] == 2

            up2 = client.post(
                f"/api/products/{p2['id']}/reviews/upload",
                files={"file": ("p2.csv", io.BytesIO(csv_2.encode()), "text/csv")},
            )
            assert up2.status_code == 201

            # 3. Run analysis synchronously via TestClient background task execution
            a1 = client.post(f"/api/products/{p1['id']}/analyze")
            a2 = client.post(f"/api/products/{p2['id']}/analyze")
            assert a1.status_code == 200
            assert a2.status_code == 200

            st1 = client.get(f"/api/products/{p1['id']}/analysis/status").json()
            assert st1["status"] == "completed"
            assert st1["processed_reviews"] == 2

            # 4. Check insights & aspect drill-down
            ins1 = client.get(f"/api/products/{p1['id']}/insights")
            assert ins1.status_code == 200
            assert ins1.json()["aspects_found"] >= 2

            drill = client.get(f"/api/products/{p1['id']}/aspects/Camera/reviews")
            assert drill.status_code == 200
            assert drill.json()["total_mentions"] == 2

            # 5. Compare products
            cmp_res = client.get(f"/api/compare?product_ids={p1['id']},{p2['id']}")
            assert cmp_res.status_code == 200
            assert len(cmp_res.json()["products"]) == 2
            assert len(cmp_res.json()["rows"]) >= 1
    finally:
        app.dependency_overrides.clear()
