"""Word 템플릿의 {{필드}} 자리에 값을 채워 .docx 바이트를 만든다.

Word는 플레이스홀더를 여러 run으로 쪼개는 경우가 있어,
문단 전체 텍스트를 합친 뒤 치환한다.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from report_ai import REPORT_FIELDS

XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def _iter_paragraphs(document: Document):
    for element in document.element.iter(qn("w:p")):
        yield Paragraph(element, document)


def _write_run_text(run, text: str) -> None:
    row = run._element
    for child in list(row):
        if child.tag in (qn("w:t"), qn("w:br"), qn("w:cr"), qn("w:tab")):
            row.remove(child)

    lines = text.split("\n") if text else [""]
    for index, line in enumerate(lines):
        if index:
            row.append(OxmlElement("w:br"))
        node = OxmlElement("w:t")
        node.set(XML_SPACE, "preserve")
        node.text = line
        row.append(node)


def _set_paragraph_text(paragraph: Paragraph, text: str) -> None:
    runs = paragraph.runs
    if not runs:
        _write_run_text(paragraph.add_run(), text)
        return

    _write_run_text(runs[0], text)
    for run in runs[1:]:
        element = run._element
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)


def _replace_in_paragraph(paragraph: Paragraph, mapping: dict[str, str]) -> None:
    if not paragraph.runs:
        return
    original = "".join(run.text or "" for run in paragraph.runs)
    if "{{" not in original:
        return

    updated = original
    for placeholder, value in mapping.items():
        updated = updated.replace(placeholder, value)
    if updated == original:
        return
    _set_paragraph_text(paragraph, updated)


def fill_template(template_path: str | Path, values: dict[str, str]) -> bytes:
    path = Path(template_path)
    if not path.exists():
        raise FileNotFoundError(f"템플릿 파일을 찾을 수 없습니다: {path}")

    mapping = {f"{{{{{field}}}}}": (values.get(field) or "").strip("\r") for field in REPORT_FIELDS}

    document = Document(str(path))
    for paragraph in _iter_paragraphs(document):
        _replace_in_paragraph(paragraph, mapping)

    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
