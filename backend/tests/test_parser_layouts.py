"""Layouts taken from real course specifications, including this project's own SRS."""
from pathlib import Path

import pytest
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from app.pipeline.checks.srs_checks import run_all_srs_checks
from app.pipeline.checks.traceability_checks import build_trace_links, check_traceability, explicit_id_match
from app.pipeline.checks.uml_checks import run_all_uml_checks
from app.pipeline.srs.parser import parse_srs
from app.pipeline.uml.parser import parse_plantuml
from tests.pdf_fixture import table_pdf, text_pdf

DIAGRAMS = Path(__file__).resolve().parents[2] / "docs" / "diagrams"
HEADER = [["REQ_ID"], ["Feature"], ["Requirement"], ["Automated tests"], ["Status"]]
WIDTHS = [50, 80, 200, 130, 60]


def docx(tmp_path, build):
    document = Document(); build(document)
    path = tmp_path / "source.docx"; document.save(path)
    return parse_srs(str(path), "docx")


def pdf(tmp_path, content):
    path = tmp_path / "source.pdf"; path.write_bytes(content)
    return parse_srs(str(path), "pdf")


def add_table(document, rows):
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    for row, values in zip(table.rows, rows):
        for cell, value in zip(row.cells, values):
            cell.text = value


def test_pdf_table_reads_statement_column_only(tmp_path):
    parsed = pdf(tmp_path, table_pdf([
        (["4 System features"], [HEADER,
            [["FR-1"], ["Account", "access"], ["The service shall restrict project", "reports to the owner."], ["test_private", "test_owner"], ["Verified"]],
            [["FR-2"], ["Intake"], ["Each revision accepts one SRS."], ["test_upload"], ["Partial"]]]),
        (["Running text"], [HEADER, [["FR-3"], ["Review"], ["Applying a rewrite shall require", "confirmation and shall affect a draft."], ["spec.ts"], ["Verified"]]]),
    ], WIDTHS))
    assert [(r["id"], r["text"]) for r in parsed["requirements"]] == [
        ("FR-1", "FR-1 The service shall restrict project reports to the owner."),
        ("FR-2", "FR-2 Each revision accepts one SRS."),
        ("FR-3", "FR-3 Applying a rewrite shall require confirmation and shall affect a draft.")]
    assert parsed["warnings"] == []  # A warning would withhold the grade.
    assert parsed["requirements"][0]["source_ref"] == "Page 1, Table 1, Row 2"
    assert parsed["requirements"][0]["section"] == "4 System features"


def test_pdf_table_continues_without_a_repeated_header(tmp_path):
    parsed = pdf(tmp_path, table_pdf([
        ([], [HEADER, [["FR-1"], ["A"], ["The system shall save a record", "and keep"], ["t1"], ["Verified"]]]),
        ([], [[[""], ["A"], ["its full history."], [""], [""]], [["FR-2"], ["B"], ["The system shall print."], ["t2"], ["Verified"]]]),
    ], WIDTHS))
    assert [(r["id"], r["text"]) for r in parsed["requirements"]] == [
        ("FR-1", "FR-1 The system shall save a record and keep its full history."), ("FR-2", "FR-2 The system shall print.")]


def test_pdf_wrapped_sentences_stay_together(tmp_path):
    first = "FR-1 The service shall record every single change that is made to any of the project files. Architecture"
    parsed = pdf(tmp_path, text_pdf([[first, "scope shall require three diagrams.", "FR-2 The service shall print."]]))
    assert [r["id"] for r in parsed["requirements"]] == ["FR-1", "FR-2"]
    assert parsed["requirements"][0]["text"].endswith("Architecture scope shall require three diagrams.")


def test_references_glossary_and_examples_are_not_requirements(tmp_path):
    def build(d):
        d.add_heading("1.2 Document conventions", 2); d.add_paragraph("“Shall” marks a requirement.")
        d.add_heading("1.5 References", 2); d.add_paragraph("[R1] Contract document. Readers must consult it.")
        d.add_heading("4 System features", 1); d.add_paragraph("FR-1 The system shall save.")
        d.add_paragraph("Acceptance. Access must be denied to other accounts.")
        d.add_paragraph("Suppose an author writes “The kiosk shall release a locker” as FR-17.")
        d.add_heading("Appendix A: Glossary", 1); add_table(d, [["Term", "Definition"], ["SRS", "What a system must do"]])
        d.add_paragraph("DR-1 The archive shall keep deleted projects for 30 days.")
    parsed = docx(tmp_path, build)
    assert [r["id"] for r in parsed["requirements"]] == ["FR-1", "DR-1"]
    assert parsed["notes"] and parsed["warnings"] == []


