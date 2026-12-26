"""Regression tests for fixes identified during the repository audit."""
from datetime import timedelta
import io
import json
import pytest
from docx import Document
from app.core.time import utcnow
from app.models.session import AuthSession, AuthChallenge
from app.models.history import AnalysisRun
from app.pipeline.srs.parser import classification, normalize_req_id
from app.pipeline.checks.srs_checks import (
    check_ambiguous_words,
    check_duplicate_identifiers,
    check_multiple_shall,
    check_nfr_no_metric,
    check_no_identifier,
)
from app.pipeline.uml.parser import parse_plantuml
from app.services.retention import prune_auth_records
from app.llm.groq_provider import RateLimitError
from app.llm import engine


def _docx_bytes(text: str) -> bytes:
    doc = Document()
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_normalize_req_id_and_duplicate_leading_zeros():
    assert normalize_req_id("FR-01") == normalize_req_id("FR-1") == normalize_req_id("fr_001")
    reqs = [
        {"id": "FR-01", "internal_id": "req-a", "text": "The system shall save.", "source_ref": "P1"},
        {"id": "FR-1", "internal_id": "req-b", "text": "The system shall load.", "source_ref": "P2"},
    ]
    findings = check_duplicate_identifiers(reqs)
    assert len(findings) == 2
    assert {f["element_id"] for f in findings} == {"req-a", "req-b"}


def test_srs_checks_attach_element_id_and_spans():
    reqs = [
        {
            "id": "FR-1",
            "internal_id": "req-1",
            "text": "The system shall respond fast and shall save records.",
            "source_ref": "Paragraph 1",
            "source_spans": [{"kind": "paragraph", "paragraph": 1}],
        },
        {
            "id": None,
            "internal_id": "req-2",
            "text": "The system shall log every event.",
            "source_ref": "Paragraph 1",
            "source_spans": [{"kind": "paragraph", "paragraph": 1}],
        },
    ]
    ambig = check_ambiguous_words(reqs)
    multi = check_multiple_shall(reqs)
    noid = check_no_identifier(reqs)
    assert ambig[0]["element_id"] == "req-1" and ambig[0]["source_spans"] == reqs[0]["source_spans"]
    assert multi[0]["element_id"] == "req-1" and multi[0]["source_spans"] == reqs[0]["source_spans"]
    assert noid[0]["element_id"] == "req-2" and noid[0]["source_spans"] == reqs[1]["source_spans"]


def test_reliability_and_portability_subtypes_and_nfr_units():
    rel = classification("The system shall maintain high reliability during faults.", "NFR")
    port = classification("The client shall support cross-platform portability.", "NFR")
    assert rel["subtype"] == "reliability"
    assert port["subtype"] == "portability"

    reqs = [
        {"id": "NFR-1", "internal_id": "r1", "class": "non_functional", "subtype": "performance", "text": "The API shall handle 500 rps."},
        {"id": "NFR-2", "internal_id": "r2", "class": "non_functional", "subtype": "performance", "text": "The API shall allow 1 per user."},
        {"id": "NFR-3", "internal_id": "r3", "class": "non_functional", "subtype": "performance", "text": "The link shall sustain 100 Mbps."},
    ]
    flagged = {f["requirement_id"] for f in check_nfr_no_metric(reqs)}
    assert flagged == {"NFR-2"}


def test_uml_quoted_alias_and_namespace_short_name():
    seq = parse_plantuml(
        '@startuml\nparticipant auth as "Auth Service"\nparticipant "Database" as db\nauth -> db: query()\n@enduml',
        "sequence",
        "seq1",
    )
    assert seq["messages"][0]["from"] == "auth"
    assert not seq["participants"][0]["implicit"]
    assert seq["participants"][0]["name"] == "Auth Service"

    cls = parse_plantuml(
        "@startuml\nnamespace auth {\n  class LoginService\n}\nclass Controller\nController --> LoginService\n@enduml",
        "class",
        "cls1",
    )
    assert cls["associations"][0]["target_id"] is not None


async def test_repair_stops_early_when_rewrite_equals_original(monkeypatch):
    from app.pipeline import repair
    calls = []

    async def echo(system, prompt, *args, **kwargs):
        calls.append(1)
        original = json.loads(prompt)["original_requirement"]
        return json.dumps({"rewrite_suggestion": original})

    monkeypatch.setattr(repair, "call_llm", echo)
    findings = [{
        "artifact_type": "srs",
        "requirement_id": "FR-1",
        "quoted_text": "The system shall respond fast.",
        "explanation": "Ambiguous wording.",
    }]
    await repair.agentic_repair_loop(findings)
    assert len(calls) == 1


