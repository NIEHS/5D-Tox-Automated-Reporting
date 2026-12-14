"""tooling/record_tour_videos.py — the short tours, recorded as videos.

The team will not take a 37-stop tour unprompted; a short video of what
worries them most (the references, the statistics) can be sent instead.  This
records each short tour of the interface as it plays in a browser: every stop
is shown for as long as its text takes to read, then the next.

Each video is the tour as it is today, so it is recorded again after the
tour or a page changes.  Beside each video a chapter file (WebVTT) names the
stop shown at each moment, and a text file holds the tour's words.

Run it under the baked browser (headed, on the virtual display), from the
repository root, against a running app:

    browse tooling/record_tour_videos.py
    browse tooling/record_tour_videos.py --tours statistics --study DTXSID1020431_rat \\
        --base http://127.0.0.1:9000 --out output/videos

The videos are WebM (VP8): they play in Chrome, Edge and Firefox.  The
sandbox's recorder writes no other format.

It reads the app and writes nothing to a study: a tour only moves between
pages.  The study must be one the tour's stops have something to show on
(a processed study with written sections, in a report whose citations were
checked: without the check the validation page is empty and its stops say
so).
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

# The short tours of ui/src/modules/tour/stops.ts (TOURS).
TOURS = ("statistics", "references")
SIZE = {"width": 1360, "height": 850}
# Reading pace: characters a second, with a floor and a ceiling per stop.
PACE, SHORTEST, LONGEST = 17.0, 6.0, 45.0


def _clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 3600:02d}:{whole % 3600 // 60:02d}:{whole % 60:02d}.{int((seconds - whole) * 1000):03d}"


def _show_table(page) -> None:
    """A results table chosen under "Follow a table back", so its rows show."""
    radio = page.get_by_role("radio", name="Organ Weight")
    if radio.count():
        radio.first.locator("xpath=ancestor::label").click()
        page.wait_for_timeout(1500)


def _show_calculation(page) -> None:
    """A row's calculation opened, read down, and closed."""
    _show_table(page)
    opener = page.locator('[data-testid^="calc-open-"]').first
    if not opener.count():
        return
    opener.scroll_into_view_if_needed()
    page.wait_for_timeout(800)
    opener.click()
    body = page.locator("[data-testid=calc-body]")
    body.wait_for(timeout=30000)
    page.wait_for_timeout(5000)
    steps = page.locator('[data-testid^="calc-step-"]')
    for n in range(min(steps.count(), 8)):
        steps.nth(n).scroll_into_view_if_needed()
        page.wait_for_timeout(4500)
    cells = page.locator("[data-testid=calc-cells]")
    if cells.count():
        cells.scroll_into_view_if_needed()
        page.wait_for_timeout(6000)
    # by its own button: Escape would end the tour as well
    page.get_by_role("button", name="Back to the table").click()
    page.wait_for_timeout(1200)


def _show_check(page) -> None:
    """The statistics check run, and its answer shown."""
    run = page.locator("[data-testid=statistics-check-run]")
    if not run.count():
        return
    run.scroll_into_view_if_needed()
    page.wait_for_timeout(800)
    run.click()
    page.locator("[data-testid=statistics-check-say]").wait_for(timeout=60000)
    page.wait_for_timeout(7000)


def _show_reference(page) -> None:
    """The first reference of the work list opened, so the stops after this
    one have its entry, its sentences and its statements to point at."""
    row = page.locator('[data-testid^="row-"]').first
    if not row.count():
        return
    row.scroll_into_view_if_needed()
    page.wait_for_timeout(800)
    row.click()
    page.wait_for_timeout(4000)


# What is done on the page at a stop, after its text was read: only acts
# that read (a calculation shown, a check of what is stored, a row opened).
SHOWS = {
    "tour-stop-ref-list": _show_reference,
    "tour-stop-follow-table": _show_table,
    "tour-stop-calculation": _show_calculation,
    "tour-stop-statistics-check": _show_check,
}


