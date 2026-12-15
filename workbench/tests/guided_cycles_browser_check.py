"""Run against tests/serve_test_instance.py only; never against a live study."""
import argparse
from pathlib import Path
from urllib.parse import urlparse
parser=argparse.ArgumentParser()
parser.add_argument('--url',default='http://127.0.0.1:8093')
parser.add_argument('--browser',default='/usr/bin/google-chrome')
parser.add_argument('--output',type=Path,default=Path('/tmp/tgap-guided-cycles-audit'))
args=parser.parse_args()
if urlparse(args.url).hostname not in {'localhost','127.0.0.1'}:raise SystemExit('Use the isolated loopback test fixture.')
args.output.mkdir(parents=True,exist_ok=True)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=args.browser,headless=True,args=['--no-sandbox']);page=b.new_page(viewport={'width':1500,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(args.url);page.fill('#username','admin');page.fill('#password','test-admin-pass');page.fill('#captcha-answer','ABC234');page.click('#sign-in');page.wait_for_selector('#shell:not([hidden])')
 page.goto(args.url+'/#guided');page.wait_for_function('() => document.querySelector("#cx-pre-continue") || document.querySelector("[data-g-scenario=directed-transaction-cycles]")')
 if page.locator('#cx-pre-continue').is_visible():page.locator('#cx-pre-continue').click()
 page.locator('[data-g-scenario="directed-transaction-cycles"]').click()
 page.evaluate('() => gGo(1)');page.locator('#g-graph-mode').wait_for();assert page.input_value('#g-graph-mode')=='directed'
 page.evaluate('() => gGo(4)');page.locator('#g-run').click()
 page.wait_for_selector('#g-cycle-results svg',timeout=180000)
 assert page.evaluate('location.hash')=='#guided'
 assert page.evaluate('G.result.graph.directed') is True
 assert page.evaluate('gResultMatchesConfig()') is True
 assert page.locator('#g-cycle-results svg').count()>=14
 assert page.locator('#g-cycle-before-after svg').count()==1
 assert page.evaluate('state.result') is None, 'Guided rendering must not overwrite Laboratory state'
 assert page.evaluate('gReportHtml().includes("Cycle research")')
 assert page.evaluate('G.result.cycle_analysis.method_version')==2
 (args.output/'report.html').write_text(page.evaluate('gReportHtml()'))
 with page.expect_download() as downloaded:page.locator('#g-cycle-results [data-save-svg]').first.click()
 assert downloaded.value.suggested_filename.endswith('.svg')
 with page.expect_download() as png:page.locator('#g-cycle-results [data-save-png]').first.click()
 png.value.save_as(args.output/'cycles.png')
 assert (args.output/'cycles.png').read_bytes().startswith(b'\x89PNG')
 page.screenshot(path=str(args.output/'directed.png'),full_page=True)
 page.evaluate('() => {G.config.seed=999;G.config.cycle_window_days=30;gGo(5);}')
 assert page.evaluate('gResultMatchesConfig()') is False
 old=page.evaluate('G.job');page.locator('#g-cycle-results [data-figure-mode]').first.select_option('undirected')
 page.wait_for_function('(old) => G.job!==old && !G.running && G.result.graph.directed===false',arg=old,timeout=180000)
 assert page.evaluate('location.hash')=='#guided'
 assert page.evaluate('G.result.spec.seed')==42
 assert page.evaluate('G.result.spec.cycle_window_days')==60
 page.wait_for_selector('#g-cycle-results svg')
 assert page.evaluate('gResultMatchesConfig()') is True
 page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(200)
 assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'mobile overflow'
 assert not errors,errors
 print('User Study scenario, native settings, cycle comparison charts, SVG/HTML export, undirected rerun and isolated Laboratory state passed.')
 b.close()
