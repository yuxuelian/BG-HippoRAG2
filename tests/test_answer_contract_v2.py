import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('answer_v2',Path(__file__).resolve().parents[1]/'experiment/sef-budget-controls/answer_contract_v2.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def test_normal_answer_and_abstention():
    assert m.extract_answer('Answer: Unknown',{'finish_reason':'stop'})[0]=='Unknown'
    assert m.extract_answer('Answer: Lisbon, Portugal',{'finish_reason':'stop'})[0]=='Lisbon, Portugal'


@pytest.mark.parametrize('text,reason',[('Answer: Lisbon','length'),('Answer: Lisbon\nWait, I reconsider','stop'),('Lisbon','stop'),('Answer: '+'word '*13,'stop'),('Answer: Unknown. Not provided','stop'),('Answer: <think>Lisbon','stop')])
def test_rejects_truncation_and_noncompliance(text,reason):
    with pytest.raises(ValueError):m.extract_answer(text,{'finish_reason':reason})
