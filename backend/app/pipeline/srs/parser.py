"""Conservative extraction with occurrence identities and source spans.

Supported: DOCX body paragraphs/tables and single-column text PDFs with ruled
tables. Unknown layouts produce warnings; independent prose is never silently
appended to a requirement, and statements left out on purpose are counted in notes.
"""
from collections import Counter
import hashlib
import re
from statistics import median
from ...core.config import get_settings

# "FR-1", "FR1.2" and module-scoped identifiers such as "REQ-AUTH-01" or "NFR-SEC-03".
REQ_ID = re.compile(r"\b(?:(?:NFR|FR|REQ|UC|BR|DR)(?:[-_][A-Z][A-Z0-9]{0,11}){1,2}[-_]|(?:NFR|FR|REQ|UC|BR|DR|R)[-_]?)\d+(?:\.\d+)*\b", re.I)
NORMATIVE = re.compile(r"\b(?:shall|must)\b", re.I)
# MoSCoW ratings ("Priority: High (Must)") rank a requirement; they do not state one.
PRIORITY = re.compile(r"\bpriority\s*[:=–-]\s*[^.;]*|\(\s*must(?:[- ]have)?\s*\)", re.I)
QUOTED = re.compile(r"“[^”]*”|\"[^\"]*\"")
BULLET = re.compile(r"^(?:[•●▪◦‣·\uf000-\uf0ff]\s*|[*–-]\s+|\(?[a-z0-9]{1,2}[.)]\s+)")
CITATION = re.compile(r"^\[\s*R?\d+\s*\]", re.I)
CAPTION = re.compile(r"^(?:figure|fig\.|table)\s*\d", re.I)
# Prose that explains or tests a requirement instead of stating one.
SUPPORTING = re.compile(r"^(?:acceptance(?: criteria| test)?|rationale|(?:illustrative )?example|notes?|verification|fit criterion)\s*[.:]", re.I)
INFORMATIVE_SECTION = re.compile(r"\b(?:references|bibliography|glossary|acronyms|abbreviations|definitions|revision history|"
    r"document history|contents|document conventions?|list of (?:figures|tables))\b|^appendix\b|^[A-Z]\.\d|"
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:illustrative )?examples?$", re.I)
QUALITY_SECTION = re.compile(r"\b(?:performance|safety|security|usability|reliability|availability|quality attributes?|"
    r"maintainability|portability|business rules?)\b", re.I)
MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"

ID_LABELS = {"id", "ids", "identifier", "requirement id", "requirement identifier", "req id", "reqid", "requirement no",
    "requirement number", "req no", "req number", "requirement code", "fr id", "nfr id", "fr no", "nfr no"}
# Later entries win when a table has several candidate columns.
STATEMENT_LABELS = ["details", "requirement", "requirements", "functional requirement", "functional requirements",
    "nonfunctional requirement", "nonfunctional requirements", "description", "requirement details", "requirement text",
    "statement", "requirement description", "requirement statement"]


def normalize_req_id(authored_id):
    if not authored_id:
        return None
    parts = re.findall(r"[A-Za-z]+|\d+(?:\.\d+)*", authored_id)
    if not parts:
        return authored_id.casefold()
    return "-".join(part.lstrip("0") or "0" if part[0].isdigit() else part.casefold() for part in parts)


def _extract_req_id(text):
    match = REQ_ID.match(text.lstrip(" \t["))
    return match.group().upper() if match and not CITATION.match(text) else None


def _starts_with_req_id(text):
    return _extract_req_id(text) is not None


def _is_section_heading(text):
    text = text.strip()
    match = re.match(r"^(?:\d{1,2}(?:\.\d{1,2})*\.?|[A-Z](?:\.\d{1,2})+\.?|appendix\s+[A-Z]\b[.:]?)\s+(\S.*)$", text, re.I)
    if not match or _has_shall(text):
        return False
    title = match[1]
    if re.match(rf"{MONTH}\b", title, re.I) or not (title[0].isupper() or title[0] in "\"“("):
        return False
    # Headings are short titles; numbered steps and wrapped sentences are not.
    return len(title.split()) <= 12 and not title.endswith((".", ",", ";"))


def _is_contents_entry(text):
    return bool(re.search(r"(?:\.{3,}|…|\||\t)\s*\d+(?:\s*[–-]\s*\d+)?$", text.strip()))


