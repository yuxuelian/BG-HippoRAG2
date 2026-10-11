"""Offline metrics invariants; no model or frozen index access."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experiment/experiment_script/dcfrag'))
from analyze_dcd_candidates import analyze
from offline_analysis_common import evidence,hop
from paired_statistics import holm,binary_test,bootstrap_delta
import numpy as np
from run_candidate_processing_controls import rrf_order
from run_dcd_sensitivity import merge_variant,VARIANTS
from audit_baseline_comparability import flatten
from run_sef_fallback_control import choose_keys


def test_dcd_same_snapshot_and_sources():
    native=[f'n{i}' for i in range(30)];dense=['n0','d0']+[f'd{i}' for i in range(1,9)]
    merged=list(dict.fromkeys(native[:10]+dense))
    row={'query_id':'q','config':{'dcd_enabled':True},'candidate_passage_keys':native,'graph_top10_passage_keys':native[:10],
         'dense_candidate_top30_passage_keys':dense,'dense_rerank_top10_passage_keys':dense,'merged_passage_keys':merged}
    summary,items=analyze([row],{'q':{'n0','n1','d0','missing'}})
    assert summary['gold_passage_source_counts']=={'Both':1,'NativeOnly':1,'DenseOnly':1,'Neither':1}
    assert items[0]['metrics']['native_matched']['unique_count']==len(merged)
    assert items[0]['metrics']['dcd_merged']['evidence_recall']==.75


def test_hops_and_metrics():
    assert hop('4hop3__1_2_3_4')==4 and hop('3hop2__1_2_3')==3
    assert evidence(['a','a'],{'a','b'})['evidence_recall']==.5
    assert evidence(['a','b'],{'a','b'})['fcr']==1


def test_rrf_retains_all_candidates():
    keys=['native','both','dense']
    result=rrf_order(keys,['both','native'],['both','dense'])
    assert result[0]=='both' and set(result)==set(keys) and len(result)==3
    assert rrf_order(['a','b'],['a'],['b'])==['a','b']


def test_sensitivity_uses_real_windows_and_quotas():
    native=[f'n{i}' for i in range(30)];raw=[f'd{i}' for i in range(50)]
    assert (10,50,10) in VARIANTS
    ns,ds,merged=merge_variant(native,raw,list(reversed(range(50))),5,15)
    assert len(ns)==5 and len(ds)==15 and len(merged)==20 and ds[0]=='d49'
    try:merge_variant(native,raw,[0]*50,10,10);raise AssertionError('duplicate indices accepted')
    except ValueError:pass


def test_manifest_flatten_explicit_paths():
    assert flatten({'model':{'qa':'bert'},'budget':20})=={'model.qa':'bert','budget':20}


def test_fallback_control_allows_question_only_without_inventing_evidence():
    row={'sef_scores':[{'passage_key':'a','label':0,'probability':.1},{'passage_key':'b','label':0,'probability':.15}]}
    assert choose_keys(row,False)==[] and choose_keys(row,True)==['b']
    row['sef_scores'][0]['label']=1
    assert choose_keys(row,False)==['a'] and choose_keys(row,True)==['a']


def test_paired_stats():
    assert holm([.01,.04,.03])==[.03,.06,.06]
    assert binary_test([1,1],[0,0])['lost']==2
    assert binary_test([1,0],[1,0])['p']==1
    assert bootstrap_delta(np.zeros(10),42,100)==[0.,0.]
