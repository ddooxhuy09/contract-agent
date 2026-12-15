"""Contract discussion and explicit, versioned application of reviewed edits."""

import asyncio
import hashlib
import json
import re
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.domain.entities.contract import ContractChunk
from app.domain.errors import ConflictError, NotFoundError, ValidationError
from app.domain.revisions import revision_scope
from app.domain.ports.repositories import ContractRepository, CollaborationRepository
from app.domain.ports.services import AnalyzePipeline, Embedder, QaPipeline
from app.document.chunker import chunk_by_clause, find_headings, last_clause_body


def article_spans(text):
    headings = find_headings(text)
    spans = {}
    for i, h in enumerate(headings):
        if not re.match(r"Điều\s+\d+", h.group().strip(), re.I):
            raise ValidationError("Chỉ hỗ trợ sửa Điều có tiêu đề xác định.")
        end = (
            headings[i + 1].start()
            if i + 1 < len(headings)
            else h.start() + len(last_clause_body(text[h.start() :]))
        )
        number = h.group(1)
        if number in spans:
            raise ValidationError("Số Điều bị trùng; cần làm rõ vị trí trước khi sửa.")
        spans[number] = (h.start(), end)
    return spans


def prepare_change(text, raw):
    kind, number = raw.get("kind"), str(raw.get("clause_number") or "").strip()
    revised = str(raw.get("revised_text") or "").strip()
    if (
        kind not in ("replace", "insert")
        or not number.isdigit()
        or not revised
        or len(revised) > 40000
    ):
        raise ValidationError("Đề xuất cần loại sửa, số Điều và toàn văn câu chữ mới.")
    heads = find_headings(revised)
    if (
        len(heads) != 1
        or heads[0].start() != 0
        or heads[0].group(1) != number
        or not re.match(r"Điều\s+", revised, re.I)
    ):
        raise ValidationError(
            "Câu chữ mới phải là một Điều hoàn chỉnh, giữ đúng số Điều đã chọn."
        )
    spans = article_spans(text)
    if kind == "replace":
        if number not in spans:
            raise ValidationError("Không xác định được Điều cần thay thế.")
        start, end = spans[number]
        original = text[start:end].strip()
        if original == revised:
            raise ValidationError("Đề xuất chưa thay đổi câu chữ.")
        after = None
    else:
        after = str(raw.get("after_clause") or "").strip()
        if number in spans or after not in spans:
            raise ValidationError(
                "Điều bổ sung phải có số chưa dùng và chọn Điều đứng trước."
            )
        original = ""
    return dict(
        kind=kind,
        clause_number=number,
        original_text=original,
        revised_text=revised,
        after_clause=after,
        rationale=str(raw.get("rationale") or "")[:4000],
    )


def apply_changes(text, changes):
    spans = article_spans(text)
    edits, targets = [], set()
    for change in changes:
        checked = prepare_change(text, change)
        number = checked["clause_number"]
        if number in targets:
            raise ValidationError(
                "Các đề xuất cùng sửa hoặc bổ sung một Điều. Chọn một phương án."
            )
        targets.add(number)
        if checked["original_text"] != change["original_text"]:
            raise ConflictError("Câu chữ nền đã thay đổi. Kiểm tra lại đề xuất.")
        if checked["kind"] == "replace":
            start, end = spans[number]
            edits.append((start, end, checked["revised_text"] + "\n\n"))
        else:
            end = spans[checked["after_clause"]][1]
            edits.append((end, end, "\n\n" + checked["revised_text"] + "\n\n"))
    for _, (start, end, replacement) in sorted(
        enumerate(edits),
        key=lambda entry: (entry[1][0], entry[1][1], entry[0]),
        reverse=True,
    ):
        text = text[:start] + replacement + text[end:]
    return text


