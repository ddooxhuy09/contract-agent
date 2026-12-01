from app.domain.ports.repositories import LegalGraphRepository


class BrowseLegalGraph:
    def __init__(self, repository: LegalGraphRepository):
        self._repository = repository

    def network(self, limit: int, offset: int) -> dict:
        return self._repository.relation_network(limit, offset)

    def search(self, query: str, limit: int) -> dict:
        return {"query": query, "results": self._repository.search_documents(query.strip(), limit)}

    def neighborhood(self, doc_id: str, per_group: int) -> dict:
        return {"node_id": doc_id, "groups": self._repository.neighborhood(doc_id, per_group)}
