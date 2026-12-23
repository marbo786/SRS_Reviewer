# Analysis contract and supported inputs

Rubric v2 was introduced by M2. The current parsers are `srs-4` / `uml-3`. Findings are evidence to review; neither a clean report nor a high score proves correctness.

## Scope and grades

Choose a scope when creating a project. **Requirements only** evaluates the SRS; UML and traceability are not applicable. **Requirements and architecture** requires an SRS plus use-case, class, and sequence diagrams. Each absent required upload blocks starting that profile. Deterministic analysis is the default and requires no model service. AI analysis is explicit and requires a configured provider; mock output is not a substitute for an AI assessment.

For requirements and UML, raw percentage is `max(0, 100 - severity_penalty / eligible_elements * 10)`. Configured critical/major/minor penalties are 15/5/2. System warnings and AI failures are not document defects. Trace percentage measures covered source/relation obligations, including inferred candidates, rather than how many links were newly inserted. Confirmed coverage is recorded separately. A lexical similarity value is not a probability of correctness.

Requirements-only reviews give the requirements category 100% weight. Architecture reviews use 40% requirements, 30% UML, and 30% traceability. Each category exposes its raw percentage, denominator, weight, and weighted contribution. No extracted requirements, missing evaluated categories, parser warnings, or failed requested AI checks suppress the overall grade. For AI conflict review, `coverage.conflicts` uses `strategy: "shortlisted_pairs"` and reports `total_possible`, `shortlisted`, `reviewed`, `skipped`, and `complete`; a fully reviewed shortlist counts as complete and does not suppress the grade, while budget exhaustion mid-shortlist marks coverage partial and emits a warning. Unshortlisted pairs are not reviewed, and no conflict detected is not proof of consistency. AI request limits (`agentic_repair.max_llm_calls_per_run`, default 50) are scoped per run rather than lifetime per project so draft reruns can continue using AI. Available category results remain visible as partial evidence. Reviewer decisions do not silently change the raw machine score. Confirmed coverage in a score is a snapshot at analysis time; current link decisions are shown in the matrix.

Legacy scores retain their original values and have no v2 details. Do not compare them with v2 scores. Comparability also requires the same scope and evaluated diagram set. Immutable run history is implemented. Review decisions are stored separately and do not recalculate the published machine score.

## Extraction

DOCX paragraphs and tables are read in body order. Heading styles and numbered headings set the current section. Table headers normalize underscores, hyphens, and repeated whitespace to a single space before matching; accepted labels are listed in `ID_LABELS` and `STATEMENT_LABELS` in `backend/app/pipeline/srs/parser.py`. When both columns are recognized, only they are read, so feature, priority, test and status columns never enter the requirement text, and the ID column is authoritative for project-specific schemes such as `LOGIN-06`. Cards with one field per row (`Requirement ID | FR-1`) are also read. Rows without recognized headers are combined conservatively. Merged cells are deduplicated within a row. Requirements use whole-word `shall` or `must`, or a leading authored ID in the supported FR/NFR/REQ/BR/DR/UC/R numeric family, including `FR-1.2` and `FR_1`. An ID on its own line or in a heading labels the statement that follows it. Wrapped incomplete statements can continue in lowercase text; independent prose is not appended after a completed sentence.

PDF text lines are joined into paragraphs when the next word could not have fitted on the previous line. Ruled PDF tables use the same rules as DOCX tables and may continue on the next page without a repeated header.

Statements without an ID are left out when they sit in references, glossary, contents, revision history or appendix sections, inside quotation marks, or in text labelled Acceptance, Example, Rationale, Note or Verification. The extraction records how many were left out in `notes`; notes do not affect the grade.

FR-412 reports a quality or business-rule section that contains prose but no identifiable requirement. It is one major finding per section.

Expected SRS sections (`expected_sections` in `backend/config.yaml`) are modeled as slots of accepted alternatives (a list of lists; the legacy flat-list format remains supported). Leading section numbers are stripped and names are matched on word/hyphen boundaries so `Functional requirements` does not match `Nonfunctional requirements` or `Non-functional requirements`, and Word auto-numbered headings match by name without requiring bare numbers. The default slots are: `Introduction`, `Overall description`, `External interface requirements`, `System features` / `Functional requirements`, `Nonfunctional requirements` / `Non-functional requirements`, and `Other requirements`.

Every occurrence has an internal identity, even when an authored ID is absent or duplicated. Authored IDs remain available for display and duplicate checks. Findings and extraction records preserve paragraph/table row or PDF page/line spans and artifact identity. PDF page breaks can continue an incomplete statement across repeated headers and page numbers. Image-only pages and suspected tables/columns generate warnings; OCR and reliable multi-column reading are not implemented. DOCX text boxes, embedded images, headers/footers, and nested tables are outside the supported extraction scope.

NFR classification includes its reason and confidence category. Numeric-threshold checks apply to performance and availability claims. A verifiable encryption/access-control requirement does not need an invented number. Any proposed acceptance target needs a stakeholder source.

## UML subset

Supported declarations include actors, use cases, classes/interfaces, namespaces/packages, and sequence participants. Quoted labels and aliases are retained as separate symbol identities. Repeated display labels are diagnosed without collapsing their occurrences. Inline use cases `(Name)` and actors `:Name:` are supported. Relationship endpoints resolve through the symbol table.

Class operations retain visibility, parameters, return type, and argument count. Sequence calls resolve their receiving participant/class and supported overload arity; an operation on another class cannot satisfy the call. This is not a type checker. Dashed reply messages are excluded from operation-call checks. Containers, notes, style blocks, sequence fragments, dividers, activation marks, colored arrows, enums and `extends`/`implements` are accepted. Other unsupported syntax produces a warning. Templates/generics, macros/preprocessors, activity/component diagrams, and arbitrary PlantUML syntax are not guaranteed. PlantUML is never executed, and external includes are rejected.

Tracing checks all available supported pairs, uses exact normalized authored-ID tokens, and records inference method and transitive path evidence. FR-1 does not match FR-10. Graph traversal terminates in cycles and excludes rejected/stale links from reviewed coverage. Requirements/use-case links, use-case/sequence links, sequence orphans, and classes without a requirement path are checked where applicable. Legacy decisions are mapped only when endpoints resolve uniquely; otherwise they become stale.

## Resource limits and publication

The operating defaults are 1,000 requirements and 2,000 UML elements, in addition to the upload/page/character/ZIP budgets in the development guide. SRS and UML analysis parsing both run in killable subprocesses with a wall-time limit and Linux address-space cap. These are conservative defaults, not measured deployment capacity.

A result is built before publishing findings, extraction, links, score, and status in one transaction. A fatal reanalysis failure preserves the prior report and gives an actionable error. Active reports poll automatically. Durable execution and immutable revisions are implemented; see the worker and revision guides.

## Verification limits

The regression suite includes real DOCX and PDF fixtures, aliases/overloads, unsupported syntax, missing/duplicate IDs, graph cycles, partial grades, reviewer persistence, and failure recovery. The small original evaluation dataset is preserved and counted by occurrence in `backend/eval/results.md`. Its old generic NFR labels disagree with the narrower threshold rule; this is disclosed rather than relabelled to increase the score. Independent annotation, held-out accuracy, browser accessibility/usability, and load testing remain release gates.
