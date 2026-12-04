import re

from app.domain.errors import ValidationError
from app.domain.ports.repositories import LegalGraphRepository

# ltree text: safe to place inside an lquery (no * | ! @ % characters).
_PATH = re.compile(r"[A-Za-z0-9_]{1,64}(\.[A-Za-z0-9_]{1,64}){0,9}")


class BrowseLegalGraph:
    def __init__(self, repository: LegalGraphRepository):
        self._repository = repository

    def network(self, limit: int, offset: int) -> dict:
        return self._repository.relation_network(limit, offset)

    def search(self, query: str, limit: int) -> dict:
        return {"query": query, "results": self._repository.search_documents(query.strip(), limit)}

    def neighborhood(self, doc_id: str, per_group: int) -> dict:
        return {"node_id": doc_id, "groups": self._repository.neighborhood(doc_id, per_group)}

    def provisions(self, paths: list[str]) -> dict:
        paths = [p.strip() for p in paths if p.strip()]
        if not paths or len(paths) > 12 or not all(_PATH.fullmatch(p) for p in paths):
            raise ValidationError("path phải là 1–12 đường dẫn điều khoản hợp lệ")
        return self._repository.provision_graph(paths)
