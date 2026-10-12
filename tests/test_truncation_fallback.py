import importlib.util
from pathlib import Path
import sys
import pytest

folder=Path(__file__).resolve().parents[1]/'experiment/experiment_script/dcfrag'
sys.path.insert(0,str(folder))
spec=importlib.util.spec_from_file_location('fallback',folder/'truncation_fallback.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def response(text='Answer: long',finish='length',tokens=2000):
    return {'choices':[{'finish_reason':finish,'message':{'content':text}}],'usage':{'completion_tokens':tokens}}


def test_trigger_is_narrow():
    assert m.eligible({'max_tokens':2000},response())
    assert not m.eligible({'max_tokens':2000},response(finish='stop'))
    assert not m.eligible({'max_tokens':2000},response(text='reasoning only'))
    assert not m.eligible({'max_tokens':2000},response(tokens=12))


def test_payload_preserves_budget_and_context():
    req={'messages':[{'role':'user','content':'original context'}],'max_tokens':2000,'temperature':0}
    new=m.retry_payload(req)
    assert new['messages'][:-1]==req['messages'] and len(req['messages'])==1
    assert new['max_tokens']==2000 and new['temperature']==0
    with pytest.raises(ValueError):m.retry_payload(new)


def test_escaping_and_abstention():
    assert m.parse_retry(response('{"answerable":true,"answer":"A \\\"quoted\\\" name"}','stop'))=='A "quoted" name'
    assert m.parse_retry(response('{"answerable":false,"answer":null}','stop'))=='Unknown'
    for text in ('{bad json}', '{"answerable":false,"answer":"text"}', '{"answerable":true,"answer":"x","extra":1}'):
        with pytest.raises((ValueError,KeyError)):m.parse_retry(response(text,'stop'))
    with pytest.raises(ValueError):m.parse_retry(response('{"answerable":false,"answer":null}','length'))
