"""Exercise every supplied transaction concept/model/mode including local outputs.

Run from the checkout with PYTHONPATH=workbench. Output files are audit artifacts,
not participant records. This does not start or contact a deployed service.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor,as_completed
import json
from pathlib import Path
import shutil
import tempfile
from sandbox.engine import execute,MODELS,TRANSFORMS

ROOT=Path(__file__).resolve().parents[2]


def check(case):
    mode,concept,model,output=case
    with tempfile.TemporaryDirectory(prefix='tgap-eight-models-') as tmp:
        data=Path(tmp);(data/'datasets').mkdir()
        shutil.copyfile(ROOT/'workbench/fixtures/ethereum_bytom.json',data/'datasets/ethereum_bytom.json')
        result=execute(dict(dataset='ethereum_bytom',model=model,transformations=[concept],graph_mode=mode,
                            delta=.1,seed=42,custom_code=''),ROOT,data)
    assert result['graph']['directed']==(mode=='directed')
    assert len(result['rows'])==2
    for row in result['rows']:
        if row['valid_for_analysis']:
            assert all(row[k] is not None for k in ('prediction','prediction_change','impact'))
        else:assert row['reason'],row
    assert sum(t['transactions'] for t in result['cycle_analysis']['timeline'])==9796
    assert result['summary']['nodes']==100
    encoded=json.dumps(result,allow_nan=False)
    name=f'{mode}-{concept}-{model}'
    (Path(output)/(name+'.json')).write_text(encoded)
    return dict(case=name,seconds=result['seconds'],valid_rows=result['summary']['valid_rows'],
                statuses=dict(Counter(r['status'] for r in result['rows'])))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--workers',type=int,default=2)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    cases=[(mode,concept,model,str(args.output)) for mode in ('directed','undirected') for concept in TRANSFORMS for model in MODELS]
    results=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for future in as_completed([pool.submit(check,c) for c in cases]):
            record=future.result();results.append(record);print(json.dumps(record),flush=True)
    assert len(results)==96
    (args.output/'summary.json').write_text(json.dumps(sorted(results,key=lambda r:r['case']),indent=2))

if __name__=='__main__':main()
