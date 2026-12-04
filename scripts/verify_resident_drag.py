"""Exercise resident placement and meters with a disposable local save in Chromium.

Start the archive locally and pass the save editor URL and a save with two
occupied permanent houses. Research uploads are intercepted during the test.
Requires the Python Playwright package.
"""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


def open_editor(context, url, save):
    context.route("**/*", lambda route: route.continue_() if route.request.method in
                  ("GET", "HEAD", "OPTIONS") else route.abort())
    page = context.new_page()
    page.goto(url)
    page.locator("input[type=file]").set_input_files(str(save))
    page.get_by_role("button", name="Residents", exact=True).click()
    page.locator("button.resident-house").first.wait_for()
    return page


def labels(page):
    return page.locator("button.resident-house").evaluate_all(
        "(homes) => homes.map(el => el.getAttribute('aria-label'))")


def occupant(label):
    return label.split(", ", 1)[1]


def center(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def wait_for_label(page, home, expected):
    page.wait_for_function(
        "([i,name]) => document.querySelectorAll('button.resident-house')[i]?.getAttribute('aria-label') === name",
        arg=[home, expected])


def mouse_drop(page, source, target):
    source.scroll_into_view_if_needed()
    target.scroll_into_view_if_needed()
    x, y = center(source)
    dx, dy = center(target)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 8, y + 4, steps=4)
    page.mouse.move(dx, dy, steps=12)
    page.mouse.up()


def verify(url, save, executable):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, headless=True)
        desktop = browser.new_context(viewport={"width": 1340, "height": 1050})
        page = open_editor(desktop, url, save)
        homes = page.locator("button.resident-house")
        original = labels(page)
        assert len(original) >= 2, "Choose a town with at least two occupied permanent houses"
        a, b = homes.nth(0), homes.nth(1)
        swapped = original[0].split(", ", 1)[0] + ", " + occupant(original[1])

        def undo():
            page.get_by_role("button", name="Undo", exact=True).click()
            page.get_by_text("No changes", exact=True).wait_for()
            assert labels(page) == original

        mouse_drop(page, a, b)
        wait_for_label(page, 0, swapped)
        undo()

        a.focus()
        page.keyboard.press("Space")
        b.focus()
        page.keyboard.press("Enter")
        wait_for_label(page, 0, swapped)
        undo()

        candidate = page.locator("button.resident-choice").first
        name = candidate.get_attribute("aria-label")
        candidate.click()
        a.click()
        wait_for_label(page, 0, original[0].split(", ", 1)[0] + ", " + name)
        undo()

        # One continuous heart gesture produces one history entry.
        a.click()
        slider = page.get_by_role("slider", name="Friendship with this player")
        original_value = int(slider.input_value())
        box = slider.bounding_box()
        x = box["x"] + box["width"] * .5
        y = box["y"] + box["height"] * .5
        end = .15 if original_value > 127 else .85
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] * end, y, steps=16)
        page.mouse.up()
        page.get_by_text("1 change", exact=True).wait_for()
        assert int(slider.input_value()) != original_value
        undo()
        assert int(slider.input_value()) == original_value

        affinity = page.get_by_role("slider", name="Daily chance to pick an outfit")
        original_value = int(affinity.input_value())
        assert affinity.get_attribute("aria-valuetext") == f"{original_value}%"
        assert affinity.locator("xpath=ancestor::div[contains(@class, 'resident-meter') and .//output][1]").locator("output").inner_text() == f"{original_value}%"
        affinity.focus()
        page.keyboard.press("ArrowLeft" if original_value == 100 else "ArrowRight")
        page.get_by_text("1 change", exact=True).wait_for()
        undo()
        assert int(affinity.input_value()) == original_value

        mobile = browser.new_context(is_mobile=True, has_touch=True, viewport={"width": 390, "height": 844})
        touch = open_editor(mobile, url, save)
        targets = touch.locator("button.resident-house")
        targets.nth(0).evaluate("el => el.scrollIntoView({block:'center'})")
        x, y = center(targets.nth(0))
        dx, dy = center(targets.nth(1))
        cdp = mobile.new_cdp_session(touch)
        cdp.send("Input.dispatchTouchEvent", {"type":"touchStart", "touchPoints":[{"x":x,"y":y,"id":1}]})
        touch.wait_for_timeout(300)
        for i in range(1, 11):
            point = {"x":x+(dx-x)*i/10, "y":y+(dy-y)*i/10, "id":1}
            cdp.send("Input.dispatchTouchEvent", {"type":"touchMove", "touchPoints":[point]})
        cdp.send("Input.dispatchTouchEvent", {"type":"touchEnd", "touchPoints":[]})
        wait_for_label(touch, 0, swapped)
        assert not touch.evaluate("document.documentElement.scrollWidth > innerWidth")
        browser.close()
    print("Verified resident mouse, touch and keyboard swaps, replacement, meters, undo and mobile sizing.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Save editor URL, including the archive base path")
    parser.add_argument("save", type=Path)
    parser.add_argument("--chromium", help="Path to an installed Chromium browser")
    args = parser.parse_args()
    verify(args.url, args.save, args.chromium)