def test_dates_versions_and_contents_are_not_sections(tmp_path):
    parsed = docx(tmp_path, lambda d: [d.add_paragraph(text) for text in [
        "5 December 2026", "1.0 • 26 November 2026. Initial specification.", "2 Overall description ........ 4",
        "1 Introduction", "1.1 Purpose", "The system shall save."]])
    assert parsed["sections"] == ["1 Introduction", "1.1 Purpose"]


def test_identifier_schemes_titles_cards_and_lists(tmp_path):
    def build(d):
        d.add_paragraph("BR-01 A stakeholder shall supply targets.")
        d.add_paragraph("FR-1.2 The system shall sort.\nFR_3 The system shall filter.")
        d.add_heading("FR-4: Login", 3); d.add_paragraph("The system shall let a user sign in.")
        d.add_paragraph("FR-5"); d.add_paragraph("The system shall let a user sign out.")
        add_table(d, [["Requirement ID", "LOGIN-06"], ["Title", "Lockout"], ["Description", "The system shall lock an account after 5 failures."]])
        d.add_paragraph("FR-7 The system shall export:"); d.add_paragraph("PDF", style="List Bullet"); d.add_paragraph("CSV", style="List Bullet")
        d.add_heading("FR-8: Printing", 3); d.add_paragraph("Reports can be printed.")
    parsed = docx(tmp_path, build)
    texts = {r["id"]: r["text"] for r in parsed["requirements"]}
    assert list(texts) == ["BR-01", "FR-1.2", "FR_3", "FR-4", "FR-5", "LOGIN-06", "FR-7", "FR-8"]
    assert texts["FR-4"] == "The system shall let a user sign in."
    assert texts["FR-7"] == "FR-7 The system shall export: PDF CSV"
    assert "FR-409" not in {f["rule_id"] for f in run_all_srs_checks(parsed)}


def test_docx_content_controls_are_read(tmp_path):
    def build(d):
        paragraph = d.add_paragraph("FR-1 The system shall save.")._p
        control, content = OxmlElement("w:sdt"), OxmlElement("w:sdtContent")
        paragraph.addprevious(control); control.append(content); content.append(paragraph)
        assert control.getparent().tag == qn("w:body")
    assert [r["id"] for r in docx(tmp_path, build)["requirements"]] == ["FR-1"]


def test_quality_section_without_a_requirement_is_reported(tmp_path):
    def build(d):
        d.add_heading("5.1 Performance requirements", 2); d.add_paragraph("The tool does everything fast.")
        d.add_heading("5.2 Security requirements", 2); d.add_paragraph("NFR-1 Sessions shall expire after 60 minutes.")
    findings = [f for f in run_all_srs_checks(docx(tmp_path, build)) if f["rule_id"] == "FR-412"]
    assert len(findings) == 1
    assert "5.1 Performance requirements" in findings[0]["explanation"] and '"fast"' in findings[0]["explanation"]
    assert findings[0]["source_ref"] == "Paragraph 2"


@pytest.mark.parametrize("authored, text, expected", [
    ("FR-1", "Log in (FR-1)", True), ("FR-1", "Log in (FR-10)", False), ("FR-1", "FR-1.2 sort", False),
    ("FR-1", "NFR-1 safe", False), ("fr-1", "FR1", True), ("FR-01", "Log in (FR-1)", True), ("FR-1", "Log in (FR-01)", True), ("FR-01", "FR-10", False), ("LOGIN-06", "Lock out (LOGIN-06)", True)])
def test_authored_identifier_matching(authored, text, expected):
    assert explicit_id_match(authored, text) is expected


def test_common_plantuml_syntax_has_no_warnings():
    usecase = parse_plantuml('''@startuml
skinparam usecase {
  BorderColor #333333
}
actor "End User" as U
rectangle "System" {
  usecase UC1 as "Run review"
  usecase "Export (CSV)\\n(FR-2)" as UC2
}
note right of UC1
  Not -> an edge
end note
U -[#red]-> UC1
U -down-> UC2
@enduml''', "usecase")
    assert usecase["warnings"] == []
    assert [case["name"] for case in usecase["use_cases"]] == ["Run review", "Export (CSV) (FR-2)"]
    assert len(usecase["relationships"]) == 2 and all(r["source_id"] and r["target_id"] for r in usecase["relationships"])
    sequence = parse_plantuml('''@startuml
participant "Web UI" as UI
participant Group
== Upload ==
opt AI enabled
  UI -> Group ++ : send(a, b)
  Group --> UI -- : ok
end
UI <-- Group : done
note over UI, Group : finished
@enduml''', "sequence")
    assert sequence["warnings"] == []
    assert [(m["from"], m["to"], m["is_reply"]) for m in sequence["messages"]] == [("UI", "Group", False), ("Group", "UI", True), ("Group", "UI", True)]
    classes = parse_plantuml('''@startuml
package "Core Domain" {
  abstract class Provider {
    +complete(prompt: String): String
  }
  class Groq extends Provider
  enum Status {
    QUEUED
  }
}
@enduml''', "class")
    assert classes["warnings"] == []
    assert [c["name"] for c in classes["classes"]] == ["Provider", "Groq", "Status"]
    assert classes["associations"][0]["target_name"] == "Provider"


