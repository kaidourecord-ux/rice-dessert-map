#!/usr/bin/env python3
"""쌀디저트 지도 v28 — 검색창을 필터 아래·지도 위로 올린 뒤 검증

 ① 첫 화면(스크롤 전 390×844)에서 배너·필터·검색창·지도 상단이 한 번에 보임
 ② '제로덴' 입력 → 검색 상태 줄·목록(검색 결과 1곳)·지도 핀이 즉시 필터링
 ③ Enter → 결과 핀에 지도가 맞춰짐(fitFilteredBounds)
 ④ ✕ → 검색어·상태 줄 초기화, 목록 77곳 복귀
 ⑤ 다크 모드에서도 검색창 카드 스타일 유지
 ⑥ 콘솔 오류 0건

사용 예:
  python3 tools/verify_search_top.py --local shots/search-top-local local
  python3 tools/verify_search_top.py https://kaidourecord-ux.github.io/seoul-rice-dessert-map/ shots/search-top-live live
"""
import asyncio
import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.async_api import async_playwright

arg = sys.argv[1] if len(sys.argv) > 1 else "--local"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "shots/search-top")
TAG = sys.argv[3] if len(sys.argv) > 3 else "local"
OUT.mkdir(parents=True, exist_ok=True)

server = None
if arg == "--local":
    ROOT = Path(__file__).resolve().parent.parent
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a, **k: None
    server = ThreadingHTTPServer(("127.0.0.1", 8910), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    URL = "http://127.0.0.1:8910/index.html"
else:
    URL = arg

PHONE = {"width": 390, "height": 844}
UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36")

LAYOUT_JS = """() => {
  const r = el => { if (!el) return null; const b = el.getBoundingClientRect();
    return {top: Math.round(b.top), bottom: Math.round(b.bottom), left: Math.round(b.left),
            right: Math.round(b.right), w: Math.round(b.width), h: Math.round(b.height),
            inView: b.top >= 0 && b.bottom <= window.innerHeight}; };
  const sb = document.querySelector('.search-bar');
  const input = document.getElementById('shopSearch');
  const statusEl = document.getElementById('searchStatus');
  const cs = sb ? getComputedStyle(sb) : null;
  return {
    vh: window.innerHeight,
    scrollY: Math.round(window.scrollY),
    hero: r(document.querySelector('.hero-banner')),
    filters: r(document.querySelector('.filters')),
    searchBox: r(document.getElementById('searchBox')),
    searchBar: r(sb),
    input: r(input),
    mapHeader: r(document.querySelector('.map-header')),
    mapViewport: r(document.getElementById('mapViewport')),
    searchBarBg: cs ? cs.backgroundColor : null,
    searchBarBorder: cs ? cs.borderTopColor : null,
    searchBarRadius: cs ? cs.borderRadius : null,
    searchBarShadow: cs ? cs.boxShadow : null,
    statusHidden: statusEl ? statusEl.hidden : null,
    statusText: statusEl ? statusEl.textContent.trim() : null,
    filteredLabel: document.getElementById('filteredLabel').textContent.trim(),
    rows: document.querySelectorAll('#shopList .shop-row').length,
    pins: document.querySelectorAll('.shop-pin').length,
    clusters: document.querySelectorAll('.cluster-badge').length,
    inputValue: input ? input.value : null,
    clearHidden: document.getElementById('searchClear').hidden,
  };
}"""


async def main():
    errors, pageerrors = [], []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport=PHONE, device_scale_factor=2,
                                        is_mobile=True, has_touch=True, user_agent=UA)
        page = await ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: pageerrors.append(str(e)))

        await page.goto(URL, wait_until="domcontentloaded")
        # 스플래시가 있으면 사라질 때까지 기다립니다.
        try:
            await page.wait_for_selector("#splash", state="detached", timeout=9000)
        except Exception:
            pass
        await page.wait_for_timeout(2600)
        await page.evaluate("window.scrollTo(0, 0)")
        await page.wait_for_timeout(400)

        report = {"url": URL, "tag": TAG, "steps": {}}
        first = await page.evaluate(LAYOUT_JS)
        report["steps"]["first_screen"] = first
        report["checks"] = {
            "search_above_map": (first["searchBox"] and first["mapViewport"]
                                 and first["searchBox"]["bottom"] <= first["mapViewport"]["top"]),
            "search_after_filters": (first["filters"] and first["searchBox"]
                                     and first["filters"]["bottom"] <= first["searchBox"]["top"]),
            "search_visible_no_scroll": bool(first["searchBar"] and first["searchBar"]["inView"]),
            "map_header_visible_no_scroll": bool(first["mapHeader"] and first["mapHeader"]["top"] < first["vh"]),
        }
        await page.screenshot(path=str(OUT / f"{TAG}-01-first-screen.png"))

        # ② 검색
        await page.fill("#shopSearch", "제로덴")
        await page.wait_for_timeout(520)
        typed = await page.evaluate(LAYOUT_JS)
        report["steps"]["typed_jeoroden"] = typed
        report["checks"]["typed_filters_list"] = typed["rows"] == 1 and "1곳" in typed["filteredLabel"]
        report["checks"]["typed_status_shown"] = (not typed["statusHidden"]) and "검색 결과 1곳" in (typed["statusText"] or "")
        report["checks"]["typed_pins_visible"] = (typed["pins"] + typed["clusters"]) >= 1
        report["checks"]["typed_clear_shown"] = typed["clearHidden"] is False
        await page.screenshot(path=str(OUT / f"{TAG}-02-typed-zeroden.png"))

        # ③ Enter → 결과 핀 맞춤
        zoom_before = await page.evaluate(
            "() => { try { return naverMap && !document.getElementById('naverMap').classList.contains('map-engine-hidden')"
            " ? String(naverMap.getZoom()) : (map ? String(map.getZoom()) : null); } catch (e) { return null; } }")
        await page.click("#shopSearch")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(1400)
        zoom_after = await page.evaluate(
            "() => { try { return naverMap && !document.getElementById('naverMap').classList.contains('map-engine-hidden')"
            " ? String(naverMap.getZoom()) : (map ? String(map.getZoom()) : null); } catch (e) { return null; } }")
        report["steps"]["enter_fit"] = {"zoom_before": zoom_before, "zoom_after": zoom_after}
        report["checks"]["enter_fit_changed"] = zoom_before != zoom_after
        await page.screenshot(path=str(OUT / f"{TAG}-03-enter-fit.png"))

        # ④ ✕ 지우기
        await page.click("#searchClear")
        await page.wait_for_timeout(600)
        cleared = await page.evaluate(LAYOUT_JS)
        report["steps"]["cleared"] = cleared
        report["checks"]["clear_resets"] = (cleared["inputValue"] == "" and cleared["statusHidden"] is True
                                            and cleared["rows"] > 1 and cleared["clearHidden"] is True)

        # ⑤ 다크 모드
        await page.click("#themeBtn")
        await page.wait_for_timeout(900)
        await page.evaluate("window.scrollTo(0, 0)")
        await page.wait_for_timeout(300)
        dark = await page.evaluate(LAYOUT_JS)
        report["steps"]["dark"] = dark
        report["checks"]["dark_search_bar_styled"] = bool(
            dark["searchBarBg"] and dark["searchBarBg"] not in ("rgba(0, 0, 0, 0)", "transparent")
            and dark["searchBarRadius"] and dark["searchBarRadius"] != "0px")
        await page.screenshot(path=str(OUT / f"{TAG}-04-dark-first-screen.png"))
        # 다크 + 검색 상태
        await page.fill("#shopSearch", "글루텐")
        await page.wait_for_timeout(520)
        report["steps"]["dark_typed"] = await page.evaluate(
            "() => ({status: document.getElementById('searchStatus').textContent.trim(),"
            " rows: document.querySelectorAll('#shopList .shop-row').length})")
        await page.screenshot(path=str(OUT / f"{TAG}-05-dark-typed.png"))
        await page.click("#searchClear")
        await page.wait_for_timeout(300)
        await page.click("#themeBtn")
        await page.wait_for_timeout(500)

        # ⑥ 모바일에서 지도 상단까지 한눈 확인용: 검색창+지도 상단 잘라내기
        box = await page.evaluate("() => { const b = document.getElementById('searchBox').getBoundingClientRect();"
                                  " const m = document.querySelector('.map-card').getBoundingClientRect();"
                                  " return {x: 0, y: Math.max(0, b.top - 8), width: innerWidth, height: Math.min(innerHeight, m.bottom - b.top + 8)}; }")
        await page.screenshot(path=str(OUT / f"{TAG}-06-search-and-map.png"), clip=box)

        report["console_errors"] = errors
        report["page_errors"] = pageerrors
        report["checks"]["console_errors_zero"] = len(errors) == 0 and len(pageerrors) == 0
        report["all_ok"] = all(report["checks"].values())
        (OUT / f"{TAG}-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        await browser.close()

    if server:
        server.shutdown()
    print(json.dumps({k: report[k] for k in ("tag", "checks", "console_errors", "page_errors", "all_ok")},
                     ensure_ascii=False, indent=2))
    print("상태 줄:", report["steps"].get("typed_jeoroden", {}).get("statusText"))
    print("검색 결과 목록:", report["steps"].get("typed_jeoroden", {}).get("filteredLabel"))
    print("줌:", report["steps"].get("enter_fit"))


asyncio.run(main())
