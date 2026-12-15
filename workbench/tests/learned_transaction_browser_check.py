"""Loopback-only learned predictor study, graph-mode, figure and export audit."""
import argparse
import csv
import io
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=Path('/tmp/tgap-learned-browser'));parser.add_argument('--full',action='store_true');parser.add_argument('--lab-only',action='store_true');parser.add_argument('--resume',action='store_true');args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
BOUNDS="""()=>[...document.querySelectorAll('#g-report .figure-canvas >svg')].flatMap(svg=>{const vb=svg.viewBox.baseVal,bad=[];for(const e of svg.querySelectorAll('text,rect,circle,line,polyline')){if(e.closest('defs'))continue;const b=e.getBBox(),m=svg.getCTM().inverse().multiply(e.getCTM());for(const [x,y]of [[b.x,b.y],[b.x+b.width,b.y+b.height]]){const p=new DOMPoint(x,y).matrixTransform(m);if(p.x< -3||p.y< -3||p.x>vb.width+3||p.y>vb.height+3){bad.push({id:svg.parentElement.id,text:e.textContent?.slice(0,100)});break;}}}if(/NaN|Infinity|undefined/.test(svg.outerHTML))bad.push({id:svg.parentElement.id,invalid:true});return bad;})"""
summary=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox']);page=b.new_page(viewport={'width':1500,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8093');page.fill('#username','admin');page.fill('#password','test-admin-pass');page.fill('#captcha-answer','ABC234');page.click('#sign-in');page.wait_for_selector('#shell:not([hidden])');page.goto('http://127.0.0.1:8093/#guided');page.wait_for_function('()=>document.querySelector("#cx-pre-continue")||document.querySelector("[data-g-scenario=learned-transaction-cycles]")')
 if page.locator('#cx-pre-continue').is_visible():page.locator('#cx-pre-continue').click()
 page.locator('[data-g-scenario=learned-transaction-cycles]').click();page.evaluate('gGo(2)');page.wait_for_function('()=>G.preview&&!G.preview.loading')
 assert page.locator('[name=g-model][value=transaction_light]').is_checked();assert page.locator('#g-target').is_disabled()
 assert not page.evaluate('G.preview.error')
 for mode in (() if args.lab_only else ('directed','undirected')):
  old=page.evaluate('G.job')
  page.evaluate("({mode,full})=>{G.config.graph_mode=mode;if(full){G.config.sweep.models=G.cat.models.filter(m=>!m.datasets||m.datasets.includes(G.config.dataset)).map(m=>m.id);G.config.sweep.concepts=G.cat.concepts.map(c=>c.id);G.config.sweep.matched=true;}gGo(4)}",dict(mode=mode,full=args.full))
  reuse=page.evaluate("async full=>{const jobs=await api('/experiments');return jobs.find(j=>j.kind==='guided'&&j.status==='complete'&&j.spec.model==='transaction_light'&&j.spec.graph_mode===G.config.graph_mode&&j.spec.concept===G.config.concept&&j.spec.direction===G.config.direction&&j.spec.sweep.models.length===(full?7:3));}",args.full) if args.resume else None
  if reuse:
   page.evaluate("async id=>{const j=await api('/guided/experiments/'+id);G.result=j.result;G.job=id;G.config={...j.result.guided.spec};delete G.config.transformations;G.step=5;gRender()}",reuse['id'])
  else:
   page.locator('#g-run').click();page.wait_for_function('(old)=>!G.running&&(G.job!==old||G.error)',arg=old,timeout=300000)
  assert not page.evaluate('G.error'),page.evaluate('G.error')
  result=page.evaluate('G.result');assert not result['guided']['stage_errors'],result['guided']['stage_errors'];assert result['learned_model']['directed']==(mode=='directed')
  assert result['meta']['retained_events']==6100;assert result['meta']['future_events_excluded'];assert page.evaluate('state.result===null')
  assert page.locator('#g-learned-results').is_visible()
  page.evaluate("()=>{document.querySelectorAll('#g-report details').forEach(d=>d.open=true);gWireResultsInner()}")
  bad=page.evaluate(BOUNDS);assert not bad,bad
  folder=args.output/mode;folder.mkdir(exist_ok=True)
  page.locator('#g-learned-results').screenshot(path=str(folder/'model-evaluation.png'))
  with page.expect_download() as downloaded:page.locator('[data-g-svg="g-learned-evaluation"]').click()
  downloaded.value.save_as(folder/'model-evaluation.svg')
  with page.expect_download() as downloaded:page.locator('[data-g-png="g-learned-evaluation"]').click()
  downloaded.value.save_as(folder/'model-evaluation-chart.png')
  page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.set_viewport_size({'width':1500,'height':1000})
  (folder/'report.html').write_text(page.evaluate('gReportHtml()'))
  job=page.evaluate('G.job')
  for kind in ('json','csv'):
   response=page.request.get(f'http://127.0.0.1:8093/api/guided/experiments/{job}/download/{kind}');assert response.ok; (folder/('measurements.'+kind)).write_bytes(response.body())
  rows=list(csv.DictReader(io.StringIO((folder/'measurements.csv').read_text())));assert {'trained_protocol','model_evaluation','model_coefficients'}<={r['stage'] for r in rows}
  summary.append(dict(mode=mode,seconds=result['guided']['seconds'],models=len(result['guided']['matrix']['models']),matrix_rows=len(result['guided']['matrix']['rows']),charts=page.locator('#g-report .figure-canvas').count(),baseline=result['baseline']))
  print(json.dumps(summary[-1]),flush=True)
 if not args.full:
  # The same frozen model also renders through the ordinary Laboratory tools.
  for mode in ('directed','undirected'):
   job=page.evaluate("async mode=>{const all=await api('/experiments');let j=all.find(j=>j.kind==='lab'&&j.status==='complete'&&j.spec.model==='transaction_light'&&j.spec.graph_mode===mode);if(!j)j=await api('/experiments',{method:'POST',body:JSON.stringify({dataset:'ethereum_bytom',model:'transaction_light',graph_mode:mode,transformations:['cycle_projection','cycle_sequential','cycle_window'],delta:.1,seed:42,custom_code:''})});return j.id}",mode)
   deadline=time.monotonic()+120
   while True:
    response=page.request.get('http://127.0.0.1:8093/api/experiments/'+job);assert response.ok,response.text();j=response.json()
    if j['status']=='complete':break
    assert j['status']!='failed',j['error'];assert time.monotonic()<deadline,'Laboratory timeout';time.sleep(.4)
   page.evaluate("({j,job})=>{state.result=j.result;state.job=job}",dict(j=j,job=job))
   page.evaluate("()=>{location.hash='laboratory';route();renderResults()}")
   for tab in ('figures','concepts','network','trajectory','detailed','relationships','cycles','program'):
    page.evaluate("tab=>{state.resultTab=tab;renderResults()}",tab)
    assert len(page.locator('#result-body').inner_text())>30,(mode,tab,'empty output')
    if tab=='concepts':assert page.locator('#result-body .concept-result').count()==3
    elif tab!='program':assert page.locator('#result-body svg, #result-body table').count()>0,(mode,tab,'empty chart')
    if tab=='cycles':assert page.locator('#learned-evaluation').is_visible()
    assert page.locator('#result-body svg').evaluate_all('(nodes)=>nodes.every(s=>!/NaN|Infinity|undefined/.test(s.outerHTML))'),(mode,tab)
    page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(mode,tab);page.set_viewport_size({'width':1500,'height':1000})
   print('Laboratory',mode,'all tabs passed',flush=True)
 assert not errors,errors
 (args.output/'summary.json').write_text(json.dumps(dict(cases=summary,js_errors=errors),indent=2));b.close()
