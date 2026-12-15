"""Exercise real HTTP, SSE, report exports and reviewed edits using synthetic data.

Run inside the API container. Credentials stay in memory and are never saved.
Only the newly created audit account and contract are changed; evidence is retained.
"""

import argparse
import io
import json
import secrets
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from docx import Document


ORIGINAL = """HỢP ĐỒNG LAO ĐỘNG — MẪU KIỂM THỬ, KHÔNG CÓ GIÁ TRỊ GIAO KẾT
Toàn bộ tên, địa chỉ và thông tin sau đây là dữ liệu giả lập phục vụ kiểm thử phần mềm.
Ngày ký: 15/12/2026.
Bên A: Công ty Mẫu Kiểm Thử, địa chỉ: quận Ba Đình, Hà Nội. Người đại diện: Trần Mẫu, Giám đốc.
Bên B: Nguyễn Kiểm Thử, sinh ngày 01/01/1995, địa chỉ: quận Ba Đình, Hà Nội.
Điều 1. Công việc, địa điểm và thời hạn hợp đồng
Người lao động làm nhân viên hành chính tại trụ sở Bên A, quận Ba Đình, Hà Nội. Hợp đồng có thời hạn từ ngày 01/01/2027 đến hết ngày 31/12/2027.
Điều 2. Tiền lương và xử lý kỷ luật
Mức lương theo công việc là 12.000.000 đồng/tháng, thanh toán bằng chuyển khoản vào ngày 05 của tháng kế tiếp. Nếu vi phạm nội quy, người lao động bị phạt 200.000 đồng và khấu trừ vào lương.
Điều 3. Thời giờ làm việc và chấm dứt hợp đồng
Người lao động làm việc 8 giờ mỗi ngày, 40 giờ mỗi tuần, nghỉ hằng tuần vào thứ Bảy và Chủ nhật. Việc nghỉ phép, tham gia bảo hiểm, xử lý kỷ luật và chấm dứt hợp đồng thực hiện theo pháp luật lao động. Hợp đồng lập thành hai bản, mỗi bên giữ một bản.
"""

REVISED = """Điều 2. Tiền lương và xử lý kỷ luật
Mức lương theo công việc là 12.000.000 đồng/tháng, thanh toán bằng chuyển khoản vào ngày 05 của tháng kế tiếp.
Việc xử lý kỷ luật lao động thực hiện theo quy định của pháp luật lao động. Không áp dụng phạt tiền hoặc cắt lương thay việc xử lý kỷ luật lao động."""


