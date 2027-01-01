#!/usr/bin/env python3
"""Can the software that employers use to sort applications (ATS) read this CV?

    python3 _system/scripts/ats_check.py "<cv.md>" [...]      check the text, and the Word and PDF files beside it

Of a letter, only the Word and PDF files are checked.

What it looks for comes from the reasons Greenhouse gives for a CV it can't read
(support.greenhouse.io/hc/en-us/articles/200989175) and from careers offices' advice: plain section headings, a
start and an end with a year for every job, short forms explained once, contact details in the body, and nothing
in tables, columns, text boxes, headers, footers or pictures. What the owner's CV must show, and the headings and
short forms that are normal in their line of work, are in _system/settings.yaml under cv and contact.
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True                  # no __pycache__ in a folder that may be synced
import notes  # noqa: E402
import programs  # noqa: E402

HEADINGS = {
    "summary", "professional summary", "profile", "professional profile", "personal profile", "career summary", "objective",
    "skills", "key skills", "core skills", "technical skills", "professional skills", "skills and tools", "languages",
    "experience", "work experience", "professional experience", "employment history", "career history", "relevant experience",
    "other experience", "additional experience", "earlier experience", "volunteer experience", "volunteering", "military experience",
    "research experience", "teaching experience", "clinical experience", "leadership experience", "project experience", "projects",
    "selected projects", "education", "education and training", "training", "certifications", "certificates", "licences", "licenses",
    "certifications and training", "licences and certifications", "licenses and certifications", "professional development",
    "professional memberships", "memberships", "publications", "selected publications", "reports", "presentations", "patents",
    "awards", "awards and honours", "awards and honors", "honours", "honors", "grants", "research interests", "interests",
    "languages and interests", "additional information",
}
SECTIONS = {  # name in the settings: what one of the headings must look like
    "experience": r"experience$|^(employment|career) history$", "education": r"^education\b", "skills": r"\bskills\b",
}
MONTH = (r"(?:January|February|March|April|May|June|July|August|September|October|November|December"
         r"|(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.?)")
POINT = rf"(?:{MONTH} )?(?:19|20)\d\d"
JOB_LINE = re.compile(rf"^(?P<org>[^|]{{3,}}) \| {POINT} [–-] (?:{POINT}|[Pp]resent)$")
HALF_RANGE = re.compile(rf"\b{MONTH} (?:–|-|to) {MONTH} (?:19|20)\d\d")
CONTACT = {"email": r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "phone": r"\+?\(?\d[\d ()./-]{6,}\d", "linkedin": r"linkedin\.com/", "website": r"\b(?!linkedin\.)[\w-]+\.[a-z]{2,}(?:/\S*)?"}
# Short forms any reader knows, so nobody needs to explain them.
KNOWN = set("""A4 AI AM API ASAP AWS BA BBC BSC CAD CD CEO CFO CNN COO CSS CSV CTO CV DIY DNA DVD EU FAQ GB GCSE GDP GIS GMT GPA GPS HR HTML HTTP HTTPS
    ID IELTS IOS IP IT JSON LLC LLP LTD MA MBA MP3 MPH MSC NASA NATO NGO NHS OK OS PA PC PDF PE PHD PHP PIN PLC PM POS PR PTA QA QR R RAM SAP SEO SIM SMS SQL
    TV TOEFL UAE UI UK UN UNESCO UNICEF URL US USA USB UTC UX VAT VIP VPN WHO WIFI XML YMCA
    GBP USD EUR CAD AUD NZD CHF JPY SEK NOK DKK
    AL AK AZ AR CA CO CT DC DE FL GA HI IA IL IN KS KY LA MD ME MI MN MO MS MT NC ND NE NH NJ NM NV NY OH OR RI SC SD TN TX UT VA VT WA WI WV WY
    AB BC MB NB NL NS NT NU ON PEI QC SK YT ACT NSW QLD TAS VIC""".split())
ODD = re.compile("[\ue000-\uf8ff\ufb00-\ufb06\u00ad\u200b\ufffd]")


# ---------------------------------------------------------------- the text

def _unexplained(body: str, known: set[str]) -> list[str]:
    """Short forms in capitals that never stand in brackets after, or before, their long form."""
    plain = re.sub(r"https?://\S+|\S+@\S+|\b[\w.-]+\.(?:com|org|net|io|co|gov|edu|example)\S*", " ", body)
    plain = re.sub(r"^# .*$", " ", plain, flags=re.M)                       # letters after the name need no explaining
    plain = re.sub(r"^#{2,6} .*$", lambda m: m.group(0) if not m.group(0).isupper() else " ", plain, flags=re.M)
    found: dict[str, None] = {}
    for m in re.finditer(r"(?<![\w&/-])([A-Z][A-Z&]*[A-Z]|[A-Z]{2,}[a-z]?[A-Z]+)s?(?![\w&])", plain):
        found.setdefault(m.group(1), None)
    return [s for s in found if s not in known and len(s) <= 7 and not re.search(rf"\({re.escape(s)}s?\)|\b{re.escape(s)} \([^)]{{4,}}\)", plain)]


def check_markdown(text: str, settings: dict | None = None) -> list[str]:
    settings = settings or notes.load_settings(Path("/nowhere"))
    body, found = re.sub(r"\A---\r?\n.*?\r?\n---\r?\n", "", text, flags=re.S), []
    lines = [l.rstrip() for l in body.splitlines()]
    name, wanted = next((l[2:].strip() for l in lines if l.startswith("# ")), ""), settings["name-on-cv"]
    if wanted and name != wanted:
        found.append(f"the first line should be the name alone, {wanted!r}, not {name!r}")
    elif not wanted and not re.fullmatch(r"[^\d,|@:]{2,50}", name):
        found.append(f"the first line should be the name alone, not {name!r}")
    first = next((i for i, l in enumerate(lines) if l.startswith("## ")), len(lines))
    top = "\n".join(l for l in lines[:first] if not l.startswith("# "))
    for what in settings["contact"]:
        if not re.search(CONTACT[str(what).lower()], top, re.I):
            found.append(f"no {what} above the first heading")
    heads = [l[3:].strip() for l in lines if l.startswith("## ")]
    fine = HEADINGS | {str(h).lower() for h in settings["cv"]["headings"]}
    found += [f"heading software may not know: {h}. Use a plain one, or add it to headings in the settings" for h in heads if h.lower() not in fine]
    for need in settings["cv"]["sections"]:
        if not any(re.search(SECTIONS.get(str(need).lower(), re.escape(str(need))), h, re.I) for h in heads):
            found.append(f"no {need} heading")
    section = ""
    for i, line in enumerate(lines):
        if line.startswith("## "):
            section = line[3:].lower()
        elif line.startswith("### ") and re.search(SECTIONS["experience"], section):
            after = next((l for l in lines[i + 1:] if l), "")
            if not JOB_LINE.match(after):
                found.append(f"job needs 'Employer, place | Month YYYY – Month YYYY' on the line under it: {line[4:]} -> {after[:80]}")
    found += [f"date range with only one year: {m.group(0)}" for m in HALF_RANGE.finditer(body)]
    known = KNOWN | {str(a) for a in settings["cv"]["abbreviations"]}
    found += [f"short form never explained: {s}. Write it out once with {s} in brackets, or add it to abbreviations in the settings" for s in _unexplained(body, known)]
    return found


# ---------------------------------------------------------------- the Word and PDF files

def _words(text: str) -> list[str]:
    return re.findall(r"[\w@.+]{2,}", re.sub(r"-\s*\n\s*", "-", text).replace("-", " "))


def check_word(path: Path) -> list[str]:
    import docx
    doc, found = docx.Document(str(path)), []
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
        parts = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n in ("word/numbering.xml", "word/styles.xml"))
    if doc.tables:
        found.append(f"{len(doc.tables)} table(s)")
    for what, tag in (("picture", "<w:drawing"), ("text box", "txbxContent")):
        if tag in xml:
            found.append(what)
    if re.search(r'<w:cols[^>]*w:num="[2-9]', xml):
        found.append("columns")
    if any(p.text.strip() for s in doc.sections for part in (s.header, s.footer, s.first_page_header, s.first_page_footer) for p in part.paragraphs):
        found.append("text in the header or footer")
    numbered = any(p._p.pPr is not None and p._p.pPr.numPr is not None for p in doc.paragraphs)
    if numbered and ODD.search("".join(re.findall(r'<w:lvlText w:val="([^"]*)"', parts))):
        found.append("bullet symbol that comes out as an unreadable character")
    if "w:smallCaps/" in parts:
        found.append("small capitals, which come out as ALL CAPITALS")
    if not (doc.core_properties.title and doc.core_properties.author):
        found.append("file details have no title or author")
    return found


def check_pdf(path: Path, word: Path | None = None) -> list[str]:
    text, found = programs.run("pdftotext", "-enc", "UTF-8", "-raw", path, "-"), []
    if len(text.split()) < 50:
        return ["hardly any readable text"]
    if odd := {hex(ord(c)) for c in ODD.findall(text)}:
        found.append(f"unreadable characters: {', '.join(sorted(odd))}")
    if path.stat().st_size > 2_500_000:
        found.append("larger than 2.5 MB")
    if word is not None:
        import docx
        a, b = _words("\n".join(p.text for p in docx.Document(str(word)).paragraphs)), _words(text)
        if a != b:
            first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            found.append(f"the PDF reads differently from the Word file near: {' '.join(b[max(0, first - 3): first + 5])}")
    return found


def check(md: Path, settings: dict | None = None) -> list[str]:
    md = Path(md)
    letter = notes.read_note(md)[0].get("type") in ("letter", "text")
    found = [] if letter else check_markdown(md.read_text(encoding="utf-8"), settings or notes.load_settings())
    word, pdf = md.with_suffix(".docx"), md.with_suffix(".pdf")
    if word.is_file():
        found += [f"Word: {p}" for p in check_word(word)]
    if pdf.is_file():
        try:
            found += [f"PDF: {p}" for p in check_pdf(pdf, word if word.is_file() else None)]
        except (programs.Missing, programs.Failed) as error:
            found.append(f"PDF not checked: {error}")
    return found


def main(argv: list[str]) -> int:
    notes.console()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    bad = False
    for name in argv:
        if not Path(name).is_file():
            print(f"STOPPED: no such file: {name}")
            return 1
        problems = check(Path(name))
        bad = bad or bool(problems)
        print(f"{Path(name).stem}: " + ("ATS OK" if not problems else f"{len(problems)} to fix"))
        for p in problems:
            print("   -", p)
    return int(bad)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
