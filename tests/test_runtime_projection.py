import importlib.util
import json
from pathlib import Path

SCRIPT=Path('experiment/experiment_script/ablation/ABL02-dsrr-only/runtime_projection.py')
spec=importlib.util.spec_from_file_location('runtime_projection',SCRIPT)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_projection_whitelists_enriched_record(tmp_path):
    source=tmp_path/'decomposition.json'
    source.write_text(json.dumps({
        'id':'q1','question':'Who?','decomposed_questions':['Which person?'],
        'answers':['secret'],'official_evidence':{'secret':True},
    }),encoding='utf8')
    row=module.project_decomposition_record(source,expected_id='q1',expected_question='Who?')
    assert row=={'id':'q1','question':'Who?','decomposed_questions':['Which person?']}
    assert not set(row)&module.GOLD_DENYLIST


def test_projection_rejects_identity_mismatch(tmp_path):
    source=tmp_path/'decomposition.json'
    source.write_text(json.dumps({'id':'wrong','question':'Who?','decomposed_questions':['Which person?']}),encoding='utf8')
    try:
        module.project_decomposition_record(source,expected_id='q1',expected_question='Who?')
    except ValueError as error:
        assert 'identity mismatch' in str(error)
    else:
        raise AssertionError('expected identity validation failure')
