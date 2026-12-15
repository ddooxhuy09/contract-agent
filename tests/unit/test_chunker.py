from app.document.chunker import chunk_by_clause


def test_chunk_by_clause_with_pattern():
    text = "Điều 1. Nội dung hợp đồng\nĐây là nội dung.\nĐiều 2. Nghĩa vụ\nNghĩa vụ các bên."
    docs = chunk_by_clause(text, "test-1")
    assert len(docs) >= 2
    assert all(d.metadata["contract_id"] == "test-1" for d in docs)


def test_chunk_by_clause_fallback():
    text = "A" * 2000
    docs = chunk_by_clause(text, "test-2")
    assert len(docs) >= 1
    assert docs[0].metadata["contract_id"] == "test-2"


def _clause_numbers(text):
    return [d.metadata["clause_number"] for d in chunk_by_clause(text, "t")]


def test_chunk_by_clause_heading_alone_on_line():
    text = "HỢP ĐỒNG\nĐiều 1\nNội dung một.\nĐiều 2\nNội dung hai.\n"
    assert _clause_numbers(text) == ["Preamble", "1", "2"]


def test_chunk_by_clause_uppercase_heading_with_colon():
    text = "ĐIỀU 1: Phạm vi\nA.\nĐIỀU 2: Giá\nB."
    assert _clause_numbers(text) == ["1", "2"]


def test_chunk_by_clause_muc_headings_when_no_dieu():
    text = "HỢP ĐỒNG DÂN SỰ\nMục A\nNội dung A.\nMục B\nNội dung B."
    assert _clause_numbers(text) == ["Preamble", "A", "B"]


def test_chunk_by_clause_khoan_headings_when_no_dieu_or_muc():
    text = "ĐIỀU KHOẢN NGƯỜI TIÊU DÙNG\nKhoản A\nMột.\nKhoản B\nHai."
    assert _clause_numbers(text) == ["Preamble", "A", "B"]


def test_chunk_by_clause_dieu_wins_over_muc_and_khoan():
    text = "Điều 1\nMục A\nx\nKhoản B\ny\nĐiều 2\nz"
    assert _clause_numbers(text) == ["1", "2"]


def test_chunk_by_clause_inline_reference_does_not_split():
    text = "Điều 1\nCác bên thực hiện theo Điều 5. của Luật Thương mại.\nĐiều 2\nHết."
    assert _clause_numbers(text) == ["1", "2"]


def test_wrapped_reference_at_line_start_does_not_split():
    # DOCX wrap put a cross-reference at the start of a line inside Điều 11 (MAU THẠT.docx).
    text = ("Điều 11. Chấm dứt\nCác nghĩa vụ tại\nĐiều 8, khoản 4 Điều 10 của Hợp đồng tiếp tục.\n"
            "Điều 8 của Hợp đồng vẫn áp dụng.\nĐiều 12. Chung\nHết.")
    assert _clause_numbers(text) == ["11", "12"]


def test_chunk_by_clause_legacy_inline_heading_still_splits():
    text = "Mở đầu. Điều 1. Một\nnội dung Điều 2. Hai\nnội dung"
    assert _clause_numbers(text) == ["Preamble", "1", "2"]


def _parts(text):
    return [(d.metadata["clause_number"], d.page_content) for d in chunk_by_clause(text, "t")]


def test_header_split_into_can_cu_and_parties():
    text = ("HỢP ĐỒNG LAO ĐỘNG\nCăn cứ Bộ luật Lao động số 45/2019/QH14;\nCăn cứ nhu cầu hai bên.\n"
            "Hôm nay ngày 01/01/2026, tại Hà Nội.\nNgười sử dụng lao động: Công ty X\nĐịa chỉ: Hà Nội\n"
            "Người lao động: Ông Y\nCCCD: 0790\nĐiều 1. Thời hạn\n12 tháng.")
    assert _parts(text) == [
        ("Preamble", "HỢP ĐỒNG LAO ĐỘNG"),
        ("Căn cứ", "Căn cứ Bộ luật Lao động số 45/2019/QH14;\nCăn cứ nhu cầu hai bên."),
        ("Preamble", "Hôm nay ngày 01/01/2026, tại Hà Nội."),
        ("Bên A", "Người sử dụng lao động: Công ty X\nĐịa chỉ: Hà Nội"),
        ("Bên B", "Người lao động: Ông Y\nCCCD: 0790"),
        ("1", "Điều 1. Thời hạn\n12 tháng."),
    ]