class ContractCollaboration:
    def __init__(
        self,
        contracts: ContractRepository,
        store: CollaborationRepository,
        qa: QaPipeline,
        analyze: AnalyzePipeline,
        embedder: Embedder,
    ):
        self.contracts, self.store, self.qa, self.analyze, self.embedder = (
            contracts,
            store,
            qa,
            analyze,
            embedder,
        )

    def owned(self, contract_id, user_id):
        contract = self.contracts.get_owned(contract_id, user_id)
        if contract is None:
            raise NotFoundError("Không tìm thấy hợp đồng.")
        return contract

    def versions(self, contract_id, user_id):
        self.owned(contract_id, user_id)
        return dict(
            current=self.store.current(contract_id),
            reports=self.store.versions(contract_id),
        )

    def report(self, contract_id, user_id, report_id):
        self.owned(contract_id, user_id)
        report = self.store.report(contract_id, report_id)
        if report["analysis"].get("required_content"):
            report = {**report, "analysis": self.analyze.enrich_required_content(report["analysis"])}
        return report

    def conversations(self, contract_id, user_id):
        self.owned(contract_id, user_id)
        return self.store.conversations(contract_id)

    def create_conversation(self, contract_id, user_id, perspective):
        self.owned(contract_id, user_id)
        return self.store.create_conversation(contract_id, perspective)

    def delete_conversation(self, contract_id, user_id, conversation_id):
        self.owned(contract_id, user_id)
        self.store.delete_conversation(contract_id, conversation_id)

    async def attach_images(self, ctx, question, images, reader):
        if not images:
            return question
        if reader is None:
            raise ValidationError("Máy chủ chưa cấu hình đọc ảnh.")
        attachments = await asyncio.to_thread(reader.read, images)
        ctx["images"] = [{k: image[k] for k in ("name", "data_url")} for image in attachments]
        ctx["original_question"] = question
        text = "\n\n".join(f"Ảnh {i + 1} ({image['name']}), văn bản OCR chưa xác minh:\n{image['text']}" for i, image in enumerate(attachments))
        separator = "\n\n" if "Trích đoạn đính kèm:" in question else "\n\nTrích đoạn đính kèm:\n"
        if len(question) + len(separator) + len(text) > 40000:
            raise ValidationError("Tổng nội dung câu hỏi và chữ trong ảnh vượt 40.000 ký tự. Hãy chia nhỏ tin nhắn.")
        return question + separator + text

    def context(
        self,
        contract_id,
        user_id,
        conversation_id=None,
        version_id=None,
        report_context=None,
    ):
        contract = self.owned(contract_id, user_id)
        conv = self.store.conversation(
            contract_id, conversation_id or contract_id + ":default"
        )
        version_id = version_id or self.store.current(contract_id)["version_id"]
        version = self.store.version(contract_id, version_id)
        # Staged/failed versions are not public discussion targets.
        if version_id != self.store.current(contract_id)["version_id"] and not any(
            r["version_id"] == version_id for r in self.store.versions(contract_id)
        ):
            raise NotFoundError("Phiên bản chưa được công bố.")
        ctx = dict(
            thread_id=conv["thread_id"],
            conversation_id=conv["conversation_id"],
            version_id=version_id,
            perspective=conv["perspective"],
            report_context={},
        )
        if report_context:
            report = self.store.report(contract_id, report_context.get("report_id"))
            if report["version_id"] != version_id:
                raise ValidationError(
                    "Mục báo cáo không thuộc phiên bản đang thảo luận."
                )
            items = report["risks"] + (report["analysis"].get("required_content") or [])
            item = next(
                (x for x in items if x.get("item_id") == report_context.get("item_id")),
                None,
            )
            if item is None:
                raise NotFoundError("Không tìm thấy mục báo cáo.")
            ctx["report_context"] = dict(
                report_id=report["report_id"], item_id=item["item_id"], item=item
            )
        else:
            summary = {}
            if (contract.analysis or {}).get("version_id") == version_id:
                summary = {
                    k: contract.analysis.get(k)
                    for k in ("contract_type", "parties", "legal_as_of", "coverage")
                }
                summary["risks"] = [
                    {k: r.get(k) for k in ("clause_ref", "title", "issue", "severity")}
                    for r in (contract.risks or [])
                ]
            ctx["report_context"] = dict(
                summary=summary,
                changes=[
                    {k: c.get(k) for k in ("kind", "clause_number", "rationale")}
                    for c in (version.get("changes") or [])
                ],
            )
        return ctx

    def complete_answer(self, contract_id, ctx, question, answer):
        version = self.store.version(contract_id, ctx["version_id"])
        proposals = []
        for index, raw in enumerate((answer.get("proposals") or [])[:8]):
            if not isinstance(raw, dict):
                continue
            try:
                change = prepare_change(version["full_text"], raw)
            except ValidationError:
                continue
            proposal_id = str(
                uuid5(
                    NAMESPACE_URL,
                    str(answer.get("message_id"))
                    + json.dumps(change, sort_keys=True)
                    + str(index),
                )
            )
            proposal = dict(
                **change,
                proposal_id=proposal_id,
                contract_id=contract_id,
                conversation_id=ctx["conversation_id"],
                version_id=ctx["version_id"],
                message_id=answer.get("message_id"),
                report_context=ctx.get("report_context"),
                legal_sources=answer.get("legal_sources") or [],
                reviewed=False,
            )
            proposals.append(self.store.save_proposal(proposal))
        self.store.touch(ctx["conversation_id"], question, ctx["version_id"])
        return {
            **answer,
            "contract_id": contract_id,
            "proposals": proposals,
            "version_id": ctx["version_id"],
            "conversation_id": ctx["conversation_id"],
            "report_context": ctx.get("report_context"),
        }

    async def states(self, contract_id, user_id, conversation_id):
        self.owned(contract_id, user_id)
        conv = self.store.conversation(contract_id, conversation_id)
        return dict(
            contract_id=contract_id,
            states=await self.qa.state_history(
                contract_id, thread_id=conv["thread_id"]
            ),
        )

    async def rewind(self, contract_id, user_id, conversation_id, checkpoint_id):
        self.owned(contract_id, user_id)
        conv = self.store.conversation(contract_id, conversation_id)
        return await self.qa.rewind(
            contract_id, checkpoint_id, thread_id=conv["thread_id"]
        )

    async def answer(
        self,
        contract_id,
        user_id,
        question,
        provider,
        checkpoint_id=None,
        conversation_id=None,
        version_id=None,
        report_context=None,
        images=None,
        image_reader=None,
    ):
        ctx = self.context(
            contract_id, user_id, conversation_id, version_id, report_context
        )
        if checkpoint_id:
            await self.qa.rewind(contract_id, checkpoint_id, thread_id=ctx["thread_id"])
        token = self.store.claim_conversation(ctx["conversation_id"], True)
        try:
            question = await self.attach_images(ctx, question, images, image_reader)
            result = await self.qa.answer(
                contract_id,
                question,
                provider,
                checkpoint_id=checkpoint_id,
                context=ctx,
            )
            return self.complete_answer(contract_id, ctx, question, result)
        finally:
            self.store.claim_conversation(ctx["conversation_id"], False, token)

    async def prepare_stream(
        self,
        contract_id,
        user_id,
        checkpoint_id=None,
        conversation_id=None,
        version_id=None,
        report_context=None,
    ):
        ctx = self.context(
            contract_id, user_id, conversation_id, version_id, report_context
        )
        if checkpoint_id:
            await self.qa.rewind(contract_id, checkpoint_id, thread_id=ctx["thread_id"])
        token = self.store.claim_conversation(ctx["conversation_id"], True)
        ctx["busy_token"] = token
        return ctx

    async def stream(self, contract_id, ctx, question, provider, checkpoint_id=None, images=None, image_reader=None):
        terminal = None
        failure = (
            "event: error\ndata: "
            + json.dumps(
                {"message": "Không hoàn tất được câu trả lời. Vui lòng tải lại lịch sử trước khi thử lại.", "recoverable": True},
                ensure_ascii=False,
            )
            + "\n\n"
        )
        try:
            question = await self.attach_images(ctx, question, images, image_reader)
            async for frame in self.qa.stream(
                contract_id, question, provider, checkpoint_id, context=ctx
            ):
                if terminal is not None:
                    raise RuntimeError("Unexpected frame after terminal event")
                if frame.startswith("event: done\n"):
                    result = json.loads(frame.split("data: ", 1)[1])
                    result = self.complete_answer(contract_id, ctx, question, result)
                    terminal = (
                        "event: done\ndata: "
                        + json.dumps(result, ensure_ascii=False)
                        + "\n\n"
                    )
                elif frame.startswith("event: error\n"):
                    terminal = frame
                else:
                    yield frame
        except asyncio.CancelledError:
            raise
        except ValidationError as exc:
            terminal = "event: error\ndata: " + json.dumps({"message": str(exc), "recoverable": True}, ensure_ascii=False) + "\n\n"
        except Exception:
            # Driver/model details must never be put in an SSE payload.
            terminal = failure
        finally:
            try:
                self.store.claim_conversation(ctx["conversation_id"], False, ctx.get("busy_token"))
            except Exception:
                terminal = failure
        # A terminal event means graph completion, persisted proposals and an unlocked conversation.
        if terminal is not None:
            yield terminal

    async def history(self, contract_id, user_id, conversation_id):
        self.owned(contract_id, user_id)
        conv = self.store.conversation(
            contract_id, conversation_id or contract_id + ":default"
        )
        items = await self.qa.history(contract_id, thread_id=conv["thread_id"])
        for item in items:
            # Proposal rows carry review/application status; old checkpoints retain raw model output.
            ctx = dict(
                thread_id=conv["thread_id"],
                conversation_id=conv["conversation_id"],
                version_id=item.get("version_id") or contract_id + ":original",
                report_context=item.get("report_context"),
            )
            # Reconstruct deterministic IDs without changing timestamps or the active revision.
            version = self.store.version(contract_id, ctx["version_id"])
            proposals = []
            for index, raw in enumerate((item.get("proposals") or [])[:8]):
                try:
                    change = prepare_change(version["full_text"], raw)
                    pid = str(
                        uuid5(
                            NAMESPACE_URL,
                            str(item.get("message_id"))
                            + json.dumps(change, sort_keys=True)
                            + str(index),
                        )
                    )
                    try:
                        proposal = self.store.proposal(contract_id, pid)
                    except NotFoundError:
                        proposal = self.store.save_proposal(
                            dict(
                                **change,
                                proposal_id=pid,
                                contract_id=contract_id,
                                conversation_id=ctx["conversation_id"],
                                version_id=ctx["version_id"],
                                message_id=item.get("message_id"),
                                report_context=item.get("report_context"),
                                legal_sources=item.get("legal_sources") or [],
                                reviewed=False,
                            )
                        )
                    proposals.append(proposal)
                except (ValidationError, NotFoundError, AttributeError):
                    continue
            item["proposals"] = proposals
        # A re-analysis is another report, not another contract revision.
        first_reports = {}
        for report in reversed(self.store.versions(contract_id)):
            first_reports.setdefault(report["version_id"], report)
        transitions = [
            dict(
                report_id=r["report_id"],
                version_id=r["version_id"],
                created_at=r["created_at"],
                reason=r["reason"],
            )
            for r in first_reports.values()
            if r.get("conversation_id") == conv["conversation_id"]
        ]
        return dict(
            contract_id=contract_id,
            conversation_id=conv["conversation_id"],
            messages=items,
            transitions=transitions,
        )

    async def review(self, contract_id, user_id, conversation_id, edits, provider):
        ctx = self.context(contract_id, user_id, conversation_id)
        version = self.store.version(contract_id, ctx["version_id"])
        changes, origins = [], []
        for edit in edits:
            old = self.store.proposal(contract_id, edit["proposal_id"])
            if old["conversation_id"] != ctx["conversation_id"] or old.get(
                "applied_version_id"
            ):
                raise ConflictError(
                    "Đề xuất không thuộc cuộc trò chuyện hoặc đã được áp dụng."
                )
            changes.append(
                prepare_change(
                    version["full_text"], {**old, "revised_text": edit["revised_text"]}
                )
            )
            origins.append(old["proposal_id"])
        apply_changes(version["full_text"], changes)
        checked = []
        for change, origin in zip(changes, origins):
            review_ctx = {
                **ctx,
                "thread_id": "review:" + str(uuid4()),
                "review_only": True,
                "report_context": {},
            }
            question = (
                "Tôi muốn sửa Điều "
                + change["clause_number"]
                + " thành:\n"
                + change["revised_text"]
                + "\nKiểm tra bản sửa này, nêu rủi ro còn lại và căn cứ. Không đề xuất thêm bản thay thế."
            )
            result = await self.qa.answer(
                contract_id, question, provider, context=review_ctx
            )
            if result.get("needs_clarification") or not result.get("legal_sources"):
                raise ValidationError(
                    "Chưa đủ dữ kiện hoặc căn cứ để kiểm tra câu chữ mới. Hãy tiếp tục thảo luận trước khi áp dụng."
                )
            proposal = dict(
                **change,
                proposal_id=str(uuid4()),
                contract_id=contract_id,
                conversation_id=ctx["conversation_id"],
                version_id=ctx["version_id"],
                reviewed=True,
                source_proposal_id=origin,
                review_answer=result["answer"],
                legal_sources=result["legal_sources"],
            )
            checked.append(self.store.save_proposal(proposal))
        return dict(version_id=ctx["version_id"], proposals=checked)

    async def apply(
        self,
        contract_id,
        user_id,
        conversation_id,
        version_id,
        proposal_ids,
        operation_id,
        provider,
    ):
        self.owned(contract_id, user_id)
        self.store.conversation(contract_id, conversation_id)
        fingerprint = hashlib.sha256(
            json.dumps(
                [conversation_id, version_id, proposal_ids], ensure_ascii=False
            ).encode()
        ).hexdigest()
        previous = self.store.begin_application(contract_id, operation_id, fingerprint)
        if previous and previous.get("version_id"):
            return previous
        attempt_id = (previous or {}).get("attempt_id")
        claimed = None
        try:
            claimed = self.store.claim_conversation(conversation_id, True)
            if self.store.current(contract_id)["version_id"] != version_id:
                raise ConflictError(
                    "Có phiên bản mới. Kiểm tra lại câu chữ trên bản hiện hành."
                )
            proposals = [self.store.proposal(contract_id, pid) for pid in proposal_ids]
            if any(
                p["conversation_id"] != conversation_id
                or p["version_id"] != version_id
                or not p.get("reviewed")
                or p.get("applied_version_id")
                for p in proposals
            ):
                raise ConflictError(
                    "Chỉ áp dụng đề xuất đã kiểm tra, chưa áp dụng và thuộc đúng phiên bản/cuộc trò chuyện."
                )
            source = self.store.version(contract_id, version_id)
            text = apply_changes(source["full_text"], proposals)
            new_id = str(uuid4())
            docs = chunk_by_clause(text, contract_id)
            vectors = self.embedder.embed_documents([d.page_content for d in docs])
            if len(vectors) != len(docs):
                raise ValidationError(
                    "Không tạo đủ vector cho bản sửa. Vui lòng thử lại."
                )
            chunks = [
                ContractChunk(
                    contract_id=contract_id,
                    chunk_index=i,
                    clause_number=str(d.metadata.get("clause_number", "")),
                    content=d.page_content,
                    embedding=vectors[i],
                )
                for i, d in enumerate(docs)
            ]
            self.store.stage(
                contract_id,
                new_id,
                version_id,
                text,
                conversation_id,
                proposals,
                chunks,
            )
            with revision_scope(contract_id, new_id):
                analysis, risks = await self.analyze.run(text, contract_id, provider)
            analysis = (
                analysis.model_dump() if hasattr(analysis, "model_dump") else analysis
            )
            if analysis.get("required_content"):
                analysis = self.analyze.enrich_required_content(analysis)
            risks = [r.model_dump() if hasattr(r, "model_dump") else r for r in risks]
            return self.store.publish(
                contract_id,
                new_id,
                version_id,
                analysis,
                risks,
                conversation_id,
                proposal_ids
                + [
                    p["source_proposal_id"]
                    for p in proposals
                    if p.get("source_proposal_id")
                ],
                operation_id,
                attempt_id,
            )
        except BaseException:
            self.store.fail_application(operation_id, attempt_id)
            raise
        finally:
            if claimed:
                self.store.claim_conversation(conversation_id, False, claimed)
