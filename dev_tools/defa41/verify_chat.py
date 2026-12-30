# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Serial, filename-scoped product Chat checks against isolated synthetic uploads."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import time

from dev_tools.defa41.acceptance import client, question
from dev_tools.defa41.run_local import environment, verify


def cases(sample: str):
    """Each tuple supplies the question, facts, page, table, section and excluded fact."""
    if sample in ("warranty-zh.doc", "warranty-zh.docx"):
        for index, chapter, months, other in (
            (1, "基础保修", "29", "47"),
            (2, "延长服务", "47", "29"),
        ):
            yield (
                f"根据 {{name}} 的‘{chapter}’章节第 {index} 表，工业扫描仪保修期是多少个月？",
                [months],
                None,
                index,
                "Warranty Handbook / " + chapter,
                other,
            )
    elif sample in ("orion-warranty-handbook.doc", "orion-warranty-handbook.docx"):
        yield (
            "In {name} Table 1, how many months is the industrial scanner warranty?",
            ["29"],
            None,
            1,
            "Warranty Handbook / Coverage periods",
            "14",
        )
    elif sample == "retention-cross-page-table.pdf":
        yield (
            "In {name} Table 1, how many months are specified for CONTINUATION-003?",
            ["47"],
            2,
            1,
            None,
            "29",
        )
    elif sample == "image-only-retention-memo.pdf":
        yield (
            "What retention code and period does {name} specify?",
            ["COPPER-829", "83"],
            1,
            None,
            None,
            None,
        )
    elif sample == "retention-zh-scan.pdf":
        yield (
            "根据 {name}，留存代码和期限是多少？",
            ["COPPER-829", "83"],
            1,
            None,
            None,
            None,
        )
    elif sample == "orion-return-policy.pdf":
        yield (
            "In {name}, how many calendar days is the return period and what is the USD fee?",
            ["37", "19"],
            2,
            None,
            None,
            None,
        )
    elif sample == "retention-mixed.pdf":
        yield (
            "In {name}, what is the scanned body token on page 4 under NATIVE-TITLE-004?",
            ["SCAN-BODY-004"],
            4,
            None,
            None,
            "SCAN-BODY-003",
        )
    else:
        raise ValueError("Unknown synthetic fixture")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("states", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", nargs="+")
    parser.add_argument("--repeat", type=int, choices=[1, 2, 3], default=3)
    args = parser.parse_args()
    env = environment()
    verify(env)
    os.environ.update(env)
    from auto_ontology.dal.session import get_engine
    from unstructured_ao import dal

    args.output.mkdir(parents=True, exist_ok=False)
    rows = [json.loads(line) for line in args.states.read_text().splitlines()]
    by_name = {d["sample"]: d for d in rows}
    completed = 0
    errors = 0
    with client() as c, (args.output / "results.jsonl").open("x") as log:
        for sample in args.samples or list(by_name):
            doc = by_name[sample]
            assert doc["status"] == "ready"
            with get_engine().connect() as db:
                chunks = dal.get_document_chunks(db, doc["id"])
            for pattern, facts, page, table, section, excluded in cases(sample):
                prompt = pattern.format(name=doc["name"])
                matches = [
                    ch
                    for ch in chunks
                    if ch["page_number"] == page
                    and ch["source_metadata"].get("table_index") == table
                    and all(fact in ch["content"] for fact in facts)
                ]
                assert len(matches) == 1, sample
                ch = matches[0]
                identity = dict(
                    document_id=doc["id"],
                    document=doc["name"],
                    chunk_id=str(ch["id"]),
                    page=page,
                    table_index=table,
                )
                if section:
                    assert ch["source_metadata"]["section_heading"] == section
                    identity.update(section_heading=section)
                if sample == "retention-cross-page-table.pdf":
                    assert ch["source_metadata"]["page_numbers"] == [2, 3]
                    identity.update(pages=[2, 3])
                for i in range(args.repeat):
                    completed += 1
                    row = dict(
                        question=prompt,
                        expected=facts,
                        identity=identity,
                        repetition=i + 1,
                        start=time.time(),
                    )
                    try:
                        result = question(
                            c,
                            prompt,
                            facts,
                            identity,
                            args.output / f"chat-{completed}",
                        )
                        row.update(result)
                        if excluded:
                            assert excluded not in result["answer"].replace(
                                doc["name"], ""
                            )
                        row["ok"] = True
                    except Exception as exc:
                        row.update(ok=False, error=type(exc).__name__)
                        errors += 1
                    row["seconds"] = round(time.time() - row["start"], 3)
                    print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
                    print(
                        completed, sample, table, row["ok"], row["seconds"], flush=True
                    )
    return int(bool(errors) or not completed)


if __name__ == "__main__":
    raise SystemExit(main())
