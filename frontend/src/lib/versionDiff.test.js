import test from 'node:test';
import assert from 'node:assert/strict';
import { lineDiff, riskDiff, reportLabels } from './versionDiff.js';

test('analysis runs share a contract version label', () => {
  const reports = [{ version_id: 'b' }, { version_id: 'a' }, { version_id: 'a' }];
  assert.deepEqual(reportLabels(reports).map(r => r.label), ['Hợp đồng v2 · Phân tích 1', 'Hợp đồng v1 · Phân tích 2', 'Hợp đồng v1 · Phân tích 1']);
});

test('line diff reconstructs both documents and preserves line numbers', () => {
  for (const [before, after] of [['a\nb\nc', 'a\nx\nc'], ['', 'added'], ['removed', ''], ['a\na\nb', 'a\nb\na'], ['a\n', 'a']]) {
    const rows = lineDiff(before, after);
    assert.equal(rows.filter(r => r.kind !== 'add').map(r => r.text).join('\n'), before);
    assert.equal(rows.filter(r => r.kind !== 'remove').map(r => r.text).join('\n'), after);
    assert.deepEqual(rows.filter(r => r.oldLine).map(r => r.oldLine), before.split('\n').map((_, i) => i + 1));
  }
  assert.deepEqual(lineDiff('same', 'same'), []);
  assert.ok(lineDiff('a\r\nb', 'a\nb').every(r => r.kind === 'same'));
});

test('large changed blocks remain exact without a quadratic allocation', () => {
  const before = Array(1001).fill('old').join('\n');
  const after = Array(1001).fill('new').join('\n');
  assert.equal(lineDiff(before, after).length, 2002);
});

test('risk diff ignores snapshot identifiers but detects changed assessments', () => {
  const old = { item_id: 'a', severity: 'warning', issue: 'old' };
  assert.deepEqual(riskDiff([old], [{ ...old, item_id: 'b' }]), { removed: [], added: [] });
  const next = { ...old, issue: 'new' };
  assert.deepEqual(riskDiff([old], [next]), { removed: [old], added: [next] });
});
