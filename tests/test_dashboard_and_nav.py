"""Smoke test verifying landing page and every single sidebar navigation destination."""

from __future__ import annotations


def test_landing_page_public(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"Soil Whisperer" in resp.data
    assert b"Listen to Your Soil" in resp.data


def test_all_13_navigation_links_work(auth_client):
    nav_get_routes = [
        "/dashboard",
        "/agriculture/crop-recommendation",
        "/agriculture/soil-analysis",
        "/agriculture/smart-irrigation",
        "/agriculture/fertilizer-guide",
        "/agriculture/crop-rotation",
        "/agriculture/harvest-prediction",
        "/agriculture/weather",
        "/agriculture/history",
        "/agriculture/reports",
        "/auth/profile",
        "/auth/settings",
    ]
    for route in nav_get_routes:
        resp = auth_client.get(route)
        assert resp.status_code == 200, f"Route {route} returned {resp.status_code}"
        assert b"Soil Whisperer" in resp.data

    # 13th nav item: Logout
    logout_resp = auth_client.post("/auth/logout", follow_redirects=False)
    assert logout_resp.status_code == 302
    assert "/auth/login" in logout_resp.headers["Location"]


def test_404_custom_error_page(client):
    resp = client.get("/non-existent-page-xyz")
    assert resp.status_code == 404
    assert b"Page Not Found" in resp.data
