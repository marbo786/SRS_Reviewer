import pytest
from unittest.mock import patch
from app.pipeline.repair import agentic_repair_loop, rewrite_checks


def test_rewrite_allows_removing_flagged_ambiguous_word():
    checks, _ = rewrite_checks(
        "The system shall provide an easy login.",
        "The system shall provide a single-step login.",
        "REQ-1",
    )
    assert checks["original_terms_retained"] is True


def test_rewrite_rejects_dropping_non_flagged_word():
    checks, _ = rewrite_checks(
        "The system shall provide an easy login.",
        "The system shall provide simple access.",
        "REQ-1",
    )
    assert checks["original_terms_retained"] is False


def test_rewrite_rejects_added_numeric_threshold():
    checks, _ = rewrite_checks(
        "The system shall provide an easy login.",
        "The system shall provide a login within 2 seconds.",
        "REQ-1",
    )
    assert checks["quantities_and_units_preserved"] is False


@pytest.mark.asyncio
async def test_repair_never_approves_invented_metric():
    findings = [
        {
            'artifact_type': 'srs',
            'requirement_id': 'REQ-1',
            'quoted_text': 'The system shall be fast.',
            'explanation': 'Ambiguous term(s) found: [\'fast\']'
        }
    ]
    
    # A measurable threshold is still invalid when it was invented.
    mock_responses = [
        '{"rewrite_suggestion": "The system shall be quick."}',
        '{"rewrite_suggestion": "The system shall process requests within 200ms."}'
    ]
    
    async def mock_call_llm(sys_prompt, user_prompt, db, project_id, retry):
        if not mock_responses:
            return '{"rewrite_suggestion": "The system shall process requests within 200ms."}'
        return mock_responses.pop(0)
        
    with patch('app.pipeline.repair.call_llm', new=mock_call_llm):
        with patch('app.pipeline.repair._get_llm_call_count', return_value=0):
            await agentic_repair_loop(findings, db=None, project_id=1)
            
    f = findings[0]
    assert f['rewrite_attempts'] == 3
    assert f['rewrite_passed'] is False
    assert f["rewrite_review_status"] == "needs_review"
    assert f["rewrite_checks"]["quantities_and_units_preserved"] is False

