"""
Integration tests for root and health endpoints.
"""


class TestHealthCheck:
    def test_health_endpoint_returns_200(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_health_response_body(self, client):
        data = client.get("/health").json()
        assert data["status"] == "healthy"
        assert data["service"] == "stamp-protocol"

    def test_root_endpoint_returns_200(self, client):
        resp = client.get("/")
        assert resp.status_code == 200

    def test_root_response_has_version(self, client):
        data = client.get("/").json()
        assert "version" in data
        assert "docs" in data
        assert "message" in data

    def test_openapi_schema_accessible(self, client):
        resp = client.get("/api/v1/openapi.json")
        assert resp.status_code == 200
        schema = resp.json()
        assert "openapi" in schema
        assert "paths" in schema

    def test_docs_endpoint_accessible(self, client):
        resp = client.get("/api/v1/docs")
        # Swagger UI redirects to the HTML page
        assert resp.status_code == 200