def test_prune_auth_records_dry_run_and_apply(db_session, account):
    user_id = account["user"]["id"]
    past = utcnow() - timedelta(hours=1)
    db_session.add(AuthSession(user_id=user_id, token_hash="a" * 64, csrf_hash="b" * 64, expires_at=past, revoked=False))
    db_session.add(AuthChallenge(user_id=user_id, token_hash="c" * 64, purpose="reset", expires_at=past, used=False))
    db_session.commit()
    dry = prune_auth_records(db_session, apply=False)
    assert dry == {"apply": False, "expired_sessions": 1, "expired_challenges": 1}
    assert db_session.query(AuthSession).filter_by(token_hash="a" * 64).count() == 1
    applied = prune_auth_records(db_session, apply=True)
    assert applied == {"apply": True, "expired_sessions": 1, "expired_challenges": 1}
    assert db_session.query(AuthSession).filter_by(token_hash="a" * 64).count() == 0
    assert db_session.query(AuthChallenge).filter_by(token_hash="c" * 64).count() == 0


def test_export_report_json_headers(client, headers, db_session, account):
    project = client.post("/v1/projects", headers=headers, json={"name": "JSON Export"}).json()
    run = AnalysisRun(
        project_id=project["id"],
        revision_id=project["current_revision_id"],
        requested_by=account["user"]["id"],
        status="completed",
        stage="finished",
        report={"findings": [], "trace_links": [], "score": {"overall_score": 100}},
    )
    db_session.add(run)
    db_session.commit()
    resp = client.get(f"/v1/runs/{run.id}/report.json", headers=headers)
    assert resp.status_code == 200
    assert "private, no-store" in resp.headers.get("cache-control", "")
    assert "attachment" in resp.headers.get("content-disposition", "")
    assert resp.json()["run"]["id"] == run.id


def test_uml_upload_preserves_srs_draft_corrections(client, headers, db_session):
    project = client.post("/v1/projects", headers=headers, json={"name": "Scoped Invalidation"}).json()
    pid, rid = project["id"], project["current_revision_id"]
    srs_res = client.post(
        f"/v1/projects/{pid}/revisions/{rid}/artifacts",
        headers={**headers, "If-Match": "1"},
        data={"kind": "srs"},
        files={"file": ("srs.docx", _docx_bytes("FR-1 The system shall respond fast."))},
    )
    assert srs_res.status_code == 201
    version = str(srs_res.json()["revision"]["edit_version"])
    ext_res = client.post(f"/v1/projects/{pid}/revisions/{rid}/extraction", headers={**headers, "If-Match": version})
    assert ext_res.status_code == 200
    req_key = next(iter(ext_res.json()["artifacts"].values()))["requirements"][0]["internal_id"]
    version = str(ext_res.json()["edit_version"])
    corr_res = client.patch(
        f"/v1/projects/{pid}/revisions/{rid}/requirements/{req_key}",
        headers={**headers, "If-Match": version},
        json={"text": "FR-1 The system shall respond within 2 seconds."},
    )
    assert corr_res.status_code == 200
    version = str(corr_res.json()["edit_version"])
    uml_res = client.post(
        f"/v1/projects/{pid}/revisions/{rid}/artifacts",
        headers={**headers, "If-Match": version},
        data={"kind": "uml_usecase"},
        files={"file": ("uc.puml", b"@startuml\nactor User\nusecase Login\nUser --> Login\n@enduml")},
    )
    assert uml_res.status_code == 201
    after = client.get(f"/v1/projects/{pid}/revisions/{rid}/extraction", headers=headers).json()
    srs_reqs = [r for art in after["canonical"]["artifacts"].values() for r in art.get("requirements", [])]
    assert len(srs_reqs) == 1
    assert srs_reqs[0]["text"] == "FR-1 The system shall respond within 2 seconds."


def test_get_provider_rejects_empty_groq_key(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    with pytest.raises(engine.AIError, match="ai_provider_unavailable"):
        engine.get_provider()


async def test_groq_rate_limit_retries_with_backoff(monkeypatch):
    import asyncio
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    class FlakyProvider:
        provider_name = "groq"
        default_model = "test"
        calls = 0

        async def complete(self, system, user):
            self.calls += 1
            if self.calls == 1:
                raise RateLimitError("ai_rate_limited", retry_after=0.5)
            from app.llm.base import LLMResponse
            return LLMResponse('{"ok":true}', 1, 1, 1.0, "groq", "test", finish_reason="stop")

    provider = FlakyProvider()
    monkeypatch.setattr(engine, "get_provider", lambda: provider)
    assert await engine.call_llm("Return JSON", "hello") == '{"ok":true}'
    assert provider.calls == 2
    assert len(sleeps) == 1 and sleeps[0] >= 0.5
