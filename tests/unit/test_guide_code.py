"""The guide shows the code it names (web_routes/guide_code): a name in a
chapter's text leads to the place it names, the place is drawn in boxes, and
nothing but the application's own code and documents is shown."""

import pytest

from web_routes import guide_code as g


@pytest.mark.parametrize("token, place", [
    ("workflow.steps.validate_step", ("workflow/steps.py", "validate_step")),
    ("workflow.engine.WorkflowEngine.state", ("workflow/engine.py", "WorkflowEngine.state")),
    ("WorkflowEngine.publish_readiness()", ("workflow/engine.py", "WorkflowEngine.publish_readiness")),
    ("workflow/steps.py", ("workflow/steps.py", None)),
    ("workflow/", ("workflow", None)),
    ("bmdx_pipe.ntp_stats", ("packages/bmdx-pipe/src/bmdx_pipe/ntp_stats.py", None)),
    ("derive_phase", ("workflow/phases.py", "derive_phase")),
    ("LEGAL_ACTIONS", ("workflow/phases.py", "LEGAL_ACTIONS")),
    ("background_server.py", ("web_routes/background_server.py", None)),
    ("useStudyState", ("ui/src/kit/useStudyState.ts", "useStudyState")),
    ("IntegrateProject", ("packages/bmdx-pipe/src/bmdx_pipe/java/IntegrateProject.java", None)),
])
def test_a_name_leads_to_the_place_it_names(token, place):
    assert g.resolve(token) == place


def test_a_step_and_its_guarded_twin_share_a_name_and_the_step_is_meant():
    assert g.resolve("integrate_step") == ("workflow/steps.py", "integrate_step")


@pytest.mark.parametrize("token", [
    "details", "fix", "studies",                 # an ordinary word is not code
    "integrated.json", "sessions/", "EMPTY",     # a study's file, the store, a value
    "queries.ts",                                # a file name many files have
    "safeguards.guarded.<name>", "npm run lint",
])
def test_what_names_no_one_place_is_not_a_link(token):
    assert g.resolve(token) is None


@pytest.mark.parametrize("rel", [
    ".claude/settings.local.json", "sessions/_people.json", "pyproject.toml", ".env",
    "../outside.py", "workflow/../.claude/settings.local.json", "/etc/passwd",
    "output/anything.md", "ui/node_modules/x/index.ts",
    "web_routes/compare_routes.py", "rendering/bits_compare_page.py",   # behind the wall
])
def test_nothing_outside_the_shown_code_is_served(rel):
    assert g.shown_file(rel) is None
    assert g.file_page(rel) is None
    assert g.resolve(rel) is None


def test_a_function_is_drawn_in_a_box_of_its_own_and_then_the_file():
    title, body = g.file_page("workflow/phases.py", "derive_phase")
    assert title.startswith("derive_phase")
    first, last = g.lines_of(g.REPO / "workflow/phases.py", "derive_phase")
    assert f"lines {first}–{last} of workflow/phases.py" in body
    assert body.count('class="box"') == 2 and "The whole file" in body
    assert f'href="#L-{first}"' in body and f'id="L-{first}"' in body
    assert 'class="hll"' in body                 # its lines are marked in the file


def test_a_file_asked_for_alone_opens_with_what_it_says_of_itself():
    title, body = g.file_page("common/clock.py")
    assert title == "common/clock.py"
    assert 'class="about"' in body and "now" in body
    assert body.count('class="box"') == 1


def test_a_name_the_file_does_not_define_is_said_so():
    _, body = g.file_page("common/clock.py", "no_such_name")
    assert "No definition of" in body and body.count('class="box"') == 1


def test_a_folder_lists_its_files_with_what_each_says():
    title, body = g.folder_page("safeguards")
    assert title == "safeguards/"
    assert 'href="/guide/code?path=safeguards/refusals.py"' in body
    assert "every refusal the application can give" in body
    assert g.folder_page("sessions") is None and g.folder_page(".claude") is None


def test_a_chapters_names_become_links_and_its_diagrams_do_not():
    html = ("<p>The check is <code>workflow.steps.validate_step</code>, on "
            "<code>integrated.json</code>.</p><pre><code>workflow/steps.py</code></pre>"
            '<p><a href="/x"><code>workflow/steps.py</code></a></p>')
    out = g.link_names(html)
    assert '<a class="code" href="/guide/code?path=workflow/steps.py&amp;show=validate_step">' in out
    assert "<code>integrated.json</code>" in out and out.count('class="code"') == 1
