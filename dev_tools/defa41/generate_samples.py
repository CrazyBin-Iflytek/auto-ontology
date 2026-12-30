# SPDX-License-Identifier: Apache-2.0
"""Generate authorized synthetic office documents and a versioned gold manifest."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any


def generate(root: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    from docx import Document

    root.mkdir(parents=True, exist_ok=True)
    font_path = "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"
    if not Path(font_path).is_file():
        font_path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    font = ImageFont.truetype(font_path, 34)
    manifest: dict[str, Any] = {"version": 1, "generator": "DEFA-41-v1", "samples": {}}

    def raster(lines: list[str]) -> Any:
        image = Image.new("RGB", (1190, 1684), "white")
        draw = ImageDraw.Draw(image)
        for n, line in enumerate(lines):
            draw.text((100, 160 + n * 70), line, font=font, fill="black")
        return image

    def pdf(name: str, pages: list[tuple[str, list[str]]]) -> None:
        output = root / name
        doc = canvas.Canvas(str(output), pagesize=(595, 842), invariant=1)
        for kind, lines in pages:
            if kind in {"scan", "mixed"}:
                image = raster(lines)
                doc.drawImage(ImageReader(image), 0, 0, width=595, height=842)
            elif kind == "text":
                doc.setFont("Helvetica", 16)
                for n, line in enumerate(lines):
                    doc.drawString(50, 760 - n * 35, line)
            if kind == "mixed":
                doc.setFont("Helvetica", 18)
                doc.drawString(50, 805, "NATIVE-TITLE-004")
            doc.showPage()
        doc.save()
        manifest["samples"][name] = {
            "pages": len(pages),
            "page_text": {str(i + 1): lines for i, (_, lines) in enumerate(pages)},
        }

    pdf(
        "image-only-retention-memo.pdf",
        [("scan", ["COPPER-829", "Retention is 83 months."])],
    )
    pdf(
        "retention-zh-scan.pdf",
        [("scan", ["铜档案留存代码 COPPER-829", "留存期限为 83 个月。"])],
    )
    pdf(
        "retention-mixed.pdf",
        [
            ("text", ["NATIVE-BODY-001"]),
            ("blank", []),
            ("scan", ["SCAN-BODY-003"]),
            ("mixed", ["SCAN-BODY-004"]),
        ],
    )
    manifest["samples"]["retention-mixed.pdf"]["page_text"]["4"].insert(
        0, "NATIVE-TITLE-004"
    )
    for count in (300, 301):
        pdf(
            f"retention-{count}-scan.pdf",
            [
                ("scan", [f"PAGE-TOKEN-{i:03d}", f"铜档案留存 {i:03d} COPPER-829"])
                for i in range(1, count + 1)
            ],
        )
    pdf("all-blank.pdf", [("blank", []), ("blank", [])])
    doc = canvas.Canvas(
        str(root / "retention-cross-page-table.pdf"), pagesize=(595, 842), invariant=1
    )
    doc.drawString(50, 780, "Retention schedule cover")
    doc.showPage()
    for page, token, months in [(2, "FIRST-ROW-002", 29), (3, "CONTINUATION-003", 47)]:
        doc.setFont("Helvetica", 14)
        doc.drawString(
            50, 800, "Table 1: Retention" if page == 2 else "Table 1 (continued)"
        )
        top = 740
        for y in (top, top - 40, top - 80):
            doc.line(50, y, 545, y)
        for x in (50, 350, 545):
            doc.line(x, top, x, top - 80)
        doc.drawString(60, top - 25, "Device")
        doc.drawString(365, top - 25, "Months")
        doc.drawString(60, top - 65, token)
        doc.drawString(365, top - 65, str(months))
        doc.showPage()
    doc.save()
    manifest["samples"]["retention-cross-page-table.pdf"] = {
        "pages": 3,
        "tables": [
            {
                "table_index": 1,
                "pages": [2, 3],
                "continuation_token": "CONTINUATION-003",
                "continuation_months": 47,
            }
        ],
    }
    pdf(
        "orion-return-policy.pdf",
        [
            ("text", ["Return policy"]),
            ("text", ["Return within 37 calendar days.", "Fee is USD 19."]),
        ],
    )

    def warranty(name: str, chinese: bool = False) -> None:
        doc = Document()
        doc.add_heading("Warranty Handbook", 0)
        sections = (
            [("基础保修", 29), ("延长服务", 47)]
            if chinese
            else [("Coverage periods", 29)]
        )
        for heading, months in sections:
            doc.add_heading(heading, 1)
            table = doc.add_table(rows=1, cols=2)
            table.style = "Table Grid"
            table.rows[0].cells[0].text = "设备" if chinese else "Device"
            table.rows[0].cells[1].text = (
                "保修期限（月）" if chinese else "Warranty months"
            )
            for device, term in [
                ("标准扫描仪" if chinese else "Standard scanner", 14),
                ("工业扫描仪" if chinese else "Industrial scanner", months),
            ]:
                cells = table.add_row().cells
                cells[0].text = device
                cells[1].text = str(term)
        doc.save(root / name)
        manifest["samples"][name] = {
            "tables": [
                {"table_index": i + 1, "section": h, "industrial_months": m}
                for i, (h, m) in enumerate(sections)
            ]
        }

    warranty("orion-warranty-handbook.docx")
    warranty("warranty-zh.docx", True)
    # Author DOC fixtures independently. This host's Writer DOCX->DOC export
    # flattens python-docx table grids. Verify the actual binary round-trip so
    # the fixture really exercises native Word tables, never plain paragraphs.
    with tempfile.TemporaryDirectory(prefix="defa41-fixtures-") as name:
        profile = Path(name) / "profile"
        for filename in ["orion-warranty-handbook.docx", "warranty-zh.docx"]:
            entry = manifest["samples"][filename]
            html = Path(name) / Path(filename).with_suffix(".html")
            tables = []
            for table in entry["tables"]:
                zh = filename == "warranty-zh.docx"
                tables.append(
                    f'<h2>{table["section"]}</h2><table border="1">'
                    "<tr><th>设备 Device</th><th>保修期限（月） Warranty months</th></tr>"
                    f"<tr><td>{'标准扫描仪' if zh else 'Standard scanner'}</td><td>14</td></tr>"
                    f"<tr><td>{'工业扫描仪' if zh else 'Industrial scanner'}</td><td>{table['industrial_months']}</td></tr></table>"
                )
            html.write_text(
                '<html><head><meta charset="utf-8"></head><body><h1>Warranty Handbook</h1>'
                + "".join(tables)
                + "</body></html>"
            )
            subprocess.run(
                [
                    shutil.which("soffice") or "soffice",
                    "-env:UserInstallation=" + profile.as_uri(),
                    "--headless",
                    "--convert-to",
                    "doc:MS Word 97",
                    "--outdir",
                    str(root),
                    str(html),
                ],
                check=True,
                timeout=120,
                capture_output=True,
            )
            output = root / Path(filename).with_suffix(".doc")
            if output.read_bytes()[:8] != bytes.fromhex("d0cf11e0a1b11ae1"):
                raise ValueError("Not a genuine CFB document")
            from unstructured_ao.legacy_doc import convert_legacy_doc

            roundtrip = Path(name) / "roundtrip.docx"
            convert_legacy_doc(output, roundtrip, 120)
            if len(Document(roundtrip).tables) != len(entry["tables"]):
                raise ValueError(
                    "The DOC fixture lost its native tables in conversion."
                )
            manifest["samples"][output.name] = copy.deepcopy(entry)
            manifest["samples"][output.name]["generator"] = (
                "native HTML table via Writer MS Word 97, roundtrip verified"
            )
    (root / "bad.doc").write_bytes(b"Not a Word document")
    (root / "bad.pdf").write_bytes(b"%PDF-corrupt")
    for path in root.iterdir():
        if path.suffix in {".pdf", ".doc", ".docx"}:
            entry = manifest["samples"].setdefault(path.name, {})
            entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            entry["bytes"] = path.stat().st_size
    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".defa41/samples"))
    args = parser.parse_args()
    generate(args.output.resolve())


if __name__ == "__main__":
    main()