def _has_shall(text):
    # A quoted "shall" is being talked about, not required.
    return bool(NORMATIVE.search(PRIORITY.sub(" ", QUOTED.sub(" ", text))))


def classification(text, section):
    context = f"{section} {text}".lower()
    subtypes = {
        "performance": r"\b(performance|latency|throughput|response time|respond|concurrent|capacity)\b",
        "availability": r"\b(availability|uptime|(?:be|is|are|remain|stay|highly) available|recovery time)\b",
        "reliability": r"\b(reliability|fault tolerance|mean time between failures|mtbf)\b",
        "security": r"\b(security|encrypt|encryption|authorization|authentication|access control)\b",
        "usability": r"\b(usability|accessible|accessibility)\b",
        "portability": r"\b(portability|cross-platform|operating system compatibility)\b",
        "maintainability": r"\b(maintainability|compatibility)\b",
    }
    subtype = next((name for name, pattern in subtypes.items() if re.search(pattern, context)), None)
    authored = _extract_req_id(text) or ""
    explicit = authored.startswith("NFR") or bool(re.search(r"non[- ]?functional", section, re.I))
    kind = "non_functional" if explicit or subtype else "functional"
    reason = "NFR identifier or section" if explicit else f"{subtype} vocabulary" if subtype else "Normative behavior statement"
    return {"class": kind, "subtype": subtype, "classification_reason": reason,
        "classification_confidence": "high" if explicit else "medium"}


def _classify_requirement(text, section):
    return classification(text, section)["class"]


def _join(left, right):
    return left + right if re.search(r"\w-$", left) and right[:1].islower() else f"{left} {right}"


