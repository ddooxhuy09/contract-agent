import asyncio
import base64
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image
from langchain_core.messages import AIMessage

from app.agents import qa_agent
from app.application.use_cases.collaboration import ContractCollaboration
from app.application.use_cases.contracts import DeleteContract
from app.domain.errors import NotFoundError, ValidationError
from app.infrastructure.storage.chat_images import LocalChatImages


def png(name="image.png", color="white"):
    buffer = BytesIO()
    Image.new("RGB", (8, 8), color).save(buffer, format="PNG")
    return dict(name=name, data_url="data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode())


def test_local_reader_checks_every_image_and_never_silently_drops_one(monkeypatch):
    calls = []
    def parse(path):
        calls.append(path)
        return f"OCR {len(calls)}"
    monkeypatch.setattr("app.infrastructure.storage.chat_images.parse_image", parse)
    images = [png("first.png"), png("second.png", "black")]
    result = LocalChatImages().read(images)
    assert len(calls) == 2
    assert [image["text"] for image in result] == ["OCR 1", "OCR 2"]
    assert [image["data_url"] for image in result] == [image["data_url"] for image in images]


@pytest.mark.parametrize("bad", [
    dict(name="bad", data_url="data:image/svg+xml;base64,PHN2Zz4="),
    dict(name="bad", data_url="data:image/png;base64,invalid!"),
    dict(name="bad", data_url="data:image/png;base64," + base64.b64encode(b"not an image").decode()),
    dict(name="bad", data_url="data:image/jpeg;base64," + png()["data_url"].split(",")[1]),
    dict(name="bad", data_url="https://example.invalid/image.png"),
])
def test_invalid_image_payload_is_rejected(bad):
    with pytest.raises(ValidationError):
        LocalChatImages().read([bad])


def test_count_size_pixels_and_unreadable_ocr_are_rejected(monkeypatch):
    with pytest.raises(ValidationError):
        LocalChatImages().read([png()] * 5)
    monkeypatch.setattr("app.infrastructure.storage.chat_images.MAX_IMAGE_BYTES", 1)
    with pytest.raises(ValidationError):
        LocalChatImages().read([png()])
    monkeypatch.setattr("app.infrastructure.storage.chat_images.MAX_IMAGE_BYTES", 2 * 1024 * 1024)
    monkeypatch.setattr("app.infrastructure.storage.chat_images.MAX_IMAGE_PIXELS", 1)
    with pytest.raises(ValidationError):
        LocalChatImages().read([png()])
    monkeypatch.setattr("app.infrastructure.storage.chat_images.MAX_IMAGE_PIXELS", 12_000_000)
    def fail(path):
        raise RuntimeError("private driver information")
    monkeypatch.setattr("app.infrastructure.storage.chat_images.parse_image", fail)
    with pytest.raises(ValidationError, match="Không đọc được chữ") as exc:
        LocalChatImages().read([png()])
    assert "private" not in str(exc.value)


def test_images_reach_pipeline_and_restore_original_question_from_checkpoint(monkeypatch):
    images = [png("one.png"), png("two.png", "black")]
    service = ContractCollaboration(None, None, None, None, None)
    reader = SimpleNamespace(read=lambda values: [{**value, "text": f"text {i}"} for i, value in enumerate(values)])
    context = dict(version_id="v1")
    question = asyncio.run(service.attach_images(context, "Câu hỏi", images, reader))
    assert "text 0" in question and "text 1" in question
    assert all(image["data_url"] not in question for image in images)
    human = qa_agent._qa_input(question, "c", "fake", context=context)["messages"][0]
    class Graph:
        async def aget_state(self, config):
            return SimpleNamespace(values={"messages": [human, AIMessage("Trả lời", additional_kwargs={"message_id": "answer"})]})
    monkeypatch.setattr(qa_agent, "_get_graph", Graph)
    history = asyncio.run(qa_agent.get_conversation_history("c"))
    assert history[0].question == "Câu hỏi"
    assert history[0].images == images
    assert history[0].answer == "Trả lời"


def test_image_validation_failure_releases_stream_lock_without_exposing_internals():
    claims = []
    service = ContractCollaboration(None, SimpleNamespace(claim_conversation=lambda *args: claims.append(args)), None, None, None)
    async def run():
        return [frame async for frame in service.stream("c", {"conversation_id": "chat", "busy_token": "token"}, "Q", "fake", images=[png()])]
    frames = asyncio.run(run())
    assert len(frames) == 1 and frames[0].startswith("event: error")
    assert "chưa cấu hình" in frames[0]
    assert claims == [("chat", False, "token")]


def test_delete_conversation_checks_owner_before_touching_repository():
    deleted = []
    service = ContractCollaboration(SimpleNamespace(get_owned=lambda c, u: object() if u == "owner" else None), SimpleNamespace(delete_conversation=lambda *args: deleted.append(args)), None, None, None)
    with pytest.raises(NotFoundError):
        service.delete_conversation("c", "foreign", "chat")
    assert deleted == []
    service.delete_conversation("c", "owner", "chat")
    assert deleted == [("c", "chat")]


def test_contract_delete_does_not_remove_upload_when_authorization_fails():
    removed = []
    def delete(c, u):
        raise NotFoundError("missing")
    service = DeleteContract(SimpleNamespace(delete_owned=delete), SimpleNamespace(delete=removed.append))
    with pytest.raises(NotFoundError):
        service.execute("c", "foreign")
    assert not removed
