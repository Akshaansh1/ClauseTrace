"""The single-container version: the website and the API behind one address."""

import pytest
from fastapi.testclient import TestClient

from app.site import create_site


@pytest.fixture
def site(database, tmp_path):
    (tmp_path / "index.html").write_text("the app")
    (tmp_path / "icon.svg").write_text("<svg/>")
    with TestClient(create_site(tmp_path)) as browser:
        yield browser


def test_files_and_pages_are_served_with_the_security_policy(site):
    for path, content in [("/", "the app"), ("/icon.svg", "<svg/>"), ("/documents/1", "the app")]:
        response = site.get(path)
        assert (response.status_code, response.text) == (200, content)
        assert "default-src 'self'" in response.headers["content-security-policy"]


def test_the_api_is_under_api(site):
    assert site.get("/api/ready").json() == {"status": "ok"}
    assert site.get("/api/auth/me").status_code == 401
    assert site.get("/api/no-such-route").status_code == 404
    assert site.get("/../app/config.py").text == "the app"