class Extractor:
    def __init__(self):
        self.sections, self.requirements, self.warnings = [], [], []
        self.section, self.current = "Unknown", None
        self.characters = self.skipped = 0
        self.informative = False
        self.pending = None  # An ID used as a title, waiting for its statement.
        self.list_open = False
        self.prose, self.unstructured = None, []

    def start_section(self, text):
        self.flush()
        self.section = text
        self.sections.append(text)
        self.current, self.list_open = None, False
        self.informative = bool(INFORMATIVE_SECTION.search(text))
        self.prose = {"section": text, "text": [], "source_ref": None, "source_spans": [],
            "first": len(self.requirements)}

    def flush(self):
        """Close an unanswered ID title, then record quality sections that state nothing testable."""
        if self.pending:
            pending, self.pending = self.pending, None
            self.add(" ".join([pending["text"], *pending["prose"]]), pending["source_ref"], pending["spans"], pending["id"])
        prose, self.prose = self.prose, None
        if (prose and prose["text"] and prose["first"] == len(self.requirements)
                and not INFORMATIVE_SECTION.search(prose["section"]) and QUALITY_SECTION.search(prose["section"])):
            self.unstructured.append({"section": prose["section"], "text": " ".join(prose["text"]),
                "source_ref": prose["source_ref"], "source_spans": prose["source_spans"]})

    def add(self, text, source_ref, spans, authored=None):
        identity = hashlib.sha256(f"{len(self.requirements)}:{source_ref}:{text}".encode()).hexdigest()[:16]
        authored = authored or _extract_req_id(text)
        classified = classification(text if _extract_req_id(text) or not authored else f"{authored} {text}", self.section)
        self.current = {"id": authored, "internal_id": f"req-{identity}",
            "text": text, "section": self.section, "source_ref": source_ref,
            "source_spans": list(spans), **classified}
        self.requirements.append(self.current)
        if len(self.requirements) > get_settings().MAX_REQUIREMENTS:
            raise ValueError("Document exceeds the supported requirement count")

    def extend(self, text, spans):
        self.current["text"] = _join(self.current["text"], text)
        self.current["source_spans"].extend(spans)
        subject = self.current["text"] if _extract_req_id(self.current["text"]) else f"{self.current['id'] or ''} {self.current['text']}"
        self.current.update(classification(subject, self.section))

    def count(self, text):
        self.characters += len(text)
        if self.characters > get_settings().MAX_DOCUMENT_CHARACTERS:
            raise ValueError("Document exceeds the supported text budget")

    def accept(self, text, source_ref, spans, *, heading=False, allow_wrap=False, listed=False):
        text = " ".join(text.split())
        spans = spans if isinstance(spans, list) else [spans]
        self.count(text)
        if not text:
            if not self.list_open:
                self.current = None
            return
        if _is_contents_entry(text) and not _has_shall(text) and not _starts_with_req_id(text):
            self.current = None
            return
        authored = _extract_req_id(text)
        if heading and authored and not _has_shall(text):
            self.start_section(text)
            self.pending = {"id": authored, "text": text, "source_ref": source_ref, "spans": spans, "prose": []}
            return
        if not (heading and authored) and (heading or _is_section_heading(text)):
            self.start_section(text)
            return
        normative = _has_shall(text)
        if CAPTION.match(text) and not normative:
            self.current = None
            return
        if self.list_open and self.current and not authored and (listed or BULLET.match(text)):
            self.extend(BULLET.sub("", text), spans)
            return
        self.list_open = False
        if self.informative and not authored or CITATION.match(text) or SUPPORTING.match(text):
            self.skipped += normative
            self.current = None
            return
        starts = bool(authored or normative)
        continuation = (allow_wrap and self.current and not authored
            and not re.search(r"[.!?;:]$", self.current["text"])
            and (text[0].islower() or re.match(r"^(and|or|to|using|within)\b", text, re.I)))
        if continuation and (not starts or re.match(r"^(and|or)\b", text, re.I)):
            self.extend(text, spans)
            return
        title = re.sub(r"^[\s:.\-–—\]]+", "", text.lstrip(" [")[len(authored):]) if authored else ""
        if authored and not normative and len(title.split()) <= 6 and not re.search(r"[.!?;]$", title):
            # "FR-1" or "FR-1: Login" on its own line labels the statement that follows it.
            self.flush_pending()
            self.current = None
            self.pending = {"id": authored, "text": text, "source_ref": source_ref, "spans": spans, "prose": []}
            return
        if starts:
            if self.pending and not authored:
                pending, self.pending = self.pending, None
                self.add(text, source_ref, pending["spans"] + spans, pending["id"])
            else:
                self.flush_pending()
                self.add(text, source_ref, spans)
            self.list_open = text.endswith(":")
            return
        self.current = None
        if self.pending:
            if len(self.pending["prose"]) < 3:
                self.pending["prose"].append(text)
                self.pending["spans"] = self.pending["spans"] + spans
        elif self.prose is not None:
            self.prose["text"].append(text)
            self.prose["source_ref"] = self.prose["source_ref"] or source_ref
            self.prose["source_spans"].extend(spans)

    def flush_pending(self):
        prose, self.prose = self.prose, None
        self.flush()
        self.prose = prose

    def row(self, text, source_ref, span, authored=None):
        """Table rows are independent records, including rows without an ID."""
        text = " ".join(text.split())
        self.count(text)
        self.current, self.list_open = None, False
        found = authored or _extract_req_id(text)
        if not text or not (found or _has_shall(text)):
            return
        if CITATION.match(text) or self.informative and not found:
            self.skipped += _has_shall(text)
            return
        self.flush_pending()
        self.add(text, source_ref, [span], found)

    def drop_references(self):
        """A traceability matrix repeats identifiers; only the original statement is a requirement."""
        def reference(item):
            bare = item["text"].strip(" []:.").upper() == (item["id"] or "").upper()
            return bare or bool(INFORMATIVE_SECTION.search(item["section"])) and not _has_shall(item["text"])

        stated = {item["id"].casefold() for item in self.requirements if item["id"] and not reference(item)}
        kept = [item for item in self.requirements if not item["id"] or item["id"].casefold() not in stated or not reference(item)]
        dropped, self.requirements = len(self.requirements) - len(kept), kept
        return dropped

    def result(self):
        self.flush()
        references = self.drop_references()
        if not self.requirements:
            self.warnings.append("No requirements found. Use shall/must statements or explicit requirement identifiers.")
        notes = []
        if self.skipped:
            notes.append(f"{self.skipped} shall/must statement{'s' if self.skipped > 1 else ''} in reference, glossary, appendix, "
                "example or acceptance text left out. Give a statement an ID if it is a requirement.")
        if references:
            notes.append(f"{references} repeated identifier{'s' if references > 1 else ''} in traceability or appendix tables "
                "treated as references to the original requirement.")
        return {"parser_version": "srs-4", "sections": self.sections,
            "requirements": self.requirements, "unstructured_sections": self.unstructured,
            "notes": notes, "warnings": list(dict.fromkeys(self.warnings))}


