"""Verify native drawing PDFs and optionally render the complete A3 sheets."""

import argparse
import hashlib
import json
from pathlib import Path
import unicodedata

import pymupdf


def normalized(value):
    return "".join(unicodedata.normalize("NFKC", value).split())


def inspect(folder, preview_folder):
    rows = []
    for path in sorted(folder.glob("*_spec.json")):
        spec = json.loads(path.read_text(encoding="utf-8"))
        name = path.stem.removesuffix("_spec")
        drawing = folder / name / (name + ".SLDDRW")
        pdf = drawing.with_suffix(".pdf")
        item = {"drawing": name, "native_exists": drawing.is_file(), "pdf_exists": pdf.is_file(),
                "associative_dimension_ids_in_spec": [dim["id"] for dim in spec["requiredDimensions"]]}
        if pdf.is_file():
            with pymupdf.open(pdf) as document:
                if len(document) != 1:
                    item["page_count"] = len(document)
                    rows.append(item)
                    continue
                page = document[0]
                text = normalized(page.get_text())
                item.update(
                    page_count=1,
                    paper_a3=abs(page.rect.width - 1190.55) < 1 and abs(page.rect.height - 841.89) < 1,
                    title_block_text_present=normalized("阶段标记") in text and normalized("校核") in text,
                    note_count=len(spec["notes"]),
                    missing_notes=[note for note in spec["notes"] if normalized(note) not in text],
                    linework_paths=len(page.get_drawings()),
                    sha256_pdf=hashlib.sha256(pdf.read_bytes()).hexdigest(),
                )
                if preview_folder is not None:
                    page.get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=False).save(preview_folder / (name + ".png"))
            item["pdf_inspection_passed"] = (
                item["paper_a3"] and item["title_block_text_present"]
                and not item["missing_notes"] and item["linework_paths"] > 5
            )
        rows.append(item)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("drawings", type=Path)
    parser.add_argument("--previews", type=Path)
    args = parser.parse_args()
    if args.previews is not None:
        args.previews.mkdir(parents=True, exist_ok=True)
    rows = inspect(args.drawings, args.previews)
    result = {"passed": bool(rows) and all(row["native_exists"] and row.get("pdf_inspection_passed") for row in rows),
              "scope": "PDF format, linework, title block and expected text. Manufacturing sign-off is pending.", "drawings": rows}
    (args.drawings / "pdf_validation.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PDFs with complete basic evidence: {sum(bool(row.get('pdf_inspection_passed')) for row in rows)}/{len(rows)}")
    for item in rows:
        if not item.get("pdf_inspection_passed"):
            print(item["drawing"], item.get("missing_notes", "PDF missing or incomplete"),
                  "title frame:", item.get("title_block_text_present"))


if __name__ == "__main__":
    main()
