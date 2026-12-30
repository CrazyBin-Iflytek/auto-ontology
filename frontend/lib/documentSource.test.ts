// SPDX-License-Identifier: Apache-2.0
import { expect, test } from 'vitest';
import { toMessage } from '../api/conversations';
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

function replay(source: unknown) {
	return toMessage({
		id: 'm',
		conversation_id: 'c',
		role: 'assistant',
		content: '47',
		sql_code: null,
		sql_response: null,
		created_at: '2026-12-29',
		metadata: { answer_source: 'documents', sources: [source] },
	}).sources![0];
}

test('chat replay keeps cross-page and table metadata from the API', () => {
	const source = {
		document: 'table.pdf',
		page: 2,
		pages: [2, 3],
		table_index: 1,
		section_heading: '基础保修',
		content_type: 'table',
	};
	expect(replay(source)).toEqual(source);
	expect(documentSourceLabel(replay(source))).toBe('table.pdf · pages 2, 3 · 基础保修 · 表 1');
});

test('invalid optional metadata cannot hide a compatible page on replay', () => {
	const source = replay({
		document: 'old.pdf',
		page: 4,
		pages: [0, -1, '1', 1.5],
		section_heading: {},
		content_type: [],
		table_index: -3,
	});
	expect(source).toEqual({ document: 'old.pdf', page: 4 });
	expect(documentSourceLabel(source)).toBe('old.pdf · page 4');
});
