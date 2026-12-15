"""Probe contract citations through HTTP using a fresh, explicitly synthetic document."""

import argparse
import json
import re
from pathlib import Path
from uuid import uuid4

from docx import Document

from verify_report_chat_live import LiveCheck, ORIGINAL, REVISED


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='http://127.0.0.1:8000')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args()
    check = LiveCheck(args.base, args.output, args.run_id)
    try:
        check.token, _ = check.register()
        provider = check.api('/models')[0]['provider']
        document = Document()
        # Use the revised wording as the current document; this is not an apply-flow test.
        text, replacements = re.subn(r'Điều 2\.[\s\S]*?(?=Điều 3\.)', REVISED + '\n', ORIGINAL)
        assert replacements == 1
        for line in text.splitlines():
            document.add_paragraph(line)
        source = args.output / 'synthetic.docx'
        document.save(source)
        boundary = 'diag-' + uuid4().hex
        multipart = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="synthetic.docx"\r\n'
            'Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document\r\n\r\n'
        ).encode() + source.read_bytes() + f'\r\n--{boundary}--\r\n'.encode()
        upload = check.api('/upload', raw=multipart, headers={'Content-Type': f'multipart/form-data; boundary={boundary}'})
        contract_id = upload['contract_id']
        version_id = check.api(f'/contracts/{contract_id}/versions')['current']['version_id']
        conversation_id = check.api(f'/contracts/{contract_id}/conversations', {'perspective': 'neutral'})['conversation_id']
        check.summary.update(contract_id=contract_id, version_id=version_id, conversation_id=conversation_id,
                             scope='fresh synthetic current document; not a replay of an existing user checkpoint')
        check.save('summary', check.summary)
        print(json.dumps({'stage': 'chat_start', 'contract_id': contract_id, 'conversation_id': conversation_id}), flush=True)
        answer = check.api('/chat', {
            'contract_id': contract_id, 'conversation_id': conversation_id, 'version_id': version_id,
            'provider': provider,
            'question': 'Trong bản hợp đồng hiện hành, Điều 2 còn quy định người lao động bị phạt 200.000 đồng khi vi phạm nội quy không? Chỉ trả lời theo nguyên văn Điều 2 đang áp dụng.',
        })
        check.save('synthetic_answer', answer)
        check.mark('answer_completed', bool(answer.get('message_id')) and bool(answer.get('answer', '').strip()), fatal=False)
        check.mark('current_version', answer.get('version_id') == version_id, fatal=False)
        check.mark('contract_citation_present', '2' in answer.get('source_clauses', []), fatal=False)
        check.summary['status'] = 'passed' if all(item['passed'] for item in check.summary['checks']) else 'failed'
    except Exception as error:
        check.summary.update(status='failed', error_type=type(error).__name__)
        raise
    finally:
        check.save('summary', check.summary)


if __name__ == '__main__':
    main()
