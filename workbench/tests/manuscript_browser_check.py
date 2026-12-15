"""Loopback-only E2E audit. Synthetic test labels are deleted after verification; never use this CAPTCHA fixture publicly."""
import json,csv,io,time
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT=Path('/tmp/tgap-paper-browser');OUT.mkdir(exist_ok=True)
BOUNDS="""()=>[...document.querySelectorAll('#g-report .figure-canvas >svg')].flatMap(svg=>{const vb=svg.viewBox.baseVal,bad=[];for(const e of svg.querySelectorAll('text,rect,circle,line,polyline')){if(e.closest('defs'))continue;const b=e.getBBox(),m=svg.getCTM().inverse().multiply(e.getCTM());for(const [x,y]of [[b.x,b.y],[b.x+b.width,b.y+b.height]]){const p=new DOMPoint(x,y).matrixTransform(m);if(p.x< -3||p.y< -3||p.x>vb.width+3||p.y>vb.height+3){bad.push({id:svg.parentElement.id,text:e.textContent?.slice(0,100)});break;}}}if(/NaN|Infinity|undefined/.test(svg.outerHTML))bad.push({id:svg.parentElement.id,invalid:true});return bad;})"""
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox']);page=b.new_page(viewport=dict(width=1500,height=1000));errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8093');page.fill('#username','admin');page.fill('#password','test-admin-pass');page.fill('#captcha-answer','ABC234');page.click('#sign-in');page.wait_for_selector('#shell:not([hidden])');page.goto('http://127.0.0.1:8093/#guided');page.wait_for_function('()=>document.querySelector("#cx-pre-continue")||document.querySelector("[data-g-scenario=manuscript-event-tgn]")')
 if page.locator('#cx-pre-continue').is_visible():page.locator('#cx-pre-continue').click()
 page.locator('[data-g-scenario=manuscript-event-tgn]').click()
 for mode in ('directed','undirected'):
  page.evaluate("mode=>{G.config.graph_mode=mode;gGo(1)}",mode)
  assert page.locator('#g-cycle-protocol').input_value()=='manuscript_v3',page.evaluate('({protocol:G.config.cycle_protocol,step:G.step,html:document.querySelector("#g-cycle-protocol").outerHTML})')
  page.evaluate('gGo(4)');page.locator('#g-run').click();page.wait_for_function('()=>!G.running&&(G.result||G.error)',timeout=500000)
  assert not page.evaluate('G.error'),page.evaluate('G.error')
  result=page.evaluate('G.result');job=page.evaluate('G.job');assert result['spec']['model']=='transaction_tgn';assert result['spec']['graph_mode']==mode;assert result['cycle_analysis']['method_version']==3
  assert not result['guided']['stage_errors'],result['guided']['stage_errors']
  assert page.locator('#g-paper-results').inner_text().strip();assert page.locator('#g-learned-results').is_visible()
  page.wait_for_function('()=>document.querySelector("#g-expert-label-results").innerText.includes("No expert labels")')
  page.evaluate("()=>{document.querySelectorAll('#g-report details').forEach(d=>d.open=true);gWireResultsInner()}")
  bad=page.evaluate(BOUNDS);assert not bad,bad
  folder=OUT/mode;folder.mkdir(exist_ok=True)
  page.locator('#g-learned-results').screenshot(path=str(folder/'neural-model.png'))
  page.locator('#g-paper-results').screenshot(path=str(folder/'explanation-evaluation.png'))
  base=f'http://127.0.0.1:8093/api/guided/experiments/{job}'
  response=page.request.get(base+'/labels/template');assert response.ok
  rows=list(csv.DictReader(io.StringIO(response.text())));assert rows
  # Fake evidence exists only in this isolated browser-test account, and is deleted below.
  for i,r in enumerate(rows[:4]):r.update(label=str(i%2),evidence='SYNTHETIC BROWSER TEST ONLY; NOT REAL MANIPULATION EVIDENCE')
  stream=io.StringIO();w=csv.DictWriter(stream,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
  file=folder/'synthetic-test-labels.csv';file.write_text(stream.getvalue());page.set_input_files('#g-label-file',str(file));page.click('#g-label-upload');page.wait_for_function('()=>document.querySelector("#g-label-message").innerText.includes("saved and evaluated")')
  page.wait_for_selector('[data-label-json]');assert page.locator('[data-label-json]').count()==1
  with page.expect_download() as downloaded:page.locator('[data-label-json]').click()
  downloaded.value.save_as(folder/'synthetic-test-evaluation.json')
  for kind in ('json','csv'):
   response=page.request.get(base+'/download/'+kind);assert response.ok;(folder/('with-test-labels.'+kind)).write_bytes(response.body())
  assert len(json.loads((folder/'with-test-labels.json').read_text())['posthoc_label_evaluations'])==1
  page.locator('[data-label-delete]').click();page.wait_for_function('()=>document.querySelector("#g-expert-label-results").innerText.includes("No expert labels")')
  assert page.request.get(base+'/labels').json()==[]
  page.set_viewport_size(dict(width=390,height=844));assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),mode
  page.locator('#g-sec-labels').screenshot(path=str(folder/'labels-mobile.png'));page.set_viewport_size(dict(width=1500,height=1000))
  html=page.evaluate('gReportHtml()');assert 'Intensity-holdout response' in html and 'No expert labels' in html;(folder/'report.html').write_text(html)
  # Export one newly added figure through the existing tools.
  target=page.locator('[data-save-svg="g-paper-deletion"]')
  if target.count():
   with page.expect_download() as downloaded:target.click()
   downloaded.value.save_as(folder/'deletion.svg')
  print('protocol after exports',page.evaluate('G.config.cycle_protocol'),flush=True)
  print(json.dumps(dict(mode=mode,job=job,seconds=result['guided']['seconds'],charts=page.locator('#g-report .figure-canvas').count(),js_errors=errors)),flush=True)
 assert not errors,errors
 b.close()
