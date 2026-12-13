# Chess MythLab
# Copyright © 2026 Sumit Suman. All rights reserved.
"""Every frontend API call has a route, and the public API's CORS lets the browser make it.

The call list is recorded by frontend/src/services/cors.contract.test.ts.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import cors_contract, create_app
from tests.test_public_mode import API, ORIGIN, public_settings

REPO = Path(__file__).resolve().parents[2]
CALLS = json.loads((REPO / "frontend" / "src" / "services" / "api-calls.json").read_text())


def _template(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{id}", path)


@pytest.fixture(scope="module")
def routes(tmp_path_factory: pytest.TempPathFactory) -> dict[str, set[str]]:
    """Every route and method, from the generated OpenAPI schema (public routing internals vary)."""
    app = create_app(public_settings(tmp_path_factory.mktemp("contract")), migrate=False)
    table: dict[str, set[str]] = {}
    for path, operations in app.openapi()["paths"].items():
        table.setdefault(_template(path), set()).update(m.upper() for m in operations)
    return table


def test_call_list_is_present() -> None:
    assert len(CALLS) >= 30


@pytest.mark.parametrize("call", CALLS, ids=lambda c: f"{c['method']} {c['path']}")
def test_every_frontend_call_has_a_route(call: dict[str, str], routes: dict[str, set[str]]) -> None:
    assert call["path"] in routes, f"no route for {call['path']}"
    assert call["method"] in routes[call["path"]]


def test_contract_matches_what_the_server_allows(tmp_path: Path) -> None:
    contract = cors_contract()
    with TestClient(create_app(public_settings(tmp_path)), base_url=API) as client:
        for call in CALLS:
            if call["kind"] != "fetch" or call["method"] == "GET":
                continue
            path = call["path"].replace("{id}", "x1")
            res = client.options(
                path,
                headers={
                    "Origin": ORIGIN,
                    "Access-Control-Request-Method": call["method"],
                    "Access-Control-Request-Headers": ",".join(contract["request_headers"]).lower(),
                },
            )
            assert res.status_code == 200, path
            assert res.headers["access-control-allow-origin"] == ORIGIN
            assert res.headers["access-control-allow-credentials"] == "true"
        denied = client.options(
            "/api/datasets",
            headers={"Origin": ORIGIN, "Access-Control-Request-Method": "DELETE"},
        )
        assert denied.status_code == 400
        exposed = client.get("/api/session", headers={"Origin": ORIGIN})
        assert set(exposed.headers["access-control-expose-headers"].split(", ")) == set(
            contract["exposed_headers"]
        )