def _label(value):
    label = re.sub(r"non[-\s]+functional", "nonfunctional", value.lower())
    label = re.sub(r"[_\-\s]+", " ", label)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", label)).strip()


def _table_columns(cells):
    """Return (id column, statement column) positions in a possible header row."""
    labels = [(position, _label(value)) for position, value in cells]
    identifier = next((position for position, label in labels if label in ID_LABELS), None)
    ranked = [(STATEMENT_LABELS.index(label), position) for position, label in labels if label in STATEMENT_LABELS]
    return identifier, max(ranked)[1] if ranked else None


def _authored_cell(value):
    """An ID column is authoritative, so project-specific schemes such as LOGIN-01 are kept."""
    value = value.strip().strip("[]").strip()
    if REQ_ID.fullmatch(value):
        return value.upper()
    return value if re.fullmatch(r"[A-Za-z][A-Za-z]*(?:[-_. ]?[A-Za-z0-9]+)*[-_. ]?\d+(?:\.\d+)*", value) and len(value) <= 32 else None


def _read_table(out, rows, reference, columns=None):
    """Read [(row number, [(column, text)], span)] and return the columns for a continued table."""
    out.current = None
    if not rows:
        return columns
    header = _table_columns(rows[0][1])
    # Specification cards list one field per row: "Requirement ID | FR-1".
    fields = {}
    if all(len([value for _, value in cells if value]) <= 2 for _, cells, _ in rows):
        for number, cells, span in rows:
            values = [value for _, value in cells if value]
            if len(values) == 2:
                fields.setdefault(_label(values[0]), (values[1], number, span))
    card_id = next((fields[label] for label in fields if label in ID_LABELS), None)
    card_text = next((fields[label] for label in reversed(STATEMENT_LABELS) if label in fields), None)
    if card_id and card_text and _authored_cell(card_id[0]):
        out.row(f"{_authored_cell(card_id[0])} {card_text[0]}", reference(card_text[1]), card_text[2], _authored_cell(card_id[0]))
        return None
    if header[1] is not None:
        columns, rows = header, rows[1:]
    identifier, statement = columns or (None, None)
    for number, cells, span in rows:
        values = dict(cells)
        if statement is None:
            text = " ".join(value for _, value in cells if value)
            before = len(out.requirements)
            out.row(text, reference(number), {**span, "columns": [column + 1 for column, _ in cells]} if span["kind"] == "table" else span)
            if len(cells) > 2 and len(out.requirements) > before:
                out.warnings.append(f"{reference(None)} has no recognized statement column; review its extracted rows.")
            continue
        selected = [column for column in (identifier, statement) if column in values]
        if span["kind"] == "table":
            span = {**span, "columns": [column + 1 for column in selected]}
        raw = values.get(identifier, "") if identifier is not None else ""
        authored = _authored_cell(raw)
        body = values.get(statement, "")
        if not body and not authored:
            continue
        if span["kind"] == "pdf" and number == 1 and header[1] is None and identifier is not None and not raw and out.requirements:
            # A row split by a page break keeps its ID on the previous page.
            out.current = out.requirements[-1]
            out.extend(" ".join(body.split()), [span])
            continue
        out.row(f"{authored} {body}" if authored and not _starts_with_req_id(body) else body, reference(number), span, authored)
    out.current = None
    return columns


def _docx_blocks(parent):
    for block in parent:
        if block.tag.endswith("}sdt"):  # Cover pages and content controls wrap ordinary blocks.
            for content in block:
                if content.tag.endswith("}sdtContent"):
                    yield from _docx_blocks(content)
        else:
            yield block


