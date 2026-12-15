import csv
import io
import json
from copy import deepcopy

import pytest
from sandbox.label_evaluation import evaluate, template


def sample(directed=True):
    return dict(spec=dict(dataset='test'), request_hash='a'*64, meta=dict(source_sha256='b'*64),
                graph=dict(directed=directed), analyses=dict(nodes=dict(rows=[dict(node='a',impact=-3),dict(node='b',impact=1),dict(node='c',impact=1),dict(node='d',impact=0)]),
                edges=dict(rows=[dict(u='a',v='b',impact=-2)]), edge_time=[dict(u='a',v='b',snapshot=0,present=True,impact=-1),dict(u='a',v='b',snapshot=1,present=False,impact=0)]))


def labelled(result, labels):
    rows = list(csv.DictReader(io.StringIO(template(result))))
    for r in rows:
        k=(r['unit'],r['source'],r['target'],r['snapshot'])
        if k in labels:
            r['label']=str(labels[k]);r['evidence']='Expert report reference'
    out=io.StringIO();w=csv.DictWriter(out,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    return out.getvalue()


def test_template_only_measured_and_present():
    rows=list(csv.DictReader(io.StringIO(template(sample()))))
    assert len(rows)==6
    assert all(r['label']==r['evidence']=='' for r in rows)
    assert not any(r['unit']=='edge_time' and r['snapshot']=='1' for r in rows)


def test_ties_and_unknown_labels():
    r=sample();before=deepcopy(r)
    text=labelled(r,{('node','a','',''):1,('node','b','',''):0,('node','c','',''):1,('node','d','',''):0})
    report=evaluate(r,text);m=report['evaluations'][0]
    assert m['average_precision']==pytest.approx(5/6)
    assert m['roc_auc']==pytest.approx(.875)
    assert report['unknown_rows']==2
    assert r==before
    assert report==evaluate(r,text)
    json.dumps(report,allow_nan=False)


def test_single_class_undefined_and_partial_coverage():
    r=sample();m=evaluate(r,labelled(r,{('node','a','',''):1}))['evaluations'][0]
    assert m['average_precision'] is None and m['roc_auc'] is None
    assert m['labelled_measured_fraction']==.25


@pytest.mark.parametrize('bad', ['2','-1','yes'])
def test_invalid_labels(bad):
    r=sample();text=labelled(r,{('node','a','',''):bad})
    with pytest.raises(ValueError,match='label must'):evaluate(r,text)


def test_requires_real_labels_and_evidence():
    r=sample()
    with pytest.raises(ValueError,match='No real labels'):evaluate(r,template(r))
    text=labelled(r,{('node','a','',''):1}).replace('Expert report reference','')
    with pytest.raises(ValueError,match='evidence'):evaluate(r,text)


def test_undirected_reverse_duplicate_and_direction():
    text='unit,source,target,snapshot,label,evidence,request_hash,source_sha256\n'+f'edge,a,b,,1,ref,{"a"*64},{"b"*64}\nedge,b,a,,0,ref,{"a"*64},{"b"*64}\n'
    with pytest.raises(ValueError,match='duplicate'):evaluate(sample(False),text)
    with pytest.raises(ValueError,match='not measured'):evaluate(sample(True),text)


def test_wrong_schema_and_unknown_entity():
    with pytest.raises(ValueError,match='columns'):evaluate(sample(),'unit,label\nnode,1\n')
    with pytest.raises(ValueError,match='not measured'):evaluate(sample(),'unit,source,target,snapshot,label,evidence,request_hash,source_sha256\n'+f'node,z,,,1,ref,{"a"*64},{"b"*64}\n')


def test_cycle_region_rankings_are_separate_and_truncation_is_respected():
    r=sample();r['cycle_analysis']=dict(cycle_regions=dict(truncated=False,max_length=4,kind='test',nodes=[dict(node=n,count=int(n=='a')) for n in ('a','b','c','d')],edges=[]))
    text=labelled(r,{('node','a','',''):1,('node','b','',''):0})
    report=evaluate(r,text)
    assert {e['ranking'] for e in report['evaluations']}=={'absolute_model_occlusion','projection_cycle_participation'}
    assert report['evaluations'][1]['average_precision']==1
    r['cycle_analysis']['cycle_regions']['truncated']=True
    assert len(evaluate(r,text)['evaluations'])==1
