"""Check the real stylesheet order and isolate airline accents from operational cues."""
from pathlib import Path
import re

from playwright.sync_api import sync_playwright

STATIC = Path(__file__).resolve().parents[1] / "static"
PALETTE = """
:root {
  --brand:#006660; --brand-wash:#daf5f2;
  --action:#005887; --action-hover:#003f62; --action-wash:#dceffa;
  --nav-active:#007069; --nav-active-bg:rgba(0,112,105,.16);
  --nav-menu-active:#005887; --nav-menu-wash:#dceffa;
}
"""
SAMPLE = """
<header><a class="brand">Airline</a></header>
<button class="btn">Continue</button>
<div class="board-tabs"><button aria-selected="true">Current</button></div>
<section>
<button class="waybill mb-card" data-priority="Critical" aria-selected="true"><i class="tab"></i></button>
<button class="waybill" data-priority="High"><i class="tab"></i></button>
<div class="notice err"></div><div class="notice"></div><button class="btn danger">Delete</button>
<div class="mx-item grounding"></div><div class="mx-item"></div><div class="mx-item cleared"></div>
<div class="ls-dg"></div><div class="ls-status bad"></div>
<div class="b-Failed"></div><div class="b-Delivered late"></div><div class="b-Delivered"></div>
<div id="fuelResult">Estimate</div>
<div id="staffRoot"><div class="staff-tabs"><button role="tab" aria-selected="true">Staff</button></div></div>
</section>
"""


def snapshot(page):
    return page.evaluate("""() => [...document.querySelectorAll('section *')].map(el => {
        const s = getComputedStyle(el);
        return [s.color, s.backgroundColor, s.backgroundImage, s.borderLeftColor,
                s.borderBottomColor, s.boxShadow, s.outline];
    })""")


def check(page, design, theme):
    page.set_content(f'<html data-design="{design}" data-theme="{theme}"><body>{SAMPLE}</body></html>')
    shell = (STATIC / 'index.html').read_text(encoding='utf-8')
    for path in re.findall(r'<link rel="stylesheet" href="/static/([^"?]+\.css)', shell):
        page.add_style_tag(path=STATIC / path)
    page.keyboard.press("Tab")
    red = "rgb(200, 0, 0)"

    def color(selector, prop):
        return page.locator(selector).evaluate("(el, key) => getComputedStyle(el)[key]", prop)

    primary = "button.btn:not(.danger)"
    ring = color(primary, "outline")
    assert "rgb(242, 169, 0)" in ring and "solid" in ring
    page.locator(".mb-card").focus()
    assert color(".mb-card", "outlineColor") == red
    assert color(".mb-card .tab", "backgroundColor") == red
    assert color(".grounding", "borderLeftColor") == red
    assert color(".err", "backgroundColor") == (
        "rgb(58, 30, 33)" if theme == "dark" else "rgb(251, 234, 234)")
    brand = "header" if design == "classic" else ".brand"
    assert color(brand, "backgroundColor") == color(primary, "backgroundColor") == red
    assert color(".board-tabs button", "borderBottomColor") == red
    focused = snapshot(page)
    page.add_style_tag(content=PALETTE)
    assert focused == snapshot(page), (design, theme)
    assert color(brand, "backgroundColor") == "rgb(0, 102, 96)"
    assert color(primary, "backgroundColor") == "rgb(0, 88, 135)"
    assert color(".board-tabs button", "borderBottomColor") == "rgb(0, 112, 105)"
    page.locator(primary).focus()
    assert color(primary, "outline") == ring
    page.add_style_tag(content=":root{--header-bg:#373b3e;--header-fg:#eeeeee;--accent-text:#f3b570;"
                               "--outline-fg:#f3b570;--outline-border:#d36e03;--decor-progress:#d36e03}")
    assert color(brand, "backgroundColor") == "rgb(55, 59, 62)"
    page.locator(".mb-card").focus()
    assert focused == snapshot(page)
    page.evaluate("""() => document.body.insertAdjacentHTML('beforeend',
        '<button class="btn ghost">Back</button><div class="start-meter"><i></i></div><div class="kicker">Next</div>')""")
    assert color(".btn.ghost", "color") == "rgb(243, 181, 112)"
    assert color(".btn.ghost", "borderLeftColor") == "rgb(211, 110, 3)"
    assert color(".start-meter i", "backgroundColor") == "rgb(211, 110, 3)"
    assert color("div.kicker", "color") == "rgb(243, 181, 112)"


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page()
        page.route("**/*", lambda route: route.abort())
        for design in ("classic", "loadsheet"):
            for theme in ("light", "dark"):
                check(page, design, theme)
                print("ok", design, theme)
        browser.close()
