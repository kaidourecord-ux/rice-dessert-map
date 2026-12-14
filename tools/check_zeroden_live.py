#!/usr/bin/env python3
"""제로덴 추가 후 라이브 검증 — 총 77곳, 검색·목록·상세 카드·지도 핀(팝업), 콘솔 에러 0, 모바일 화면 저장."""
import asyncio
import json
import pathlib

from playwright.async_api import async_playwright

URL = "https://kaidourecord-ux.github.io/seoul-rice-dessert-map/"
PHONE = {"width": 390, "height": 844}
UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36")
OUT = pathlib.Path("work/rice-map/shots/send/14-zeroden-added.png")


async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        ctx = await b.new_context(viewport=PHONE, device_scale_factor=2, is_mobile=True,
                                  has_touch=True, user_agent=UA)
        p = await ctx.new_page()
        logs = []
        p.on("console", lambda m: logs.append((m.type, m.text[:300])))
        p.on("pageerror", lambda e: logs.append(("pageerror", str(e)[:300])))
        await p.goto(URL, wait_until="domcontentloaded")
        for _ in range(80):
            if await p.evaluate("() => !document.getElementById('splash')"):
                break
            await p.wait_for_timeout(200)
        await p.wait_for_timeout(4500)

        total = await p.inner_text("#totalCount")
        print("totalCount:", total)
        print("전체 목록 행 수:", await p.evaluate("() => document.querySelectorAll('#shopList .shop-row').length"))

        # 검색
        await p.fill("#shopSearch", "제로덴")
        await p.dispatch_event("#shopSearch", "input")
        await p.wait_for_timeout(800)
        print("filteredLabel:", await p.inner_text("#filteredLabel"))
        rows = await p.evaluate("""() => [...document.querySelectorAll('#shopList .shop-row')]
          .map(e => e.innerText.replace(/\\s+/g, ' ').trim())""")
        print("검색 결과 행:", json.dumps(rows, ensure_ascii=False))

        # 첫 결과 카드 탭 → 지도 이동·팝업·상세
        await p.click("#shopList .shop-row")
        await p.wait_for_timeout(3000)
        detail = await p.inner_text("#detailBox")
        print("detail:", json.dumps(detail.replace("\n", " | ")[:900], ensure_ascii=False))
        popup = await p.evaluate("""() => {
          const c = document.querySelector('.ni-card') || document.querySelector('.leaflet-popup-content');
          return c ? c.innerText.replace(/\\s+/g, ' ').trim() : '';
        }""")
        print("map popup:", json.dumps(popup[:400], ensure_ascii=False))
        print("map mode:", await p.evaluate(
            "() => document.getElementById('naverMap') ? 'naver' : 'leaflet/osm'"))
        print("⚠️ in 목록/상세:", await p.evaluate("""() => {
          const t = document.getElementById('shopList').innerText + document.getElementById('detailBox').innerText;
          return t.includes('⚠️');
        }"""))

        errs = [l for l in logs if l[0] in ("error", "pageerror")]
        print("console errors:", len(errs), json.dumps(errs, ensure_ascii=False)[:800])

        OUT.parent.mkdir(parents=True, exist_ok=True)
        await p.screenshot(path=str(OUT), full_page=True)
        print("saved:", OUT)
        await b.close()


asyncio.run(main())
