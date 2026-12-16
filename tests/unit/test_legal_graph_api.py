from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_container_dep, get_current_user_id
from app.api.routes import router
from app.domain.ports.repositories import LegalGraphRepository


@pytest.fixture
def graph_api():
    repository = Mock(spec=LegalGraphRepository)
    container = SimpleNamespace(legal_graph=repository, tokens=Mock(), users=Mock())
    app = FastAPI()
    app.state.container = container
    app.include_router(router)
    app.dependency_overrides[get_container_dep] = lambda: container
    app.dependency_overrides[get_current_user_id] = lambda: UUID(int=1)
    with TestClient(app) as client:
        yield client, repository, app


def test_graph_endpoints_use_injected_repository(graph_api):
    client, repository, _ = graph_api
    repository.relation_network.return_value = {"nodes": [], "edges": [], "has_more": False}
    repository.search_documents.return_value = [{"id": "law"}]
    repository.neighborhood.return_value = [{"type": "SUPERSEDES", "documents": []}]

    response = client.get("/api/v1/legal-graph/network", params={"limit": 10, "offset": 20})
    assert response.status_code == 200
    assert response.json() == repository.relation_network.return_value
    repository.relation_network.assert_called_once_with(10, 20)

    response = client.get("/api/v1/legal-graph/search", params={"q": "  luật  ", "limit": 7})
    assert response.status_code == 200
    assert response.json() == {"query": "  luật  ", "results": [{"id": "law"}]}
    repository.search_documents.assert_called_once_with("luật", 7)

    response = client.get("/api/v1/legal-graph/nodes/law/neighborhood", params={"per_group": 3})
    assert response.status_code == 200
    assert response.json() == {"node_id": "law", "groups": repository.neighborhood.return_value}
    repository.neighborhood.assert_called_once_with("law", 3)


@pytest.mark.parametrize("path", [
    "/network", "/search?q=law", "/nodes/law/neighborhood",
])
def test_graph_requires_authentication(graph_api, path):
    client, repository, app = graph_api
    del app.dependency_overrides[get_current_user_id]
    assert client.get("/api/v1/legal-graph" + path).status_code == 401
    assert repository.mock_calls == []


@pytest.mark.parametrize("path", [
    "/network?limit=0", "/network?offset=-1", "/search?q=", "/search?q=law&limit=101",
    "/nodes/law/neighborhood?per_group=101",
])
def test_graph_rejects_invalid_query_limits(graph_api, path):
    client, repository, _ = graph_api
    assert client.get("/api/v1/legal-graph" + path).status_code == 422
    assert repository.mock_calls == []


def test_graph_error_does_not_expose_driver_details(graph_api):
    client, repository, _ = graph_api
    repository.search_documents.side_effect = RuntimeError("private SQL and database host")
    response = client.get("/api/v1/legal-graph/search?q=law")
    assert response.status_code == 500
    assert response.json() == {"detail": "Đã xảy ra lỗi nội bộ."}