def _budget(monkeypatch, tokens, counter=len):
    """Set the embedding token budget; ``counter`` = 1 token per char unless the real tokenizer is wanted."""
    from app.document import chunker

    monkeypatch.setattr(chunker, "get_settings", lambda: type("S", (), {"embedding_max_seq_length": tokens})())
    if counter is not None:
        monkeypatch.setattr(chunker, "count_tokens", counter)
    return chunker


def test_long_clause_cut_between_khoan_without_overlap(monkeypatch):
    chunker = _budget(monkeypatch, 200)
    khoan = [f"Khoản {i}: Bên B có nghĩa vụ số {i} theo thỏa thuận của hai bên.\na) điểm a của khoản {i};"
             for i in range(1, 7)]
    body = "Điều 8. Bảo mật\n" + "\n".join(khoan)
    parts = [c for n, c in _parts(body + "\nĐiều 9. Khác\nx") if n == "8"]
    assert len(parts) > 1 and all(len(p) <= 200 for p in parts)  # heading line counted in the budget
    assert all(p.startswith("Điều 8. Bảo mật\n") for p in parts)  # every part names its Điều
    for p in parts:  # a khoản never loses its điểm to the next part
        assert all(f"điểm a của khoản {i}" in p for i in range(1, 7) if f"Khoản {i}:" in p)
    assert chunker.join_clause_parts(parts) == body  # exact rebuild: no overlap, heading kept once


def test_part_that_itself_starts_with_the_heading_is_rebuilt_exactly(monkeypatch):
    chunker = _budget(monkeypatch, 100)
    line = "Căn cứ Bộ luật Lao động số 45/2019/QH14;\n"
    can_cu = line + "Căn cứ Luật Việc làm số 74/2025/QH15;\n" + line  # the first line written twice
    parts = [c for n, c in _parts(can_cu + "Điều 1. A\nx") if n == "Căn cứ"]
    assert len(parts) > 1 and chunker.join_clause_parts(parts) == can_cu.strip()


def test_chunks_fit_the_embedding_model_tokens_not_a_char_count(monkeypatch):
    # A digit-heavy table runs ~1.5 chars/token: a char limit let such a chunk overflow the model.
    from app.infrastructure.embeddings.tokens import count_tokens

    chunker = _budget(monkeypatch, 64, counter=None)  # the real tokenizer (or its safe upper bound)
    rows = "\n".join(f"A{i} | 0312345678 | 8.500.000 | 01/08/2026 | 31/01/2027 | {i * 1234567}" for i in range(1, 30))
    body = "Điều 4. Bảng lương\n" + rows + "\nmột câu rất dài" + " không có dấu chấm" * 60  # cut between words
    parts = [c for n, c in _parts(body) if n == "4"]
    assert len(parts) > 1 and all(count_tokens(p) <= 64 for p in parts)
    assert chunker.join_clause_parts(parts) == body


def test_signature_and_annex_split_off_the_last_clause():
    text = ("Điều 1. A\nx\nĐiều 2. Chung\nHợp đồng lập 02 bản.\nĐẠI DIỆN BÊN A\n(Ký, ghi rõ họ tên)\nNGUYỄN A\n"
            "PHỤ LỤC 01\nDanh mục dữ liệu")
    assert [n for n, _ in _parts(text)] == ["1", "2", "Chữ ký", "PHỤ LỤC 01"]
    assert dict(_parts(text))["2"] == "Điều 2. Chung\nHợp đồng lập 02 bản."
