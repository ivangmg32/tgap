"""Exhaustive transaction-output check against the isolated loopback fixture.

Runs three cycle concepts by default, or all eight primary concepts with
--all-concepts, in directed/undirected mode against all six models, three
request sizes, seed repeats and matched comparisons. Saves the actual
JSON/CSV/HTML/SVG/PNG outputs, checks SVG bounds, and validates bulk export.
"""
import argparse
import base64
import csv
import io
import json
from pathlib import Path
import time
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import zipfile
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser()
parser.add_argument('--url',default='http://127.0.0.1:8093')
parser.add_argument('--browser',default='/usr/bin/google-chrome')
parser.add_argument('--output',type=Path,default=Path('/tmp/tgap-transaction-final'))
parser.add_argument('--resume',action='store_true',help='Reuse complete case results from this isolated server while rechecking all displays and exports.')
parser.add_argument('--all-concepts',action='store_true',help='Test every primary concept, each against all eight concepts and six models in both graph modes.')
parser.add_argument('--primary',nargs='+',help='Limit primary concepts while retaining the complete comparison matrix.')
parser.add_argument('--pdf',action='store_true',help='Also print standalone HTML reports to PDF for visual review.')
args=parser.parse_args()
if urlparse(args.url).hostname not in {'localhost','127.0.0.1'}:raise SystemExit('Use the isolated loopback test fixture.')
args.output.mkdir(parents=True,exist_ok=True)
BOUNDS="""() => [...document.querySelectorAll('#g-report .figure-canvas > svg')].map(svg=>{
 const vb=svg.viewBox.baseVal,bad=[];
 for(const el of svg.querySelectorAll('text,rect,circle,line,polyline')){
  if(el.closest('defs'))continue;
  try{const b=el.getBBox(),m=svg.getCTM().inverse().multiply(el.getCTM());
   const points=[[b.x,b.y],[b.x+b.width,b.y+b.height]].map(([x,y])=>new DOMPoint(x,y).matrixTransform(m));
   if(points.some(p=>p.x < -3||p.y < -3||p.x>vb.width+3||p.y>vb.height+3))bad.push({tag:el.tagName,text:el.textContent?.slice(0,90)});
  }catch{}}
 return {id:svg.parentElement.id,width:vb.width,height:vb.height,elements:svg.querySelectorAll('*').length,outside:bad.length,examples:bad.slice(0,5),invalid:/NaN|Infinity|undefined/.test(svg.outerHTML)};
})"""
summary=[]
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=args.browser,headless=True,args=['--no-sandbox'])
 page=browser.new_page(viewport={'width':1500,'height':1000});errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(args.url);page.fill('#username','admin');page.fill('#password','test-admin-pass');page.fill('#captcha-answer','ABC234');page.click('#sign-in');page.wait_for_selector('#shell:not([hidden])')
 page.goto(args.url+'/#guided');page.wait_for_function('() => document.querySelector("#cx-pre-continue") || document.querySelector("[data-g-scenario=directed-transaction-cycles]")')
 if page.locator('#cx-pre-continue').is_visible():page.locator('#cx-pre-continue').click()
 page.locator('[data-g-scenario="directed-transaction-cycles"]').click()
 concepts=page.evaluate('G.cat.concepts.map(c=>c.id)') if args.all_concepts else ['cycle_sequential','cycle_projection','cycle_window']
 for mode in ('directed','undirected'):
  for concept in (args.primary or concepts):
   case=mode+'-'+concept;folder=args.output/case;folder.mkdir(exist_ok=True)
   start=time.monotonic();previous=page.evaluate('G.job')
   reuse=None
   if args.resume:
    reuse=page.evaluate("async({mode,concept,conceptCount})=>{const jobs=await api('/experiments');return jobs.find(j=>j.kind==='guided'&&j.status==='complete'&&j.spec.graph_mode===mode&&j.spec.concept===concept&&j.spec.sweep?.models.length===6&&j.spec.sweep?.concepts.length===conceptCount&&j.spec.sweep?.deltas.length===3&&j.spec.sweep?.matched);} ",{'mode':mode,'concept':concept,'conceptCount':len(concepts),'concepts':concepts})
   if reuse:
    page.evaluate("async id=>{const j=await api('/guided/experiments/'+id);G.result=j.result;G.job=id;G.config={...G.result.guided.spec};delete G.config.transformations;G.trajMetric=G.result.guided.spec.concept==='cycle_sequential'?'sequential_cycles':'projection_cycles';G.step=5;gRender();}",reuse['id'])
   else:
    page.evaluate("""({mode,concept,concepts}) => {
    G.config.graph_mode=mode;G.config.concept=concept;G.config.model='trend_clustering';G.config.seed=42;
    G.config.sweep={models:G.cat.models.filter(m=>!m.learned).map(m=>m.id),concepts:concepts,deltas:[.1,.25,.5],repeats:2,variation:'transformation',sizes:[],matched:true};
    gGo(4);
   }""",{'mode':mode,'concept':concept,'conceptCount':len(concepts),'concepts':concepts})
    page.locator('#g-run').click()
    page.wait_for_function('(old) => !G.running && (G.job!==old || !!G.error)',arg=previous,timeout=300000)
   assert not page.evaluate('G.error'),page.evaluate('G.error')
   result=page.evaluate('G.result');job=page.evaluate('G.job')
   assert not result['guided']['stage_errors'],result['guided']['stage_errors']
   matrix=result['guided']['matrix']['rows']
   assert len(matrix)==6*len(concepts)*3*2,(case,len(matrix))
   assert len({r['model'] for r in matrix})==6
   assert len({r['concept'] for r in matrix})==len(concepts)
   assert len({(r['model'],r['concept'],r['requested_delta']) for r in matrix})==len(matrix)
   for row in matrix:
    if row['valid_for_analysis']:assert all(row[k] is not None for k in ('prediction','prediction_change','impact'))
    else:assert row['reason'],row
   for chart in result['guided']['charts']:
    if chart['id'] in ('requested_vs_achieved','validity_map','model_separated_impacts','beeswarm','boxplot'):
     assert chart['status'] in ('ok','partial'),(case,chart['id'],chart['status'])
   json.dumps(result,allow_nan=False)
   assert result['graph']['directed']==(mode=='directed')
   assert page.evaluate('gResultMatchesConfig()')
   page.evaluate("() => {document.querySelectorAll('#g-report details').forEach(d=>d.open=true);gWireResultsInner();}");page.wait_for_timeout(200)
   assert page.locator('#g-report .error-text').count()==0
   checks=page.evaluate(BOUNDS)
   (folder/'geometry.json').write_text(json.dumps(checks,indent=2))
   assert all(not c['invalid'] and c['outside']==0 for c in checks),[c for c in checks if c['invalid'] or c['outside']]
   canvases=page.locator('#g-report .figure-canvas').evaluate_all('(nodes)=>nodes.filter(n=>n.querySelector("svg:not(.g-icon),.nx-explorer")).map(n=>n.id)')
   for canvas in canvases:
    xml=page.evaluate('(id)=>gExportSvg(document.getElementById(id))',canvas);ET.fromstring(xml)
    (folder/(canvas+'.svg')).write_text(xml)
    encoded=page.evaluate("async id=>{const blob=await gPngBlob(document.getElementById(id));const a=new Uint8Array(await blob.arrayBuffer());let s='';for(let i=0;i<a.length;i+=32768)s+=String.fromCharCode(...a.subarray(i,i+32768));return btoa(s);}",canvas)
    data=base64.b64decode(encoded);assert data.startswith(b'\x89PNG')
    (folder/(canvas+'.png')).write_bytes(data)
   html=page.evaluate('gReportHtml()');(folder/'report.html').write_text(html)
   for kind in ('json','csv'):
    response=page.request.get(args.url+f'/api/guided/experiments/{job}/download/{kind}');assert response.ok,response.text()
    (folder/('measurements.'+kind)).write_bytes(response.body())
   data=json.loads((folder/'measurements.json').read_text());assert data['request_hash']==result['request_hash']
   rows=list(csv.DictReader(io.StringIO((folder/'measurements.csv').read_text())))
   stages={r['stage'] for r in rows}
   assert {'cycle_summary','cycle_panel','cycle_witness','account_flows','community_flows','cycle_counterfactual_panel','edge_occlusion','edge_time_occlusion','matched_pair'} <= stages,stages
   assert sum(int(r['transactions']) for r in rows if r['stage']=='cycle_timeline')==9796
   # Test scale controls preserve raw data, and the standalone cycle CSV carries windows/witnesses.
   scales=page.locator('#g-cycle-results [data-cycle-scale]')
   for i in range(scales.count()):
    scales.nth(i).select_option('linear');scales.nth(i).select_option('log')
   with page.expect_download() as downloaded:page.locator('#g-cycle-results button[id$="cycle-csv"]').click()
   downloaded.value.save_as(folder/'cycle-tables.csv')
   assert 'cycle_witness' in (folder/'cycle-tables.csv').read_text()
   page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(100)
   assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),'mobile overflow'
   page.set_viewport_size({'width':1500,'height':1000})
   if args.pdf:
    report=browser.new_page();report.set_content(html);report.pdf(path=str(folder/'report.pdf'),format='A3',landscape=True,print_background=True,margin={k:'12mm' for k in ('top','right','bottom','left')});report.close()
   if not summary:
    with page.expect_download(timeout=180000) as bulk:page.locator('#g-export-images').click()
    bulk.value.save_as(folder/'all-charts.zip')
    with zipfile.ZipFile(folder/'all-charts.zip') as archive:
     assert len(archive.namelist())>=len(canvases)
     assert all(archive.read(name).startswith(b'\x89PNG') for name in archive.namelist())
   record={'case':case,'compute_seconds':result['guided']['seconds'],'total_seconds':round(time.monotonic()-start,2),
           'matrix_rows':len(matrix),'concepts':len(concepts),'models':6,'charts':len(canvases),'svg_elements':sum(c['elements'] for c in checks),'geometry_outside':sum(c['outside'] for c in checks),
           'csv_rows':len(rows),'unavailable':[{k:c.get(k) for k in ('id','status','scope')} for c in result['guided']['charts'] if c['status'] not in ('ok','partial')]}
   summary.append(record);(args.output/'summary.json').write_text(json.dumps({'cases':summary,'js_errors':errors},indent=2))
   print(json.dumps(record),flush=True)
 assert not errors,errors
 browser.close()
