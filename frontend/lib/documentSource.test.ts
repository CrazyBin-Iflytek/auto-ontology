// SPDX-License-Identifier: Apache-2.0
import { expect, test } from 'vitest';
import { documentSourceLabel } from './documentSource';

test('complete cross-page provenance survives serialized replay', () => {
	const source = JSON.parse(
		JSON.stringify({ document: 'table.pdf', page: 2, pages: [2, 3], table_index: 1 }),
	);
	expect(documentSourceLabel(source)).toBe('table.pdf · pages 2, 3 · 表 1');
});
test('legacy messages retain their single page', () => {
	expect(documentSourceLabel({ document: 'old.pdf', page: 4 })).toBe('old.pdf · page 4');
	expect(
		documentSourceLabel({ document: 'w.doc', section_heading: '基础保修', table_index: 1 }),
	).toBe('w.doc · 基础保修 · 表 1');
});
