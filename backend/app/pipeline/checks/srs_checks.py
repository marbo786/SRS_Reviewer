"""
Deterministic SRS requirement checks.
Each check returns a list of finding dicts.
"""
import re
from collections import Counter
from typing import List, Dict
from ...core.config import get_yaml_config
from ..srs.parser import classification, normalize_req_id


def check_ambiguous_words(requirements: List[Dict]) -> List[Dict]:
    """FR-401: Flag requirements with ambiguous terms."""
    config = get_yaml_config()
    lexicon = config.get('rules', {}).get('ambiguous_words', {}).get('lexicon', [])
    severity = config.get('rules', {}).get('ambiguous_words', {}).get('severity', 'major')
    findings = []
    for req in requirements:
        text = req.get('text', '')
        found = [w for w in lexicon if re.search(r'(?<!\w)' + re.escape(w) + r'(?!\w)', text, re.IGNORECASE)]
        if found:
            findings.append({
                'rule_id': 'FR-401',
                'severity': severity,
                'quoted_text': text,
                'explanation': f'Ambiguous term(s) found: {found}. Use measurable, specific language.',
                'requirement_id': req.get('id'),
                'finding_type': 'deterministic',
                'artifact_type': 'srs',
                'source_ref': req.get('source_ref'),
                'source_spans': req.get('source_spans', []),
                'element_id': req.get('internal_id')
            })
    return findings


def check_multiple_shall(requirements: List[Dict]) -> List[Dict]:
    """FR-402: Flag requirements with more than one 'shall' (non-atomic)."""
    config = get_yaml_config()
    severity = config.get('rules', {}).get('multiple_shall', {}).get('severity', 'major')
    findings = []
    for req in requirements:
        text = req.get('text', '')
        count = len(re.findall(r'\b(?:shall|must)\b', text, re.IGNORECASE))
        if count > 1:
            findings.append({
                'rule_id': 'FR-402',
                'severity': severity,
                'quoted_text': text,
                'explanation': f'Requirement contains {count} normative verbs (shall/must). Review whether it describes separate obligations.',
                'requirement_id': req.get('id'),
                'finding_type': 'deterministic',
                'artifact_type': 'srs',
                'source_ref': req.get('source_ref'),
                'source_spans': req.get('source_spans', []),
                'element_id': req.get('internal_id')
            })
    return findings


def _section_matches(expected_section: str, sections_lower: List[str]) -> bool:
    expected_lower = expected_section.lower()
    expected_name = re.sub(r'^\d+(?:\.\d+)*\.?\s*', '', expected_lower).strip()
    if not expected_name:
        return any(re.match(re.escape(expected_lower) + r'(?![\d.])', s) for s in sections_lower)
    pattern = re.compile(r'(?<![a-z0-9-])' + re.escape(expected_name) + r'(?![a-z0-9-])')
    return any(pattern.search(re.sub(r'^\d+(?:\.\d+)*\.?\s*', '', s)) for s in sections_lower)


def check_missing_sections(sections: List[str]) -> List[Dict]:
    """FR-405: Flag missing expected SRS section slots."""
    config = get_yaml_config()
    severity = config.get('rules', {}).get('missing_section', {}).get('severity', 'minor')
    expected = config.get('expected_sections', [])
    findings = []
    sections_lower = [s.lower() for s in sections]
    for entry in expected:
        alternatives = [entry] if isinstance(entry, str) else list(entry)
        if not alternatives or any(_section_matches(name, sections_lower) for name in alternatives):
            continue
        label = ' or '.join(f'"{name}"' for name in alternatives)
        findings.append({
            'rule_id': 'FR-405',
            'severity': severity,
            'quoted_text': None,
            'explanation': f'Missing expected SRS section: {label}.',
            'requirement_id': None,
            'finding_type': 'deterministic',
            'artifact_type': 'srs',
            'source_ref': None
        })
    return findings


def check_no_identifier(requirements: List[Dict]) -> List[Dict]:
    """FR-409: Flag requirements without identifiers."""
    config = get_yaml_config()
    severity = config.get('rules', {}).get('no_identifier', {}).get('severity', 'major')
    findings = []
    for req in requirements:
        if not req.get('id'):
            findings.append({
                'rule_id': 'FR-409',
                'severity': severity,
                'quoted_text': req.get('text', '')[:200],
                'explanation': 'Requirement has no identifier (e.g., FR-101, NFR-01).',
                'requirement_id': None,
                'finding_type': 'deterministic',
                'artifact_type': 'srs',
                'source_ref': req.get('source_ref'),
                'source_spans': req.get('source_spans', []),
                'element_id': req.get('internal_id')
            })
    return findings


