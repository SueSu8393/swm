"""Drive the live SWM UI to run doc-review-loop on the selected pizza library.

Usage: python -X utf8 data/pizza-e2e/run_skill_revise.py [library_id] [label]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
OUT = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:8006"
LIBRARY = sys.argv[1] if len(sys.argv) > 1 else "pizza"
TAG = sys.argv[2] if len(sys.argv) > 2 else "baseline"


def save_session(page, stage: str) -> dict:
    session = page.evaluate("window.SwmOntologySkill.currentSession()")
    (OUT / f"{TAG}-{stage}-session.json").write_text(
        json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return session


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1680, "height": 1050}, accept_downloads=True)
    page = context.new_page()
    errors: list[str] = []
    page.on("console", lambda m: errors.append(f"console {m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.goto(BASE + "/module/swm-ontology", wait_until="networkidle")
    page.wait_for_selector(".studio-lib", state="visible", timeout=20000)
    page.locator(".studio-lib").filter(has_text=LIBRARY).first.click()
    page.wait_for_function(
        "(id) => document.querySelector('.studio-lib.is-active')?.dataset.libraryId === id", arg=LIBRARY
    )
    page.wait_for_timeout(700)
    print("selected", page.locator("#current-name").inner_text(), page.locator(".studio-stats").inner_text().replace("\n", " "), flush=True)
    page.locator("#ga-orb").click(force=True)
    page.wait_for_function("document.querySelector('#ga-root')?.classList.contains('is-open')", timeout=10000)
    page.wait_for_function("document.querySelector('#ga-presets')?.children.length>0", timeout=10000)
    page.wait_for_timeout(400)
    page.locator("#ga-presets button").filter(has_text="审阅当前本体").click()
    page.wait_for_selector("#ga-panel.is-skill-rich", timeout=30000)
    page.wait_for_function(
        "['draft','rework_failed'].includes(document.querySelector('#drl-head-status')?.dataset.status)", timeout=30000
    )
    page.wait_for_timeout(700)
    session = save_session(page, "draft")
    sid = session["id"]
    print("draft session", sid, session["status"], "annotations", len(session["annotations"]), "blocks", len(session["blocks"]), flush=True)
    if session["status"] == "draft" and session["annotations"]:
        page.screenshot(path=str(OUT / f"{TAG}-draft.png"))
        page.locator("[data-drl-run]").click()
        started = time.time()
        last = ""
        while True:
            page.wait_for_timeout(5000)
            state = page.evaluate(
                "() => ({status:document.querySelector('#drl-head-status')?.dataset.status,text:document.querySelector('#drl-head-status')?.innerText,foot:document.querySelector('#drl-notes-foot')?.innerText})"
            )
            if state["text"] != last:
                last = state["text"]
                print(f"+{int(time.time()-started)}s", last, flush=True)
            if state["status"] in ("delivered", "rework_failed"):
                break
            if time.time() - started > 570:
                print("local wait limit reached; still running", flush=True)
                break
    elif session["status"] == "draft":
        page.screenshot(path=str(OUT / f"{TAG}-draft.png"))
        print("no rule-based annotations; left as a draft for manual annotation", flush=True)
    page.wait_for_timeout(1600)
    session = save_session(page, "final")
    page.screenshot(path=str(OUT / f"{TAG}-final.png"))
    print("final", session["status"], "engine", session.get("engine"), "error", session.get("error"), flush=True)
    print("before", session["health_before"]["score"], "after", (session.get("health_after") or {}).get("score"), "delta", session.get("delta"), flush=True)
    print("ledger", [(x["annotation_id"], x["status"], len(x.get("changed_fields") or []), x.get("note", "")[:80]) for x in session.get("ledger") or []], flush=True)
    print("checks", {k: (v or {}).get("status") for k, v in (session.get("checks") or {}).items()}, flush=True)
    print("attempts", len(session.get("attempts") or []), [(a.get("round"), a.get("status"), str(a.get("detail"))[:160]) for a in session.get("attempts") or []], flush=True)
    print("result", session.get("result_ontology_id"), "renderErrors", errors, flush=True)
    context.close()
    browser.close()
