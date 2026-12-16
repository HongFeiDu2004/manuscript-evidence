"""Package manually verified evidence without scanning unrelated files."""
import argparse
import csv
import json
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

FIELDS = "id title authors year journal doi url citations access pdf".split()


def cell(value):
    value = str(value or "").strip()
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


def bundle(root, dest):
    root = root.resolve()
    files = [root / name for name in ("evidence.md", "search.md")]
    rows = json.loads((root / "papers.json").read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list):
        raise ValueError("papers.json must be an array")
    seen = set()
    missing = []
    for row in rows:
        key = row["id"]
        doi = (row.get("doi") or "").strip().lower()
        if not re.fullmatch(r"R[0-9]{3,}", key) or key in seen:
            raise ValueError(f"Invalid or duplicate ID {key}")
        if doi and (not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or doi in seen):
            raise ValueError(f"Invalid or duplicate DOI for {key}")
        if not row["title"].strip() or not row["access"].strip():
            raise ValueError(f"Missing title or access for {key}")
        seen.update((key, doi))
        row["doi"] = doi
        pdf = root / "pdf" / (key + ".pdf")
        row["pdf"] = ""
        if pdf.is_file():
            with pdf.open("rb") as stream:
                header = stream.read(5)
                stream.seek(max(0, pdf.stat().st_size - 2048))
                valid = header == b"%PDF-" and b"%%EOF" in stream.read()
            if valid:
                row["pdf"] = pdf.relative_to(root).as_posix()
                files.append(pdf)
            else:
                row["access"] = "PDF 格式检查失败"
        if not row["pdf"]:
            missing.append(row)
    for name, records in (("papers.csv", rows), ("missing.csv", missing)):
        path = root / name
        with path.open("w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(FIELDS)
            writer.writerows([cell(r.get(k)) for k in FIELDS] for r in records)
        files.append(path)
    path = root / "doi.txt"
    path.write_text("".join(r["doi"] + "\n" for r in missing if r["doi"]), encoding="utf-8")
    files.append(path)
    for f in files:
        if not f.is_file() or f.resolve() != f:
            raise ValueError(f"Missing file or linked path {f}")
    with ZipFile(dest, "x", ZIP_DEFLATED) as archive:
        for f in files:
            archive.write(f, f.relative_to(root).as_posix())
    with ZipFile(dest) as archive:
        if archive.testzip():
            raise ValueError("ZIP verification failed")
    print(f"papers={len(rows)} pdf={len(rows)-len(missing)} missing={len(missing)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    bundle(args.root, args.dest)
