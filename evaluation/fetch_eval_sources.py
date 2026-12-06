"""Cache public official legal sources for audit only, never for system retrieval."""
import concurrent.futures
import hashlib
import gzip
import html
import json
from pathlib import Path
import re
import urllib.request
from urllib.parse import urljoin

SOURCES = {
    'civil_gazette': 'https://congbao.chinhphu.vn/van-ban/luat-so-91-2015-qh13-18397.htm',
    'tourism_gazette': 'https://congbao.chinhphu.vn/van-ban/luat-so-09-2017-qh14-24241.htm',
    'information_gazette': 'https://congbao.chinhphu.vn/van-ban/luat-so-104-2016-qh13-19619.htm',
    'environment_2026': 'https://congbaocdn.chinhphu.vn/180507251028987904/2026/4/28/469382-1777361599_v1_1777362029_signed.pdf',
    'public_employee_2019': 'https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2019/12/30926/30374-1-2020313-31426-vbhn-vpqh.pdf',
    'constitution_2025': 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/7/52-vbhn-vpqh.pdf',
    'civil_2015': 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2016/01/91_.pdf',
    'tourism_2017': 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2017/07/09.signed.pdf',
    'cinema_2022': 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2022/07/05-2022-qh15..pdf',
    'information_2016': 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2016/05/104.signed.pdf',
    'education_2026': 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/3/72-vbhn-vpqh.pdf',
    'labor_2025': 'https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/9/125-vbhn-vpqh.pdf',
    'insurance_2025': 'https://congbaocdn.chinhphu.vn/CongBaoCP/CongBao/2025/8/45847/58232-1-1093-1094.pdf',
    'youth_2025': 'https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2025/8/45995/58572-1-20251251-125292-vbhn-vpqh.pdf',
    'family_2025': 'https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2025/8/46059/58694-1-20251299-1300121-vbhn-vpqh.pdf',
    'arbitration_2025': 'https://congbao.cdnchinhphu.vn/CongBaoCP/VanBan/2025/8/45852/58240-1-20251095-109660-vbhn-vpqh.pdf',
    'drug_2025': 'https://vanban.chinhphu.vn/?docid=215316&pageid=27160',
    'teacher_2025': 'https://xaydungchinhsach.chinhphu.vn/toan-van-luat-nha-giao-119250703171419548.htm',
    'public_employee_2026': 'https://xaydungchinhsach.chinhphu.vn/toan-van-luat-vien-chuc-so-129-2025-qh15-119260107101503932.htm',
}
OUT = Path(__file__).resolve().parents[1] / 'outputs/defense_eval_20261206/evidence'


def fetch(item):
    import pdfplumber
    from html.parser import HTMLParser
    name, url = item
    cached = OUT / (name + '.txt')
    snapshots = [OUT / (name + suffix) for suffix in ('.pdf', '.html')]
    if any(p.exists() for p in snapshots):
        path = next(p for p in snapshots if p.exists())
        data = path.read_bytes()
        if path.suffix == '.pdf' and cached.exists():
            return {'name': name, 'url': url, 'sha256': hashlib.sha256(data).hexdigest(),
                    'text_chars': len(cached.read_text(encoding='utf-8'))}
    else:
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
    suffix = '.pdf' if data.startswith(b'%PDF') else '.html'
    path = OUT / (name + suffix)
    if path.exists() and path.read_bytes() != data:
        raise ValueError('Source changed; retain previous snapshot: ' + name)
    path.write_bytes(data)
    if suffix == '.pdf':
        with pdfplumber.open(path) as doc:
            text = '\n\n'.join(p.extract_text() or '' for p in doc.pages)
    else:
        decoded = gzip.decompress(data) if data.startswith(b'\x1f\x8b') else data
        source = decoded.decode('utf-8')
        links = [urljoin(url, s) for s in re.findall(r'["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\']', source, re.I)]
        class Text(HTMLParser):
            def __init__(self):
                super().__init__(); self.parts = []
            def handle_data(self, value):
                self.parts.append(value)
        parser = Text(); parser.feed(source)
        text = '\n'.join(parser.parts)
        if name == 'drug_2025':
            candidates = [s for s in links if '117-' in s]
            if candidates:
                return fetch((name + '_pdf', candidates[0]))
        if name.endswith('_gazette'):
            candidates = [s for s in links if 'congbaocdn.chinhphu.vn/' in s]
            if not candidates:
                candidates = [html.unescape(s) for s in links if 'g7.cdnchinhphu.vn/api/download/' in s]
            if not candidates:
                raise ValueError('Official PDF link missing: ' + name)
            return fetch((name + '_pdf', candidates[0]))
    (OUT / (name + '.txt')).write_text(text, encoding='utf-8')
    return {'name': name, 'url': url, 'sha256': hashlib.sha256(data).hexdigest(), 'text_chars': len(text)}


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(fetch, SOURCES.items()))
    (OUT / 'manifest.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=True))
