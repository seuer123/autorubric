"""Build the fixed-title Word report from the reviewed repository source.

Use the bundled document runtime. Rendering is a separate QA step.
"""
import argparse
import re
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


def link(paragraph, text, url):
    rel = paragraph.part.relate_to(
        url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True
    )
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rel)
    r = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "205C7A")
    props.append(color)
    r.append(props)
    t = OxmlElement("w:t")
    t.text = text
    r.append(t)
    h.append(r)
    paragraph._p.append(h)


def add_text(paragraph, text):
    for chunk in re.split(r"(https?://\S+)", text):
        if chunk.startswith(("http://", "https://")):
            link(paragraph, chunk, chunk)
        else:
            paragraph.add_run(chunk)


def build(source, destination):
    document = Document()
    section = document.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(.72)
    section.bottom_margin = Inches(.72)
    section.left_margin = Inches(.8)
    section.right_margin = Inches(.8)
    for border in list(document.styles.element.iter(qn("w:pBdr"))):
        border.getparent().remove(border)
    for fonts in document.styles.element.iter(qn("w:rFonts")):
        for attribute in list(fonts.attrib):
            if attribute.endswith("Theme"):
                del fonts.attrib[attribute]
    for name in ("Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3"):
        style = document.styles[name]
        style.font.name = "Arial"
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Songti SC")
        style.paragraph_format.widow_control = True
    normal = document.styles["Normal"]
    normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = Pt(17)
    normal.paragraph_format.space_after = Pt(7)
    title = document.styles["Title"]
    title.font.size = Pt(20)
    title.font.bold = True
    title.paragraph_format.line_spacing = Pt(27)
    title.paragraph_format.space_after = Pt(17)
    for name, size in (("Heading 1", 16), ("Heading 2", 12)):
        style = document.styles[name]
        style.font.size = Pt(size)
        style.font.bold = True
        style.paragraph_format.line_spacing = Pt(size + 6)
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(8)
        style.paragraph_format.keep_with_next = True
    next_page = False
    for line in source.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        if line == "<!-- page -->":
            next_page = True
        elif line.startswith("# "):
            document.add_paragraph(line[2:], "Title")
        elif line.startswith("## "):
            p = document.add_paragraph(line[3:], "Heading 1")
            if next_page:
                p.paragraph_format.page_break_before = True
                next_page = False
        elif line.startswith("### "):
            document.add_paragraph(line[4:], "Heading 2")
        else:
            p = document.add_paragraph()
            add_text(p, line)
    document.core_properties.title = "基于执行轨迹的智能体评测准则生成方法设计与实现"
    document.core_properties.subject = "实验复盘与后续研究方案"
    document.core_properties.author = ""
    document.core_properties.last_modified_by = ""
    destination.parent.mkdir(parents=True, exist_ok=True)
    document.save(destination)
    print(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(Path(__file__).resolve().parents[1] / "docs/revised_plan_20261103.md", args.output)
