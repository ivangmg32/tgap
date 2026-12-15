"""Render all 96 measured transaction results in every Laboratory result tab.

Uses the isolated loopback fixture and existing JSON audit results. It makes no
experiment submissions and never touches a real participant workspace.
"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import argparse
parser=argparse.ArgumentParser();parser.add_argument('--results',type=Path,required=True);parser.add_argument('--case');args=parser.parse_args()
folder=args.results
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox'])
 page=browser.new_page(viewport={'width':1500,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8093');page.fill('#username','alice');page.fill('#password','test-alice-pass');page.fill('#captcha-answer','ABC234');page.click('#sign-in');page.wait_for_selector('#shell:not([hidden])');page.wait_for_function('()=>state.catalogue&&state.user');page.evaluate("()=>{location.hash='laboratory';route()}")
 checked=[]
 for file in sorted(folder.glob('*.json')):
  if file.name=='summary.json' or file.name.startswith('browser-'):continue
  if args.case and file.stem!=args.case:continue
  # Reload in small batches without flooding the fixture request limiter.
  if checked and len(checked)%6==0:
   page.reload();page.wait_for_function('()=>state.catalogue&&state.user');page.evaluate("()=>{location.hash='laboratory';route()}")
  result=json.loads(file.read_text())
  page.evaluate("r=>{state.result=r;state.job='local-audit';state.resultTab='figures';renderResults()}",result)
  for tab in ('figures','concepts','network','trajectory','detailed','relationships','cycles','program'):
   print(file.stem,tab,flush=True)
   page.evaluate("tab=>{state.resultTab=tab;renderResults()}",tab)
   assert page.locator('#result-body svg').evaluate_all('(nodes)=>nodes.every(s=>!/NaN|Infinity|undefined/.test(s.outerHTML))'),(file.name,tab,'invalid SVG')
   page.set_viewport_size({'width':390,'height':844})
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(file.name,tab,'mobile overflow')
   page.set_viewport_size({'width':1500,'height':1000})
  assert not errors,errors
  checked.append(file.stem);print(file.stem,flush=True)
 (folder/('browser-'+args.case+'.json' if args.case else 'browser-summary.json')).write_text(json.dumps(dict(cases=checked,views_per_case=8,js_errors=errors),indent=2));assert len(checked)==(1 if args.case else 96)
 browser.close()
