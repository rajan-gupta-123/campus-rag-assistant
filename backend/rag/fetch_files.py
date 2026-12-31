from pathlib import Path
import re
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

_W_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_NS = {"w": _W_NAMESPACE}
_NUMBERED_HEADING_MAX_LENGTH = 80


def _read_text_file(file_path: Path) -> str:
    raw_bytes = file_path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _paragraph_text(paragraph: ElementTree.Element) -> str:
    return "".join(
        item.text or "" for item in paragraph.findall(".//w:t", _NS)
    ).strip()


def _format_paragraph(paragraph: ElementTree.Element) -> str | None:
    text = _paragraph_text(paragraph)
    if not text:
        return None

    style = paragraph.find("./w:pPr/w:pStyle", _NS)
    style_name = (
        style.get(f"{{{_W_NAMESPACE}}}val", "")
        if style is not None
        else ""
    )
    heading = re.fullmatch(r"Heading\s*([1-6])", style_name, re.IGNORECASE)
    if heading:
        return f"{'#' * int(heading.group(1))} {text}"
    if (
        len(text) <= _NUMBERED_HEADING_MAX_LENGTH
        and not text.endswith(".")
        and re.match(r"^\d+(?:\.\d+)*[.)]?\s+\S", text)
    ):
        return f"# {text}"
    return text


def _format_table(table: ElementTree.Element) -> str | None:
    rows: list[list[str]] = []
    for row in table.findall("./w:tr", _NS):
        cells: list[str] = []
        for cell in row.findall("./w:tc", _NS):
            parts = [
                re.sub(r"\s+", " ", _paragraph_text(p))
                for p in cell.findall(".//w:p", _NS)
            ]
            cell_text = " ".join(part for part in parts if part).replace("|", "\\|")
            cells.append(cell_text)
        if any(cells):
            rows.append(cells)

    if not rows:
        return None

    column_count = max(len(row) for row in rows)
    padded_rows = [row + [""] * (column_count - len(row)) for row in rows]
    lines = [f"| {' | '.join(padded_rows[0])} |"]
    if len(padded_rows) > 1:
        lines.append(f"| {' | '.join(['---'] * column_count)} |")
        for row in padded_rows[1:]:
            lines.append(f"| {' | '.join(row)} |")
    return "\n".join(lines)


def read_document(file_path: Path) -> str:
    if file_path.suffix.lower() != ".docx":
        return _read_text_file(file_path)

    with ZipFile(file_path) as document:
        content = document.read("word/document.xml")

    root = ElementTree.fromstring(content)
    body = root.find("./w:body", _NS)
    if body is None:
        return ""

    blocks: list[str] = []
    paragraph_tag = f"{{{_W_NAMESPACE}}}p"
    table_tag = f"{{{_W_NAMESPACE}}}tbl"

    for child in body:
        if child.tag == paragraph_tag:
            formatted = _format_paragraph(child)
        elif child.tag == table_tag:
            formatted = _format_table(child)
        else:
            continue
        if formatted:
            blocks.append(formatted)

    return "\n\n".join(blocks)


def fetch_files():

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    directory = Path(__file__).resolve().parents[2] / "docs"
    return directory
    

