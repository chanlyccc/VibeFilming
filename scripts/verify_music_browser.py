"""Browser interaction and responsive QA; optional playwright dependency."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/music_studio/qa';OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chromium')
    page=browser.new_page(viewport={'width':1440,'height':1080},device_scale_factor=1)
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8770/',wait_until='networkidle')
    page.locator('#demo').click();page.wait_for_function("document.querySelector('#status').textContent.includes('演示项目已载入')")
    page.locator('#plan').click();page.wait_for_function("document.querySelector('#status').textContent.includes('导演计划已生成')")
    assert page.locator('.scene').count()==4
    page.screenshot(path=str(OUT/'workbench-desktop.png'),full_page=True)
    with page.expect_download() as download:page.locator('#downloadPlan').click()
    assert download.value.suggested_filename=='director_plan.json'
    page.locator('#bpm').fill('128');page.locator('#offset').fill('0.12');page.locator('#calibrate').click()
    page.wait_for_function("document.querySelector('#status').textContent.includes('节拍校正已应用')",timeout=90000)
    page.locator('#render').click()
    page.wait_for_function("document.querySelector('#status').textContent.includes('成片已导出')",timeout=120000)
    assert page.locator('#downloadVideo').is_visible()
    page.locator('#preview').evaluate('(v)=>v.play()')
    page.wait_for_function("document.querySelector('#preview').currentTime>0")
    page.locator('#preview').evaluate('(v)=>v.pause()')
    page.goto('http://127.0.0.1:8770/case.html',wait_until='networkidle')
    for video in page.locator('video').all():
        video.evaluate('(v)=>v.load()')
    page.wait_for_function("[...document.querySelectorAll('video')].every(v=>v.readyState>=1 && !v.error)")
    page.screenshot(path=str(OUT/'case-desktop.png'),full_page=True)
    for url in ['http://127.0.0.1:8770/','http://127.0.0.1:8770/case.html']:
        page.set_viewport_size({'width':390,'height':844});page.goto(url,wait_until='networkidle')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),url
        page.screenshot(path=str(OUT/('case-mobile.png' if 'case' in url else 'workbench-mobile.png')),full_page=True)
    assert not errors,errors
    report={'browser':'Chromium','desktop':'1440×1080','mobile':'390×844','load_demo':True,'plan_generation':True,'plan_download':True,'calibrate':True,'render':True,'play_export':True,'three_showcase_videos_load':True,'horizontal_overflow':False,'page_errors':errors}
    (OUT/'browser_check.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2));browser.close()