class LiveCheck:
    def __init__(self, base, output, run_id):
        self.base, self.output, self.run_id = base.rstrip("/"), output, run_id
        self.token = None
        self.started = time.monotonic()
        self.summary = {"run_id": run_id, "checks": [], "status": "running"}
        output.mkdir(parents=True, exist_ok=False)

    def save(self, name, data):
        (self.output / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def mark(self, name, condition=True, *, fatal=True, **details):
        entry = {"check": name, "passed": bool(condition), "elapsed_seconds": round(time.monotonic() - self.started, 2), **details}
        self.summary["checks"].append(entry)
        self.save("summary", self.summary)
        print(json.dumps(entry, ensure_ascii=False), flush=True)
        if fatal:
            assert condition, name

    def request(self, path, data=None, *, raw=None, headers=None, expected=200, token=None, method=None):
        auth = token if token is not None else self.token
        request_headers = {"Authorization": f"Bearer {auth}"} if auth else {}
        request_headers.update(headers or {})
        if data is not None:
            raw = json.dumps(data, ensure_ascii=False).encode()
            request_headers["Content-Type"] = "application/json"
        req = Request(self.base + path, data=raw, headers=request_headers, method=method)
        try:
            response = urlopen(req, timeout=900)
        except HTTPError as exc:
            response = exc
        body = response.read()
        detail = "authentication response omitted" if path.startswith("/api/v1/auth/") else body.decode(errors="replace")[:500]
        assert response.status == expected, f"{path}: expected HTTP {expected}, got {response.status}: {detail}"
        return body, response.headers

    def api(self, path, data=None, **kwargs):
        body, _ = self.request("/api/v1" + path, data, **kwargs)
        return json.loads(body)

    def register(self, suffix="owner"):
        email = f"contractlens-{self.run_id}-{suffix}@example.com"
        password = secrets.token_urlsafe(32)
        result = self.api("/auth/register", {"email": email, "password": password})
        # Persist identity only. The password and access token never enter artifacts.
        return result["access_token"], {"email": email, "user_id": result["user_id"]}

    def reports(self, contract_id, report_id, prefix):
        for fmt in ("json", "md", "docx", "html"):
            body, headers = self.request(f"/api/v1/contracts/{contract_id}/report?" + urlencode({"report_id": report_id, "format": fmt}))
            (self.output / f"{prefix}.{fmt}").write_bytes(body)
            if fmt == "json":
                assert json.loads(body)["analysis"]["report_id"] == report_id
            elif fmt == "docx":
                assert Document(io.BytesIO(body)).paragraphs
            elif fmt == "html":
                assert b"<html" in body.lower()
            else:
                assert len(body.decode()) > 100
            assert headers.get_content_type() != "application/octet-stream"
        self.mark(prefix + "_exports", formats=["json", "md", "docx", "html"])

    def sse(self, payload):
        request = Request(self.base + "/api/v1/chat/stream", data=json.dumps(payload, ensure_ascii=False).encode(), headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        events, event, data, duplicate_checked = [], "", [], False
        with urlopen(request, timeout=900) as response:
            assert response.headers.get_content_type() == "text/event-stream"
            assert response.headers.get("X-Accel-Buffering") == "no"
            for raw in response:
                line = raw.decode().rstrip("\r\n")
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
                elif not line and event:
                    frame = {"event": event, "data": json.loads("\n".join(data)), "at_seconds": round(time.monotonic() - self.started, 2)}
                    events.append(frame)
                    self.save("sse_events", events)
                    print(json.dumps({"event": event, "at_seconds": frame["at_seconds"]}), flush=True)
                    if not duplicate_checked and event == "step":
                        self.api("/chat/stream", payload, expected=409)
                        self.mark("concurrent_stream_rejected_before_sse")
                        duplicate_checked = True
                    event, data = "", []
        self.mark("sse_one_done_no_error", sum(e["event"] == "done" for e in events) == 1 and not any(e["event"] == "error" for e in events))
        return next(e["data"] for e in events if e["event"] == "done")

    def run(self):
        deadline = time.monotonic() + 180
        while True:
            try:
                health, _ = self.request("/health")
                assert json.loads(health)["status"] == "ok"
                break
            except (URLError, ConnectionError):
                if time.monotonic() > deadline:
                    raise
                time.sleep(2)
        self.mark("backend_healthy")
        self.token, identity = self.register()
        self.summary["identity"] = identity
        provider = self.api("/models")[0]["provider"]
        self.summary["provider"] = provider
        doc = Document()
        for line in ORIGINAL.splitlines():
            doc.add_paragraph(line)
        source = self.output / "source.docx"
        doc.save(source)
        boundary = "audit-" + uuid4().hex
        multipart = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{self.run_id}.docx"\r\nContent-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document\r\n\r\n').encode() + source.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        upload = self.api("/upload", raw=multipart, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        self.save("upload", upload)
        cid = upload["contract_id"]
        self.summary["contract_id"] = cid
        self.mark("upload_parsed", upload["chunk_count"] >= 3, chunks=upload["chunk_count"])
        print('Starting real analysis', flush=True)
        analyzed = self.api("/analyze", {"contract_id": cid, "provider": provider})
        self.save("analysis_before", analyzed)
        analysis = analyzed["analysis"]
        rid, vid = analysis["report_id"], analysis["version_id"]
        self.summary.update(original_report_id=rid, original_version_id=vid, coverage_before=analysis.get("coverage"))
        before = self.api(f"/contracts/{cid}/reports/{rid}")
        self.save("snapshot_before", before)
        self.mark("analysis_has_report_and_clauses", bool(rid and vid and len(analysis["clauses"]) >= 3), coverage=analysis.get("coverage"))
        self.reports(cid, rid, "report_before")
        conv = self.api(f"/contracts/{cid}/conversations", {"perspective": "neutral"})
        thread = conv["conversation_id"]
        self.summary["conversation_id"] = thread
        context = next((r for r in analyzed["risks"] if r.get("clause_ref") == "Điều 2" and r.get("item_id")), None)
        payload = {"contract_id": cid, "conversation_id": thread, "version_id": vid, "provider": provider}
        if context:
            payload["report_context"] = {"report_id": rid, "item_id": context["item_id"]}
        answer = self.api("/chat", {**payload, "question": "Theo Điều 2 của hợp đồng, tiền lương được trả bằng cách nào và vào ngày nào? Chỉ trả lời theo nội dung hợp đồng."})
        self.save("chat_json", answer)
        self.mark("chat_json_complete", bool(answer.get("answer", "").strip()) and bool(answer.get("message_id")) and answer.get("version_id") == vid and answer.get("conversation_id") == thread and not answer.get("needs_clarification"))
        proposed = self.sse({**payload, "question": "Hãy đề xuất thay toàn bộ Điều 2 để bỏ quy định phạt tiền 200.000 đồng và khấu trừ lương khi vi phạm nội quy. Giữ nguyên mức lương 12.000.000 đồng/tháng, trả bằng chuyển khoản vào ngày 05 tháng kế tiếp. Tạo một thẻ đề xuất sửa Điều 2 hoàn chỉnh, bắt đầu bằng tiêu đề Điều 2, để tôi kiểm tra và áp dụng. Không sửa Điều khác."})
        self.save("chat_sse_done", proposed)
        candidates = [p for p in proposed.get("proposals", []) if p.get("clause_number") == "2"]
        self.mark("sse_proposal_persisted", bool(candidates) and bool(proposed.get("message_id")), sources=len(proposed.get("legal_sources", [])), proposals=len(candidates))
        proposal = candidates[0]
        self.api(f"/contracts/{cid}/proposals/apply", {"conversation_id": thread, "version_id": vid, "proposal_ids": [proposal["proposal_id"]], "operation_id": str(uuid4()), "provider": provider}, expected=409)
        self.mark("unreviewed_apply_blocked")
        reviewed = self.api(f"/contracts/{cid}/proposals/review", {"conversation_id": thread, "edits": [{"proposal_id": proposal["proposal_id"], "revised_text": REVISED}], "provider": provider})
        self.save("review", reviewed)
        current = self.api(f"/contracts/{cid}/versions")
        self.mark("review_does_not_publish", current["current"]["version_id"] == vid and all(p.get("reviewed") and p.get("legal_sources") for p in reviewed["proposals"]))
        apply_payload = {"conversation_id": thread, "version_id": reviewed["version_id"], "proposal_ids": [p["proposal_id"] for p in reviewed["proposals"]], "operation_id": str(uuid4()), "provider": provider}
        print('Starting real apply and re-analysis', flush=True)
        applied = self.api(f"/contracts/{cid}/proposals/apply", apply_payload)
        self.save("applied", applied)
        new_rid, new_vid = applied["report_id"], applied["version_id"]
        self.summary.update(current_report_id=new_rid, current_version_id=new_vid, coverage_after=applied["analysis"].get("coverage"))
        after = self.api(f"/contracts/{cid}/reports/{new_rid}")
        old = self.api(f"/contracts/{cid}/reports/{rid}")
        self.save("snapshot_after", after)
        self.mark("new_version_and_exact_edited_text", new_vid != vid and new_rid != rid and " ".join(REVISED.split()) in " ".join(after["full_text"].split()) and "bị phạt 200.000 đồng" not in after["full_text"])
        self.mark("unrelated_clauses_unchanged", before["full_text"].split("Điều 2.", 1)[0] == after["full_text"].split("Điều 2.", 1)[0] and before["full_text"].split("Điều 3.", 1)[1] == after["full_text"].split("Điều 3.", 1)[1])
        self.mark("old_report_unchanged", old["full_text"] == before["full_text"] and old["risks"] == before["risks"])
        versions = self.api(f"/contracts/{cid}/versions")
        self.save("versions", versions)
        repeated = self.api(f"/contracts/{cid}/proposals/apply", apply_payload)
        self.mark("apply_idempotent", repeated == applied and self.api(f"/contracts/{cid}/versions") == versions)
        self.api(f"/contracts/{cid}/proposals/apply", {**apply_payload, "operation_id": str(uuid4())}, expected=409)
        self.mark("stale_version_rejected")
        self.reports(cid, new_rid, "report_after")
        for report_id, expected_text, name in ((rid, before["full_text"], "working_before"), (new_rid, after["full_text"], "working_after")):
            body, _ = self.request(f"/api/v1/contracts/{cid}/report?" + urlencode({"report_id": report_id, "format": "docx", "kind": "working"}))
            (self.output / f"{name}.docx").write_bytes(body)
            extracted = " ".join(p.text for p in Document(io.BytesIO(body)).paragraphs)
            self.mark(name + "_exact", " ".join(expected_text.split()) == " ".join(extracted.split()))
        followup = self.api("/chat", {"contract_id": cid, "conversation_id": thread, "version_id": new_vid, "provider": provider, "question": "Trong bản hợp đồng hiện hành, Điều 2 còn quy định người lao động bị phạt 200.000 đồng khi vi phạm nội quy không? Chỉ trả lời theo nguyên văn Điều 2 đang áp dụng."})
        self.save("chat_after_apply", followup)
        self.mark("chat_reads_applied_version", followup["version_id"] == new_vid and bool(followup["answer"].strip()) and bool(followup.get("message_id")) and not followup.get("needs_clarification") and "2" in followup.get("source_clauses", []), fatal=False)
        history = self.api(f"/chat/{cid}/history?" + urlencode({"conversation_id": thread}))
        self.save("history", history)
        self.mark("history_and_application_status", len(history["messages"]) == 3 and len(history["transitions"]) == 1 and any(p.get("applied_version_id") == new_vid for m in history["messages"] for p in m.get("proposals", [])), fatal=False)
        stranger, _ = self.register("other")
        for path, data in ((f"/contracts/{cid}/reports/{new_rid}", None), ("/chat/stream", {"contract_id": cid, "question": "ownership check"})):
            self.api(path, data, token=stranger, expected=404)
        self.mark("report_and_sse_ownership_enforced")
        assert all(check["passed"] for check in self.summary["checks"]), "One or more live checks failed"
        self.summary["status"] = "passed"
        self.save("summary", self.summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    live = LiveCheck(args.base, args.output, args.run_id)
    try:
        live.run()
    except Exception as exc:
        live.summary.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        live.save("summary", live.summary)
        raise


if __name__ == "__main__":
    main()
