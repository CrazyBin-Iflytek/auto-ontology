// SPDX-License-Identifier: Apache-2.0
import type { DocumentSource } from '../types/chat';

/** A pure formatter shared by initial messages and persisted conversation replay. */
export const documentSourceLabel = (source: DocumentSource): string => {
	const parts = [source.document ?? ''];
	const pages = source.pages?.filter((page) => Number.isInteger(page) && page > 0);
	if (pages?.length) parts.push(`pages ${[...new Set(pages)].sort((a, b) => a - b).join(', ')}`);
	else if (source.page != null) parts.push(`page ${source.page}`);
	if (source.section_heading) parts.push(source.section_heading);
	if (source.table_index != null) parts.push(`表 ${source.table_index}`);
	return parts.filter(Boolean).join(' · ');
};