def extract_from_docx(file_path):
    from docx import Document
    from docx.text.paragraph import Paragraph
    from docx.table import Table
    document, out = Document(file_path), Extractor()
    paragraph_number = table_number = 0
    for block in _docx_blocks(document.element.body):
        if block.tag.endswith("}p"):
            paragraph_number += 1
            paragraph = Paragraph(block, document)
            style = paragraph.style.name.lower() if paragraph.style else ""
            if style.startswith(("toc ", "caption")):
                continue
            listed = style.startswith("list") or bool(block.xpath("./w:pPr/w:numPr"))
            # Soft line breaks sometimes separate several authored requirements.
            parts = []
            for line in paragraph.text.split("\n"):
                if parts and not _starts_with_req_id(line):
                    parts[-1] += "\n" + line
                else:
                    parts.append(line)
            for part in parts:
                out.accept(part, f"Paragraph {paragraph_number}",
                    {"kind": "paragraph", "paragraph": paragraph_number},
                    heading=style.startswith("heading") or style == "title", allow_wrap=True, listed=listed)
        elif block.tag.endswith("}tbl"):
            table_number += 1
            rows = []
            for row_number, row in enumerate(Table(block, document).rows, 1):
                cells, seen = [], set()
                for column, cell in enumerate(row.cells):
                    if cell._tc not in seen:
                        cells.append((column, cell.text.strip()))
                        seen.add(cell._tc)
                rows.append((row_number, cells, {"kind": "table", "table": table_number, "row": row_number}))
            _read_table(out, rows, lambda number, table=table_number: f"Table {table}" + (f", Row {number}" if number else ""))
    return out.result()


def _pdf_table_rows(table):
    """Cells as (left, right, text); ruled PDFs often split one column into several cells."""
    rows = []
    for row, texts in zip(table.rows, table.extract()):
        rows.append([(box[0], box[2], (text or "").strip()) for box, text in zip(row.cells, texts) if box])
    return rows


def _align(rows, layout):
    """Assign cells to the header's columns by horizontal position."""
    aligned = []
    for cells in rows:
        values = {}
        for left, right, text in cells:
            if text:
                column = max(range(len(layout)), key=lambda index: min(right, layout[index][1]) - max(left, layout[index][0]))
                values[column] = f"{values[column]} {text}" if column in values else text
        aligned.append(sorted(values.items()))
    return aligned


def _pdf_edge(line):
    """Page furniture repeats apart from its page number."""
    return re.sub(r"[\W#]+$", "", re.sub(r"\d+", "#", line.strip()))


