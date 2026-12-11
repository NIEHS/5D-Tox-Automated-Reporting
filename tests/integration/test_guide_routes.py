"""The reader's guide to the code is served as pages (web_routes/guide_routes):
the first page of the interface leads to it."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from web_routes import guide_routes


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(guide_routes.router)
    return TestClient(app)


def test_the_front_page_is_served_and_names_every_chapter(client):
    page = client.get("/guide")
    assert page.status_code == 200
    assert "A reader's guide to the code" in page.text or "A reader&#x27;s guide to the code" in page.text
    for slug in guide_routes.chapters():
        if slug != guide_routes.FRONT:
            assert f'href="/guide/{slug}"' in page.text


def test_every_chapter_is_a_page(client):
    slugs = [s for s in guide_routes.chapters() if s != guide_routes.FRONT]
    assert len(slugs) >= 8 and guide_routes.INTERFACE_SLUG in slugs
    for slug in slugs:
        page = client.get(f"/guide/{slug}")
        assert page.status_code == 200, slug
        assert "<h1>" in page.text


def test_a_link_between_chapter_files_leads_to_the_chapters_page(client):
    front = client.get("/guide").text
    assert 'href="/guide/01-a-study-step-by-step"' in front
    assert f'href="/guide/{guide_routes.INTERFACE_SLUG}"' in front
    chapter = client.get("/guide/01-a-study-step-by-step").text
    assert 'href="/guide"' in chapter            # back to the guide


def test_a_table_and_a_diagram_are_drawn(client):
    front = client.get("/guide").text
    assert "<table>" in front and "<pre><code>" in front


@pytest.mark.parametrize("name", ["nothing-here", "..%2F..%2FCLAUDE", "README.md", "CODE-GUIDE"])
def test_what_is_not_a_chapter_is_not_served(client, name):
    assert client.get(f"/guide/{name}").status_code == 404


def test_a_chapter_links_the_code_it_names_and_the_code_is_a_page(client):
    chapter = client.get("/guide/01-a-study-step-by-step").text
    assert 'href="/guide/code?path=workflow/steps.py&amp;show=validate_step"' in chapter
    page = client.get("/guide/code", params={"path": "workflow/steps.py", "show": "validate_step"})
    assert page.status_code == 200 and 'class="box"' in page.text
    assert client.get("/guide/code", params={"path": "workflow"}).status_code == 200      # a folder


@pytest.mark.parametrize("path", [".claude/settings.local.json", "sessions/_people.json",
                                  "web_routes/compare_routes.py", "pyproject.toml"])
def test_the_code_pages_show_nothing_else(client, path):
    assert client.get("/guide/code", params={"path": path}).status_code == 404


def test_the_formulas_are_drawn_as_mathematics_and_none_is_left_as_written(client):
    page = client.get("/guide/09-the-formulas")
    assert page.status_code == 200
    assert page.text.count('class="formula"') >= 20 and "<math" in page.text
    assert "$$" not in page.text and "\\frac" not in page.text and "\\sum" not in page.text
    # the code each formula was written from is a link beside it
    assert 'href="/guide/code?path=packages/bmdx-pipe/src/bmdx_pipe/ntp_stats.py&amp;show=williams"' in page.text


def test_the_chapters_are_in_their_numbered_order(client):
    slugs = [s for s in guide_routes.chapters() if s != guide_routes.FRONT]
    assert slugs == sorted(slugs) and slugs[0].startswith("01-") and len(slugs) >= 10