def check_duplicate_identifiers(requirements: List[Dict]) -> List[Dict]:
    """FR-410: Flag duplicate requirement identifiers."""
    config = get_yaml_config()
    severity = config.get('rules', {}).get('duplicate_identifier', {}).get('severity', 'critical')
    findings = []
    counts = Counter(normalize_req_id(req['id']) for req in requirements if req.get('id'))
    for req in requirements:
        req_id = req.get('id')
        if req_id:
            if counts[normalize_req_id(req_id)] > 1:
                findings.append({
                    'rule_id': 'FR-410',
                    'severity': severity,
                    'quoted_text': req.get('text', '')[:200],
                    'explanation': f'Requirement identifier "{req_id}" is used more than once.',
                    'requirement_id': req_id,
                    'finding_type': 'deterministic',
                    'artifact_type': 'srs',
                    'source_ref': req.get('source_ref'),
                    'source_spans': req.get('source_spans', []),
                    'element_id': req.get('internal_id')
                })
    return findings


def check_nfr_no_metric(requirements: List[Dict]) -> List[Dict]:
    """FR-411: Flag NFRs without numeric thresholds or units."""
    config = get_yaml_config()
    severity = config.get('rules', {}).get('nfr_no_metric', {}).get('severity', 'major')
    unit_pattern = re.compile(
        r'\d+(?:\.\d+)?\s*(?:milliseconds?|ms\b|seconds?|sec\b|s\b|minutes?|min\b|hours?|hr\b|days?|%|'
        r'KB\b|MB\b|GB\b|TB\b|bps\b|kbps\b|Mbps\b|Gbps\b|rps\b|qps\b|rpm\b|tps\b|fps\b|Hz\b|'
        r'requests?|users?|concurrent|per\s+(?:sec|second|min|minute|hour|day|s\b)|times?)',
        re.IGNORECASE
    )
    findings = []
    for req in requirements:
        subtype = req.get('subtype') or classification(req.get('text', ''), req.get('section', ''))['subtype']
        if req.get('class') == 'non_functional' and subtype in {'performance', 'availability'}:
            text = req.get('text', '')
            if not unit_pattern.search(text):
                findings.append({
                    'rule_id': 'FR-411',
                    'severity': severity,
                    'quoted_text': text,
                    'explanation': f'This {subtype} requirement needs a measurable acceptance threshold. Obtain the target from a stakeholder; do not invent it.',
                    'requirement_id': req.get('id'),
                    'finding_type': 'deterministic',
                    'artifact_type': 'srs',
                    'source_ref': req.get('source_ref'),
                    'source_spans': req.get('source_spans', []),
                    'element_id': req.get('internal_id')
                })
    return findings


def check_unstructured_sections(sections: List[Dict]) -> List[Dict]:
    """FR-412: Flag quality sections written as prose with nothing a tester could verify."""
    rules = get_yaml_config().get('rules', {})
    severity = rules.get('unstructured_section', {}).get('severity', 'major')
    lexicon = rules.get('ambiguous_words', {}).get('lexicon', [])
    findings = []
    for section in sections:
        text = section.get('text', '')
        vague = [w for w in lexicon if re.search(r'(?<!\w)' + re.escape(w) + r'(?!\w)', text, re.IGNORECASE)]
        explanation = f'Section "{section["section"]}" describes goals but states no identifiable requirement, so nothing in it can be tested or traced.'
        if vague:
            explanation += ' Vague wording: ' + ', '.join(f'"{word}"' for word in vague) + '.'
        findings.append({
            'rule_id': 'FR-412',
            'severity': severity,
            'quoted_text': text[:600],
            'explanation': explanation + ' Rewrite each obligation as a shall statement with its own ID and an agreed measure.',
            'requirement_id': None,
            'finding_type': 'deterministic',
            'artifact_type': 'srs',
            'source_ref': section.get('source_ref'),
            'source_spans': section.get('source_spans', [])
        })
    return findings


def check_warn_no_shall(requirements: List[Dict]) -> List[Dict]:
    """FR-305: Warn if no 'shall' statements found."""
    if not requirements:
        return [{
            'rule_id': 'FR-305',
            'severity': 'major',
            'quoted_text': None,
            'explanation': 'No requirements were detected. Use shall/must statements or explicit identifiers, then verify the extracted text.',
            'requirement_id': None,
            'finding_type': 'deterministic',
            'artifact_type': 'srs'
        }]
    return []


def run_all_srs_checks(parsed: Dict) -> List[Dict]:
    """Run all deterministic SRS checks and return combined findings."""
    sections = parsed.get('sections', [])
    requirements = parsed.get('requirements', [])
    findings = []
    findings += check_warn_no_shall(requirements)
    findings += check_ambiguous_words(requirements)
    findings += check_multiple_shall(requirements)
    findings += check_missing_sections(sections)
    findings += check_no_identifier(requirements)
    findings += check_duplicate_identifiers(requirements)
    findings += check_nfr_no_metric(requirements)
    findings += check_unstructured_sections(parsed.get('unstructured_sections', []))
    for finding in findings:
        matches = [req for req in requirements if finding.get('source_ref') and req.get('source_ref') == finding['source_ref']]
        if len(matches) == 1:
            finding['source_spans'] = matches[0].get('source_spans', [])
            finding['element_id'] = matches[0].get('internal_id')
    return findings
