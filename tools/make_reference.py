#!/usr/bin/env python3
"""Make the Word file whose styles every CV and letter takes: assets/vault/_system/templates/CV reference.docx.

    python3 tools/make_reference.py

Starts from pandoc's own reference file, so nobody's document is behind it, and sets fonts, sizes and spacing.
For maintainers: the result is in the repository, so using the skill never needs this script.
"""
import subprocess
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt, RGBColor

OUT = Path(__file__).resolve().parents[1] / "skills/cv-vault/assets/vault/_system/templates/CV reference.docx"
DARK, BLACK, GREY = RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0, 0, 0), RGBColor(0x40, 0x40, 0x40)
STYLES = {  # name: size, bold, colour, space before, space after, keep with next
    "Normal": (10.5, False, BLACK, 0, 0, False), "Body Text": (10.5, False, BLACK, 0, 4, False),
    "First Paragraph": (10.5, False, BLACK, 0, 4, False), "Compact": (10.5, False, BLACK, 0, 2, False),
    "Title": (24, True, DARK, 0, 2, True), "Heading 1": (24, True, DARK, 0, 2, True),
    "Heading 2": (13, True, DARK, 9, 4, True), "Heading 3": (11, True, BLACK, 6, 1, True),
    "Heading 4": (10.5, True, GREY, 3, 1, True),
}


def rule_under(style):
    """A thin line under the section headings."""
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "9FB3C8")):
        bottom.set(qn(key), value)
    borders.append(bottom)
    properties = style.element.get_or_add_pPr()
    for old in properties.findall(qn("w:pBdr")):
        properties.remove(old)
    place = next((e for e in properties if e.tag in {qn(t) for t in ("w:shd", "w:tabs", "w:spacing", "w:ind", "w:contextualSpacing", "w:jc", "w:outlineLvl")}), None)
    place.addprevious(borders) if place is not None else properties.append(borders)


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["pandoc", "-o", str(OUT), "--print-default-data-file", "reference.docx"], check=True)
    document = docx.Document(str(OUT))
    for section in document.sections:
        section.page_width, section.page_height = Mm(210), Mm(297)
        section.left_margin = section.right_margin = Cm(1.9)
        section.top_margin = section.bottom_margin = Cm(1.6)
    for style in document.styles:                       # Word's own spelling, which newer pandoc versions use too
        if style.element.name_val.startswith("Heading "):
            style.element.name_val = style.element.name_val.lower()
    for name, (size, bold, colour, before, after, keep) in STYLES.items():
        style = document.styles[name]
        font, layout = style.font, style.paragraph_format
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for key in list(fonts.attrib):
            del fonts.attrib[key]
        for key in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            fonts.set(qn(key), "Calibri")
        font.size, font.bold, font.italic, font.color.rgb = Pt(size), bold, False, colour
        font.all_caps = font.small_caps = None
        layout.space_before, layout.space_after, layout.line_spacing = Pt(before), Pt(after), 1.0
        layout.keep_with_next, layout.alignment = keep, WD_ALIGN_PARAGRAPH.LEFT
    rule_under(document.styles["Heading 2"])
    document.core_properties.title, document.core_properties.author = "CV reference", "cv-vault"
    document.save(str(OUT))
    print(f"{OUT.name}: {OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