def test_project_diagrams_parse_cleanly_and_trace_every_requirement():
    models = {kind: parse_plantuml((DIAGRAMS / f"srs_reviewer_{kind}.puml").read_text(encoding="utf-8"), kind, kind)
        for kind in ("usecase", "class", "sequence")}
    for model in models.values():
        assert model["warnings"] == []
        assert run_all_uml_checks(model, models["class"]) == []
    requirements = [{"internal_id": f"req-{n}", "id": f"FR-{n}", "text": f"FR-{n}", "class": "functional"} for n in range(1, 24)]
    links = build_trace_links(requirements, models["usecase"], models["sequence"], models["class"])
    findings = check_traceability(requirements, models["usecase"], models["sequence"], models["class"], links)
    assert not [f for f in findings if f["rule_id"] in {"FR-701", "FR-703", "FR-705"}]


def test_module_scoped_identifiers_are_recognized(tmp_path):
    def build(d):
        d.add_heading("4.1 Registration", 2)
        d.add_paragraph("Priority: High (Must).")
        d.add_heading("4.1.3 Example", 3); d.add_paragraph("The page says that students must use a university address.")
        d.add_heading("4.1.4 Functional Requirements", 3)
        d.add_paragraph("REQ-AUTH-01: The system shall register students.\nREQ-AUTH-02: The system shall reject other addresses.")
        d.add_heading("5.2 Safety Requirements", 2)
        d.add_paragraph("NFR-SAF-01: Destructive actions should ask for confirmation.")
    parsed = docx(tmp_path, build)
    assert [r["id"] for r in parsed["requirements"]] == ["REQ-AUTH-01", "REQ-AUTH-02", "NFR-SAF-01"]
    assert parsed["requirements"][2]["class"] == "non_functional"
    assert parsed["unstructured_sections"] == []
    assert not {"FR-409", "FR-410"} & {f["rule_id"] for f in run_all_srs_checks(parsed)}


def test_traceability_matrix_rows_are_references_not_duplicates(tmp_path):
    def build(d):
        d.add_heading("4 System features", 1)
        d.add_paragraph("REQ-AUTH-01: The system shall register students.")
        d.add_paragraph("REQ-AUTH-02: The system shall sign students in.")
        d.add_paragraph("REQ-AUTH-02: The system shall sign students out.")
        d.add_heading("Appendix D: Traceability Matrix", 1)
        add_table(d, [["Requirement ID", "Design element"], ["REQ-AUTH-01", "DE-1"], ["REQ-AUTH-02", "DE-2"], ["REQ-AUTH-03", "DE-3"]])
    parsed = docx(tmp_path, build)
    # An identifier that is never stated stays visible, and a real duplicate is still reported.
    assert [r["id"] for r in parsed["requirements"]] == ["REQ-AUTH-01", "REQ-AUTH-02", "REQ-AUTH-02", "REQ-AUTH-03"]
    assert [f["requirement_id"] for f in run_all_srs_checks(parsed) if f["rule_id"] == "FR-410"] == ["REQ-AUTH-02"] * 2
    assert any("2 repeated identifiers" in note for note in parsed["notes"])


def test_pdf_text_indented_under_an_identifier_is_one_requirement(tmp_path):
    parsed = pdf(tmp_path, text_pdf([[
        "4 System features",
        "REQ-DEL-07: The button shall stay disabled until a password is typed, and a",
        "                Cancel button shall close the dialog.",
        "REQ-DEL-08: The system shall confirm deletion.",
    ]]))
    assert [r["id"] for r in parsed["requirements"]] == ["REQ-DEL-07", "REQ-DEL-08"]
    assert parsed["requirements"][0]["text"].endswith("and a Cancel button shall close the dialog.")
