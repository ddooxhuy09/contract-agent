from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import routes
from app.domain.ports.repositories import UserRepository
from app.domain.ports.services import TokenService


@pytest.mark.parametrize("method,path,use_case", [
    ("POST", "/api/v1/upload", "UploadContract"),
    ("GET", "/api/v1/contracts", "ListContracts"),
])
def test_missing_user_returns_401_before_contract_work(monkeypatch, method, path, use_case):
    user_id = uuid4()
    users = Mock(spec=UserRepository)
    users.get_by_id.return_value = None
    tokens = Mock(spec=TokenService)
    tokens.parse_access_token.return_value = {"sub": str(user_id)}
    work = Mock(side_effect=AssertionError("Contract work must not run"))
    monkeypatch.setattr(routes, use_case, work)
    app = FastAPI()
    app.state.container = SimpleNamespace(
        users=users, tokens=tokens, contracts=Mock(), contract_chunks=Mock(), storage=Mock(), embedder=Mock(),
    )
    app.include_router(routes.router)

    with TestClient(app, raise_server_exceptions=False) as client:
        kwargs = {"files": {"file": ("contract.pdf", b"test", "application/pdf")}} if method == "POST" else {}
        response = client.request(method, path, headers={"Authorization": "Bearer stale-token"}, **kwargs)

    assert response.status_code == 401
    tokens.parse_access_token.assert_called_once_with("stale-token")
    users.get_by_id.assert_called_once_with(user_id)
    work.assert_not_called()
