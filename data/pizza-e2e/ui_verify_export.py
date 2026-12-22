"""Live browser verification of the completed pizza library + real UI export."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
OUT = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:8006"
TARGET = Path(r"C:\Users\einst\Desktop\本体\pizza.owl")
STAGE = OUT / "exported-pizza.owl"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1680, "height": 1050}, accept_downloads=True)
    page = context.new_page()
    errors: list[str] = []
    page.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.goto(BASE + "/module/swm-ontology", wait_until="networkidle")
    page.wait_for_selector('.studio-lib[data-library-id="pizza"]', state="visible", timeout=20000)
    page.locator('.studio-lib[data-library-id="pizza"]').click()
    page.wait_for_function("document.querySelector('#current-name')?.textContent.trim()==='Pizza 披萨本体'")
    page.wait_for_timeout(1100)
    print("title:", page.title())
    print("current:", page.locator("#current-name").inner_text())
    print("save state:", page.locator("#save-state").inner_text())
    stats = page.locator(".studio-stats").inner_text().replace("\n", " ")
    print("stats:", stats)
    for expected in ["32", "6", "5", "10", "148"]:
        assert expected in stats
    print("graph summary:", page.locator("#graph-summary").inner_text())
    print("editor tab counts:", page.locator("#axiom-tab-count").inner_text())
    print("top-level duplicate skill entries:", page.locator("#drl-banner").count(), page.locator("#drl-open").count())
    page.screenshot(path=str(OUT / "03-pizza-completed-workbench.png"))

    # Switch to 实体浏览器 and confirm all four entity types are actually rendered.
    page.locator("#side-tab-entities").click()
    page.wait_for_timeout(500)
    for key, expected in [("classes", "32"), ("object_properties", "6"), ("data_properties", "5"), ("individuals", "10")]:
        page.locator(f'.onto-tab[data-entity-type="{key}"]').click()
        page.wait_for_timeout(250)
        shown = page.locator(f'[data-count="{key}"]').inner_text()
        print("browser tab", key, "badge", shown, "pane", page.locator("#entity-pane-title").inner_text(), page.locator("#entity-pane-count").inner_text())
        assert shown == expected
    page.screenshot(path=str(OUT / "04-pizza-entity-browser.png"))

    # Restore library pane; actual UI export via the public menu.
    page.locator("#side-tab-libraries").click()
    page.locator('[data-action="toggle-export"]').click()
    page.wait_for_selector("#export-menu:not([hidden])")
    with page.expect_download(timeout=30000) as info:
        page.locator('[data-export="rdfxml"]').click()
    download = info.value
    print("download suggested filename:", download.suggested_filename, "failure:", download.failure())
    download.save_as(str(STAGE))
    page.wait_for_timeout(500)
    print("toast:", page.locator("#onto-toasts").inner_text().replace("\n", " | "))
    print("console/page errors:", errors)
    assert not errors, errors
    context.close()
    browser.close()

raw = STAGE.read_bytes()
print("staged bytes:", len(raw), "sha256:", hashlib.sha256(raw).hexdigest())
assert raw.lstrip().startswith(b"<?xml")
assert b"<rdf:RDF" in raw[:600]
# Validate XML with a standard third-party RDF parser before replacing the target.
from rdflib import Graph, RDF, OWL

g = Graph()
g.parse(str(STAGE), format="xml")
counts = {}
for label, typ in [("classes", OWL.Class), ("object_properties", OWL.ObjectProperty), ("data_properties", OWL.DatatypeProperty), ("individuals", OWL.NamedIndividual)]:
    counts[label] = len(set(g.subjects(RDF.type, typ)))
print("rdflib parsed triples:", len(g), "OWL typed entities:", counts)
assert counts == {"classes": 32, "object_properties": 6, "data_properties": 5, "individuals": 10}

# Atomic replace of the requested Desktop path with the browser-downloaded file.
assert TARGET.parent.is_dir()
shutil.copyfile(STAGE, OUT / "delivered-to-desktop.owl")
shutil.copyfile(STAGE, TARGET)
assert hashlib.sha256(TARGET.read_bytes()).hexdigest() == hashlib.sha256(raw).hexdigest()
print("TARGET:", TARGET, "bytes:", TARGET.stat().st_size, "sha256:", hashlib.sha256(TARGET.read_bytes()).hexdigest())