def record(tour: str, base: str, study: str, out: Path) -> dict:
    """One tour, from its first stop to its last; the video's path and its
    stops ``[{title, text, start, end}]``."""
    import time

    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    from playwright.sync_api import sync_playwright

    scratch = Path(tempfile.mkdtemp(prefix="tour-video-"))
    stops: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(viewport=SIZE, record_video_dir=str(scratch),
                                      record_video_size=SIZE)
        # the who-is-working question is not part of a tour
        context.add_init_script(
            "localStorage.setItem('bmdx-person-later', new Date().toISOString().slice(0,10))")
        page = context.new_page()
        began = time.monotonic()
        page.goto(f"{base}/app/studies/{study}")
        page.wait_for_load_state("networkidle")
        page.get_by_role("button", name="Tour", exact=False).first.click()
        page.get_by_role("button", name="Start the tour").wait_for()
        page.wait_for_timeout(1500)
        page.locator(f"[data-testid=tour-choice-{tour}]").click()
        page.wait_for_timeout(2500)
        page.get_by_role("button", name="Start the tour").click()
        seen = None
        while True:
            stop = page.locator("[data-testid^=tour-stop-]:visible").first
            try:
                stop.wait_for(timeout=30000 if seen is None else 10000)
            except PlaywrightTimeout:
                if seen is None:
                    raise                                   # the tour never started
                break                                       # the last stop's button ended the tour
            page.wait_for_timeout(900)                      # the page under the stop settles
            name = stop.get_attribute("data-testid")
            if name == seen:
                break                                       # Next did not move on: the end
            seen = name
            panel = page.locator(".ant-tour:visible").first
            title = panel.locator(".ant-tour-title").inner_text().strip()
            text = panel.locator(".ant-tour-description").inner_text().strip()
            start = time.monotonic() - began
            page.wait_for_timeout(int(min(LONGEST, max(SHORTEST, len(text) / PACE)) * 1000))
            show = SHOWS.get(name or "")
            if show is not None:
                show(page)
            stops.append({"title": title, "text": text, "start": start,
                          "end": time.monotonic() - began})
            following = panel.get_by_role("button", name="Next")
            if following.count() == 0:
                break
            following.click()
        page.wait_for_timeout(1500)
        video = page.video
        context.close()                                     # the video is written on close
        made = Path(video.path())
        browser.close()
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"tour-{tour}.webm"
    shutil.move(str(made), target)
    shutil.rmtree(scratch, ignore_errors=True)
    chapters = ["WEBVTT", ""]
    for n, stop in enumerate(stops, 1):
        chapters += [str(n), f"{_clock(stop['start'])} --> {_clock(stop['end'])}", stop["title"], ""]
    (out / f"tour-{tour}.vtt").write_text("\n".join(chapters))
    (out / f"tour-{tour}.txt").write_text("\n\n".join(
        f"{_clock(s['start'])[:8]}  {s['title']}\n{s['text']}" for s in stops) + "\n")
    return {"video": target, "stops": stops}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", default="http://127.0.0.1:9000", help="the running app")
    parser.add_argument("--study", default="DTXSID1020431_rat",
                        help="the study the tour is taken on")
    parser.add_argument("--tours", default=",".join(TOURS), help="which short tours, by id")
    parser.add_argument("--out", type=Path, default=Path("output/videos"))
    args = parser.parse_args(argv)
    for tour in [t.strip() for t in args.tours.split(",") if t.strip()]:
        made = record(tour, args.base.rstrip("/"), args.study, args.out)
        last = made["stops"][-1]["end"] if made["stops"] else 0
        print(f"{tour}: {len(made['stops'])} stops, {int(last // 60)} min {int(last % 60)} s, "
              f"{made['video'].stat().st_size / 1e6:.1f} MB -> {made['video']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