def extract_from_pdf(file_path):
    import pdfplumber
    out = Extractor()
    with pdfplumber.open(file_path) as pdf:
        if len(pdf.pages) > get_settings().MAX_DOCUMENT_PAGES:
            raise ValueError("PDF exceeds the supported page count")
        pages, sizes = [], Counter()
        for page in pdf.pages:
            lines = page.extract_text_lines(return_chars=True)
            for line in lines:
                characters = line.pop("chars")
                line["size"] = round(median(char["size"] for char in characters), 1)
                sizes[line["size"]] += len(characters)
            tables = []
            for table in page.find_tables():
                rows = _pdf_table_rows(table)
                if len(rows) > 1 and max(len([cell for cell in row if cell[2]]) for row in rows) > 1:
                    tables.append((table.bbox, rows))
            words = page.extract_words()
            rows = {}
            for word in words:
                if not any(box[1] <= (word["top"] + word["bottom"]) / 2 <= box[3] for box, _ in tables):
                    rows.setdefault(round(word["top"] / 4), []).append(word)
            wide_gaps = 0
            for row in rows.values():
                ordered = sorted(row, key=lambda word: word["x0"])
                if any(right["x0"] - left["x1"] > page.width * .15 for left, right in zip(ordered, ordered[1:])):
                    wide_gaps += 1
            pages.append((page.width, lines, tables, wide_gaps))
            page.close()  # Release parsed characters; long documents share one memory budget.
        body = sizes.most_common(1)[0][0] if sizes else 0
        edges = Counter(edge for _, lines, _, _ in pages if lines for edge in {_pdf_edge(lines[0]["text"]), _pdf_edge(lines[-1]["text"])})
        continued = None  # (columns, layout) of a table that may run onto the next page.
        for page_number, (width, lines, tables, wide_gaps) in enumerate(pages, 1):
            if not lines:
                out.warnings.append(f"Page {page_number} has no readable text; image-only content needs OCR.")
                continue
            if wide_gaps >= 4:
                out.warnings.append(f"Page {page_number} may contain columns or a table; verify reading order before relying on this analysis.")
            flow = []
            for line_number, line in enumerate(lines, 1):
                text = line["text"].strip()
                if line_number in {1, len(lines)}:
                    if re.fullmatch(r"(?:page\s+)?\d+(?:\s+of\s+\d+)?", text, re.I):
                        continue
                    if (edges[_pdf_edge(text)] > len(pages) / 2 and len(pages) > 1
                            and not _starts_with_req_id(text) and not NORMATIVE.search(text)):
                        continue
                middle = (line["top"] + line["bottom"]) / 2
                if not any(box[1] <= middle <= box[3] and line["x1"] > box[0] and line["x0"] < box[2] for box, _ in tables):
                    flow.append((line["top"], line_number, line, None))
            for table_number, (box, rows) in enumerate(tables, 1):
                flow.append((box[1], 0, box, (table_number, rows)))
            flow.sort(key=lambda item: item[0])
            edge = max([width * .8, *(line["x1"] for _, _, line, table in flow if table is None)])
            paragraph = None

            def emit():
                if paragraph:
                    out.accept(paragraph["text"], paragraph["ref"], paragraph["spans"], heading=paragraph["heading"], allow_wrap=True)

            for position, (_, line_number, item, table) in enumerate(flow):
                if table:
                    emit(); paragraph = None
                    table_number, rows = table
                    named = [cell for cell in rows[0] if cell[2]]
                    columns = None
                    if continued and position == 0 and _table_columns([(i, cell[2]) for i, cell in enumerate(named)])[1] is None:
                        columns, layout = continued
                    else:
                        widest = max(rows, key=lambda row: len([cell for cell in row if cell[2]]))
                        layout = named if len(named) > 1 else [cell for cell in widest if cell[2]]
                    # A column runs to the start of the next one, whatever its cell borders say.
                    spans = [(left, layout[i + 1][0] if i + 1 < len(layout) else 10 ** 6) for i, (left, *_) in enumerate(layout)]
                    span = {"kind": "pdf", "page": page_number, "table": table_number}
                    records = [(number, cells, {**span, "row": number}) for number, cells in enumerate(_align(rows, spans), 1)]
                    prefix = f"Page {page_number}, Table {table_number}"
                    columns = _read_table(out, records, lambda number: prefix + (f", Row {number}" if number else ""), columns)
                    continued = (columns, layout) if columns else None
                    continue
                continued = None
                text, span = item["text"].strip(), {"kind": "pdf", "page": page_number, "line": line_number}
                large = item["size"] > body * 1.1 and len(text.split()) <= 12 and not CAPTION.match(text) and not text.endswith(".")
                if paragraph and not paragraph["heading"] and not large:
                    previous = paragraph["line"]
                    height = previous["bottom"] - previous["top"]
                    # The writer wrapped here only if the next word could not have fitted.
                    first_word = (item["x1"] - item["x0"]) * len(text.split()[0]) / len(text)
                    wrapped = previous["x1"] + first_word > edge and item["top"] - previous["bottom"] < height * 1.2
                    unfinished = not re.search(r"[.!?:;]$", paragraph["text"])
                    remainder = text[len(_extract_req_id(text) or ""):].strip()
                    same = wrapped and not BULLET.match(text) and not SUPPORTING.match(text) and (
                        unfinished and remainder[:1].islower() if _starts_with_req_id(text)
                        else unfinished or not _is_section_heading(text))
                    # Text indented under an identifier belongs to it, however early the line broke.
                    hanging = (_starts_with_req_id(paragraph["text"]) and unfinished and item["x0"] > paragraph["left"] + 10
                        and item["top"] - previous["bottom"] < height * 1.2 and not _starts_with_req_id(text)
                        and not BULLET.match(text) and not SUPPORTING.match(text))
                    if hanging or same and not (_is_section_heading(paragraph["text"]) and text[0].isupper()):
                        paragraph["text"] = _join(paragraph["text"], text)
                        paragraph["spans"].append(span)
                        paragraph["line"] = item
                        continue
                emit()
                paragraph = {"text": text, "ref": f"Page {page_number}, Line {line_number}", "spans": [span], "heading": large, "line": item, "left": item["x0"]}
            emit()
    return out.result()


def parse_srs(file_path, file_format):
    if file_format == "pdf":
        return extract_from_pdf(file_path)
    if file_format == "docx":
        return extract_from_docx(file_path)
    raise ValueError("Unsupported SRS format")
