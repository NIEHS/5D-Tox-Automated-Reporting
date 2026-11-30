"""
report_data.py — Data-assembly helpers for the LaTeX report pipeline.

This module is the data layer behind /api/export-overleaf-bundle and
/api/preview-latex-html.  It takes the web UI's accumulated session
state (the request body) and produces the dict the LaTeX generator
consumes.

Historical context
------------------
This file originally held a `build_report_data` function that compiled
report.typ via the Typst Python wheel to a PDF/UA-1 compliant tagged
PDF.  When the project cut over to LaTeX (2026-05-19 — "no PDFs, no
Typst") the Typst compile step was removed and the rendering tail
became:

    marshal_export_data(body)            ← this file
        → generate_latex(data, …)        ← latex_generator.py
        → build_overleaf_bundle(data, …) ← latex_export.py  (full export)
        → render_html_preview(data, …)   ← latex_html_preview.py  (previews)

The data-assembly logic (`marshal_export_data` and friends) stayed
because it does real work the new path also needs: bm2 reference
resolution, abstract Methods/Results/Summary deterministic paragraphs
from MethodsContext, genomics body narratives, ChemicalIdentity name
forms, deterministic TOC and table entries, and section_filter trimming.

Usage:
    from rendering.report_data import marshal_export_data, scaffold_report_data
    data = marshal_export_data(request_body)
    # ... pass to generate_latex / build_overleaf_bundle / render_html_preview ...

    # data dict schema (top-level keys are optional; missing sections
    # render as visible placeholders so the structure stays complete):
    #
    # Front matter:
    #   "foreword":            {"paragraphs": [...]}
    #   "authors":             {"paragraphs": [...]}
    #   "contributors":        {"paragraphs": [...]}
    #   "peer_review":         {"paragraphs": [...]}
    #   "publication_details": {"paragraphs": [...]}
    #   "acknowledgments":     {"paragraphs": [...]}
    #   "abstract":            {"sections": [{"label": str, "text": str}, ...]}
    #
    # Body:
    #   "background":          {"paragraphs": [...]}
    #   "methods":             {"sections": [...]}
    #   "apical_sections":     [...]
    #   "internal_dose":       {"paragraphs": [...], "table": {...}}
    #   "bmd_summary":         {"paragraphs": [...], "endpoints": [...]}
    #   "genomics_sections":   [...]
    #   "summary":             {"paragraphs": [...]}
    #   "references":          [str, ...]
    #
    # Metadata:
    #   "title", "author", "running_header", "chemical_name", "casrn",
    #   "dtxsid", "report_number", "report_date", "issn", "strain",
    #   "report_series"
"""

# Session-id validator (the traversal gate) — the only top-level import here;
# everything else in this module is imported lazily inside functions.
from common.dtxsid import validate_dtxsid


# ---------------------------------------------------------------------------
# Apical section normalizer — canonical input shape for the renderers
# ---------------------------------------------------------------------------
# Both the LaTeX export and the in-app HTML preview consume the same
# data dict.  Their per-row table iteration assumes:
#
#   row["endpoint"]  — the row label
#   row["doses"]     — list of dose values defining column order
#   row["values"]    — list of cell strings parallel to doses
#   row["bmd"], row["bmdl"], row.get("is_n_row")
#
# But the web UI (and the session cache it derives from) ships rows
# with row["label"] for the label and row["values"] as a dict keyed by
# dose-as-string.  Without normalization, the renderers iterate the
# values dict, get the dose strings (its keys) back, and emit the same
# garbage in every row's dose columns — which is exactly the bug
# observed in clinical-endpoint tables on 2026-05-19.
#
# normalize_apical_section_for_render reshapes one apical_sections entry
# into the canonical form.  marshal_export_data invokes it on every
# entry so renderers see consistent input; load_session_data calls it
# too for the CLI path.  Idempotent — already-normalized rows pass
# through unchanged.


def normalize_apical_section_for_render(sec: dict) -> dict:
    """
    Return a shallow-copy of `sec` with apical table rows reshaped to
    the canonical render-input form.

    Source shapes (per-row) we accept and unify:

        {label, doses, values: {dose-string: str}, bmd, bmdl,
         is_n_row?, marker_refs?, ...}        ← web UI body & cache
        {endpoint, doses, values: [str], bmd, bmdl, is_n_row?, ...}
                                              ← already-normalized

    Output shape (per-row):

        {endpoint, doses, values: [str], bmd, bmdl, is_n_row,
         + any other keys carried through}

    Rows whose `values` is already a list are passed through untouched
    (modulo the label→endpoint rename if `endpoint` is absent).  Rows
    with neither `tables_json` nor `table_data` come back unchanged so
    callers can keep using the same dict reference.
    """
    # Resolve which key carries the per-sex row lists.  The web UI
    # forwards apical_sections entries with the data under "table_data"
    # (renamed from the cache's "tables_json" at buildExportPayload
    # time), so handle both.
    src = sec.get("table_data") if isinstance(sec.get("table_data"), dict) else None
    if src is None:
        src = sec.get("tables_json") if isinstance(sec.get("tables_json"), dict) else None
    if not src:
        return sec  # nothing to normalize; pass through unchanged

    table_data: dict[str, list[dict]] = {}
    # Sexes first, then any other group (a study's animals in a report over
    # several studies — rendering.report_compose) in data order.
    for sex in [k for k in ("Male", "Female") if k in src] + [
            k for k in src if k not in ("Male", "Female")]:
        rows = src.get(sex, []) or []
        if not rows:
            continue
        normalized_rows: list[dict] = []
        for row in rows:
            doses = row.get("doses", []) or []
            raw_values = row.get("values", [])
            # Flatten dict-by-dose into list-parallel-to-doses when needed.
            # When values is already a list, accept it as-is.
            if isinstance(raw_values, list):
                values_list = [str(v) for v in raw_values]
            elif isinstance(raw_values, dict):
                values_list = []
                for d in doses:
                    # Try the dose's str() form first; for whole-number
                    # floats (e.g. 1.0) also try the int form because the
                    # cache normalizes "1.0" → "1" inconsistently across
                    # platforms.
                    candidates = [str(d)]
                    if isinstance(d, float) and d.is_integer():
                        candidates.append(str(int(d)))
                    if isinstance(d, int):
                        candidates.append(str(float(d)))
                    val = "—"
                    for k in candidates:
                        if k in raw_values:
                            val = str(raw_values[k])
                            break
                    values_list.append(val)
            else:
                values_list = []
            # Preserve every original key (marker_refs, emphasize,
            # day_label, etc.) and overlay the canonical fields.
            normalized = dict(row)
            normalized["endpoint"] = (
                row.get("endpoint") or row.get("label") or row.get("day_label") or ""
            )
            normalized["doses"] = doses
            normalized["values"] = values_list
            normalized["bmd"] = row.get("bmd", "—") or "—"
            normalized["bmdl"] = row.get("bmdl", "—") or "—"
            normalized["is_n_row"] = bool(row.get("is_n_row", False))
            normalized_rows.append(normalized)
        table_data[sex] = normalized_rows

    out = dict(sec)
    out["table_data"] = table_data
    # Drop tables_json from the canonical shape — table_data is now the
    # only authoritative form, and leaving both around invites the next
    # renderer drift.
    out.pop("tables_json", None)
    # Normalize narrative to a paragraph LIST: it is normally list[str], but a
    # legacy card (older Tissue Concentration) persisted a single string, which the
    # paragraph-iterating renderers would otherwise walk character-by-character.
    _narr = sec.get("narrative", []) or []
    out["narrative"] = [_narr] if isinstance(_narr, str) else _narr
    return out


def _resolve_layout_config(body: dict) -> dict:
    """
    Merge the layout-styles config from its three SOURCES, in increasing
    precedence, into the single ``styles`` mapping the renderers resolve per-node:

        1. global template ``styles:`` block  — the git-tracked default;
        2. per-session ``styles.yaml`` override (keyed by the body's dtxsid);
        3. request-body ``layout_style``       — live UI edits (same channel
           ``orientations`` rides), so an unsaved tweak previews immediately.

    Each source is itself a ``{defaults, types, instances}`` mapping; the merge is
    the generic chart_style.deep_merge, so a later source overrides only the keys
    it names (e.g. a session that re-styles just ``types.narrative`` inherits the
    template's ``defaults``).  The WITHIN-config three-layer precedence
    (defaults ← types ← instances) is resolved later, per-node, at emit time by
    layout_style.resolve_layout_style.  All sources empty ⇒ {} ⇒ no styling.
    """
    from genomics.chart_style import deep_merge
    from document_model.document_template import load_layout_style
    from document_model.document_tree import ACTIVE_TEMPLATE

    template_cfg = load_layout_style(ACTIVE_TEMPLATE)

    session_cfg = None
    dtxsid = body.get("dtxsid", "")
    if dtxsid:
        from document_model.document_config import load_session_layout_style
        session_cfg = load_session_layout_style(dtxsid)

    request_cfg = body.get("layout_style")
    if not isinstance(request_cfg, dict):
        request_cfg = None

    return deep_merge(template_cfg, session_cfg, request_cfg)


def _build_full_title(ta: dict, design: dict | None = None) -> str:
    """
    Build the report's full title / running header from the test-article forms.

    NIEHS study-template phrasing ("In Vivo Repeat Dose Biological Potency
    Study of <name> in Sprague Dawley Rats"), using the running_header name
    form (the full, never-abbreviated name).  The animals come from the study's
    recorded metadata (``design``, pipeline.study_design): "Sprague Dawley
    Rats" when strain and species are recorded, "Rats" with species only,
    "Animals" with neither, led by the sex for a single-sex study ("Male
    Sprague Dawley Rats", pipeline.study_design.title_subjects).  Single-sourced here because marshal_export_data,
    scaffold_report_data and apply_study_design need the identical title.
    """
    from pipeline.study_design import subject_phrase, title_subjects

    running_header_name = ta["forms"]["running_header"]["text"]
    # A report over several studies (rendering.report_compose) is of "Studies".
    study = "Studies" if (design or {}).get("studies") else "Study"
    animals = title_subjects(design or {}, lambda f: subject_phrase(f, capitalize=True))
    return (
        f"In Vivo Repeat Dose Biological Potency {study} of "
        f"{running_header_name} in {animals}"
    )


def apply_study_design(data: dict, integrated: dict | None) -> None:
    """Set the study-design facts the title, running header and cover state
    (data["study_design"]) from the integrated project's recorded metadata
    (stated facts applied at integration; nothing assumed — Process refused a
    study whose parameters are incomplete, pipeline.study_parameters)."""
    from pipeline.study_design import study_design_facts

    apply_design(data, study_design_facts(integrated))


def apply_design(data: dict, design: dict) -> None:
    """State ``design`` (pipeline.study_design facts) as the report's: the
    apical captions, the title and running header, and the peer-review
    boilerplate that names the report by its title."""
    data["study_design"] = design
    # Apical table captions already built (the LaTeX path builds them before
    # this runs) state the study's species, verb and duration.
    from tables.table_builder_common import refresh_caption_compound
    for sec in data.get("apical_sections") or []:
        if isinstance(sec, dict) and sec.get("caption"):
            sec["caption"] = refresh_caption_compound(sec["caption"], "", design)
    ta = data.get("test_article")
    if isinstance(ta, dict) and ta.get("forms"):
        old_title = data.get("title") or ""
        title = _build_full_title(ta, design)
        data["title"] = title
        data["running_header"] = title
        # The peer-review boilerplate names the report by its title.
        pr = data.get("peer_review")
        if old_title and isinstance(pr, dict) and pr.get("paragraphs"):
            pr["paragraphs"] = [p.replace(old_title, title) if isinstance(p, str) else p
                                for p in pr["paragraphs"]]


def name_report_in_peer_review(data: dict) -> None:
    """The peer-review paragraph names the report by its full book title, as the
    published books do (NIEHS-02, 07, 10, 12: "…the NIEHS Report on the In Vivo
    … (CASRN …) in … (Gavage Studies) was not subjected …"), not the short
    running title it was written with.  Run once the title's facts are final."""
    from document_model.cover_layouts import book_title_body

    title = data.get("title") or ""
    pr = data.get("peer_review")
    if not title or not isinstance(pr, dict) or not pr.get("paragraphs"):
        return
    body = book_title_body(data)
    pr["paragraphs"] = [p.replace(f"Report on the {title} ", f"Report on the {body} ")
                        if isinstance(p, str) else p for p in pr["paragraphs"]]


def marshal_export_data(
    body: dict,
    section_filter: str | None = None,
    tree: "list | None" = None,
) -> dict:
    """
    Reshape a web-UI export/preview request body into the render-ready data
    dict that both renderers consume (generate_html for the in-app preview,
    generate_latex for the Overleaf .tex bundle).

    Strategy: start from the full scaffold (which defines every section the
    NIEHS template knows about — boilerplate front matter, heading-only stubs
    for study-specific content) and overlay real content on top.  This ensures
    the rendered report always shows the complete NIEHS document structure:
    real content where it exists, empty heading stubs everywhere else.

    Args:
        body: The request JSON body from the web UI export/preview call.
        section_filter: Optional filter to keep only a specific report section
                        for the per-section preview.  Valid values:
                        "apical" (dose-response tables + narrative),
                        "genomics" (gene set/gene tables + descriptions),
                        "charts" (UMAP + cluster scatter figures).
                        When None, the full report is returned.
        tree: Optional per-session document tree (a list[DocNode]).  When None
              (the default), the global DOCUMENT_TREE is used, so every existing
              caller is byte-identical.  A per-session structure override
              (document_config.build_session_tree) is passed here so the report
              re-renders with a different structure against the SAME data — no
              re-integration (the render path never touches integrated.json).

    Returns:
        The render-ready data dict (the shape generate_html / generate_latex
        walk).
    """
    from document_model.document_tree import DOCUMENT_TREE
    # Resolve once: `active_tree` is a concrete list for the walks that need one;
    # the raw `tree` param (possibly None) is passed to find_node so the default
    # path keeps its O(1) index lookup (an explicit tree forces a linear scan).
    active_tree = tree if tree is not None else DOCUMENT_TREE

    chemical_name = body.get("chemical_name", "Chemical")

    # --- Start from the scaffold ---
    # scaffold_report_data() provides the complete NIEHS structure with
    # boilerplate front matter and empty stubs for all body sections.
    # We overlay real content on top, so sections the user hasn't
    # generated yet still appear as headings in the PDF.
    data = scaffold_report_data(
        chemical_name=chemical_name,
        casrn=body.get("casrn", "000-00-0"),
        dtxsid=body.get("dtxsid", "DTXSID0000000"),
    )

    # Rebuild the test article identity with all fields from the web UI,
    # which may include abbreviation, PubChem CID, EC number, etc.
    # The scaffold only uses name/casrn/dtxsid; the web UI captures more.
    ta = build_test_article_forms(
        name=chemical_name,
        abbreviation=body.get("abbreviation", ""),
        casrn=body.get("casrn", ""),
        dtxsid=body.get("dtxsid", ""),
        pubchem_cid=body.get("pubchem_cid", ""),
        ec_number=body.get("ec_number", ""),
    )
    data["test_article"] = ta

    # Recompute the running header and title with the full identity
    full_title = _build_full_title(ta)
    data["title"] = full_title
    data["running_header"] = full_title
    data["chemical_name"] = chemical_name
    data["casrn"] = body.get("casrn", "")
    data["dtxsid"] = body.get("dtxsid", "")

    # Per-node page orientation: {node_id: "landscape"} for nodes the user
    # flipped to landscape (tables / charts / figures).  Both renderers read
    # this from the data dict and wrap those nodes accordingly (pdflscape in
    # LaTeX, an @page landscape block in the HTML preview).  Absent/portrait
    # nodes render normally.
    data["orientations"] = body.get("orientations") or {}

    # Per-CONTENT-ITEM page breaks (ADR-0003 Part B Feature 2): a composite-key
    # overlay {"<node-id>::<item-id>": {"before": bool, "after": bool}} for a
    # break INSIDE a component (e.g. a genomics table item starts its own page).
    # NODE-level breaks are handled separately by the styles.instances break
    # channel (resolve_layout_style) — this overlay is the item grain that
    # channel cannot reach.  Absent → no item breaks (byte-identical default).
    data["breaks"] = body.get("breaks") or {}

    # Per-content-type layout styling (fonts + page flow).  A single ``styles``
    # config, resolved per-node by layout_style.resolve_layout_style, that BOTH
    # renderers consume identically (LaTeX wraps each chunk, HTML emits CSS —
    # ADR-0006 no-drift).  Three SOURCES merged in increasing precedence:
    # global template block ← per-session override ← live request body.  Empty
    # everywhere ⇒ {} ⇒ each surface emits its built-in look (no-op).
    data["layout_style"] = _resolve_layout_config(body)

    # --- Report metadata overrides ---
    # These populate the inner title page and publication details.
    # Only override if the web UI provides them (scaffold has placeholders).
    for key in ("report_number", "report_date", "issn", "strain", "report_series"):
        val = body.get(key, "")
        if val:
            data[key] = val

    # --- Front matter overrides ---
    # The scaffold already includes boilerplate for these sections.
    # Only override if the web UI provides custom content.

    foreword = body.get("foreword")
    if foreword:
        data["foreword"] = _ensure_paragraphs(foreword)

    supplied = {k: body[k] for k in ("authors", "contributors") if body.get(k)}
    if supplied:
        data.update(supplied)
    else:
        # No authors/contributors in the body → overlay the session's persisted front-matter
        # (authors/contributors + publication overrides) from disk, so the export
        # paths (Overleaf bundle, compile-pdf) fill the same Authors/Contributors/Publication
        # sections the preview does. Keyed by the body's dtxsid.
        _dtxsid = body.get("dtxsid")
        if _dtxsid:
            from rendering.front_matter import overlay_front_matter
            from pipeline.session_store import session_path as _sdir
            import json as _json
            fm_path = _sdir(_dtxsid) / "front_matter.json"
            try:
                fm = _json.loads(fm_path.read_text(encoding="utf-8")) if fm_path.exists() else {}
            except (OSError, ValueError):
                fm = {}
            overlay_front_matter(data, fm)

    # ── Appendix B roster (ADR-0025): the SAME join the LaTeX export runs, so
    # the HTML/DOCX preview's data-table under Appendix B is no longer pending.
    # Keyed by the body's dtxsid; a session with no animal_report.json simply
    # leaves the key absent (the table renders its visible pending note).
    _dtxsid_roster = body.get("dtxsid")
    if _dtxsid_roster and "appendix_animals_matrix" not in data:
        try:
            from pipeline.session_store import session_path as _sdir_roster
            from rendering.latex_export import _load_animal_identifiers
            from rendering.render_common import build_animal_roster_matrix
            _animals = _load_animal_identifiers(_sdir_roster(_dtxsid_roster))
        except Exception:
            _animals = []
        if _animals:
            data["appendix_animals"] = _animals
            data["appendix_animals_matrix"] = build_animal_roster_matrix(
                _animals, dose_unit=body.get("dose_unit"))
        # Appendix C.1 PCA figure, from the same integrated project.
        if "appendix_pca_figure" not in data:
            try:
                import json as _json_pca
                from genomics.pca_figure import build_pca_figure
                from pipeline.study_parameters import required_unit
                _ip = _sdir_roster(_dtxsid_roster) / "integrated.json"
                _pca = build_pca_figure(_json_pca.loads(_ip.read_text(encoding="utf-8")),
                                        dose_unit=required_unit(body.get("dose_unit"),
                                                                "the request"),
                                        tissue_order=_definition_fact(_dtxsid_roster or "", "tissue_order"),
                                        spec=_definition_fact(_dtxsid_roster or "", "pca_figure")) \
                    if _ip.exists() else None
            except Exception:  # noqa: BLE001 — leaves the figure's pending note
                _pca = None
            if _pca:
                data["appendix_pca_figure"] = _pca
                from genomics.pca_figure import scope_by_analysis
                scope_by_analysis(data)

    # ── BMD Analysis Configuration appendix: the report's provenance record for
    # the benchmark-dose analysis (exact BMDExpress version + settings from each
    # bMDResult.analysisInfo). Deterministic, so nothing is genericized. Absent
    # key ⇒ the appendix renders its pending note (session with no bMDResults).
    _dtxsid_cfg = body.get("dtxsid")
    if _dtxsid_cfg and "appendix_bmd_config_matrix" not in data:
        try:
            from pipeline.session_store import session_path as _sdir_cfg
            from rendering.render_common import build_bmd_config_matrix
            import json as _json_cfg
            _integ_path = _sdir_cfg(_dtxsid_cfg) / "integrated.json"
            _integ = _json_cfg.loads(_integ_path.read_text(encoding="utf-8")) if _integ_path.exists() else {}
            _cfg_matrix = build_bmd_config_matrix(_integ)
        except Exception:
            _integ, _cfg_matrix = {}, None
        if _cfg_matrix:
            data["appendix_bmd_config_matrix"] = _cfg_matrix
        # Title, running header and cover name the animals and route the
        # study records (no protocol defaults).
        if _integ:
            apply_study_design(data, _integ)

    # ── Appendix D-1: the apical BMD acceptance criteria of the study's method
    # profile — the criteria its BMDs were classified with.
    if "appendix_bmd_acceptance_matrix" not in data:
        from pipeline.method_profile import session_method
        from rendering.bmd_appendix import build_bmd_acceptance_matrix
        data["appendix_bmd_acceptance_matrix"] = build_bmd_acceptance_matrix(
            session_method(body.get("dtxsid") or None))

    peer_review = body.get("peer_review")
    if peer_review:
        data["peer_review"] = _ensure_paragraphs(peer_review)

    pub_details = body.get("publication_details")
    if pub_details:
        data["publication_details"] = _ensure_paragraphs(pub_details)

    ack = body.get("acknowledgments")
    if ack:
        data["acknowledgments"] = _ensure_paragraphs(ack)

    abstract = body.get("abstract")
    if abstract:
        data["abstract"] = abstract

    # --- Body section overrides ---
    # Each of these overlays real content onto the scaffold's empty stubs.
    # If the web UI hasn't generated content for a section, the scaffold's
    # empty heading stub remains, keeping it visible in the PDF/TOC.

    # Background
    paragraphs = body.get("paragraphs", [])
    if paragraphs:
        data["background"] = {"paragraphs": paragraphs}

    # References — the narrative-node handler in both renderers reads
    # data["references"]["paragraphs"] (a dict; see _render_front_matter),
    # which is the same shape the session-export path produces from
    # background.json.  The request body carries a flat list of reference
    # strings, so wrap it.  Passing the bare list (the previous behaviour)
    # failed the renderers' isinstance(content, dict) check and silently
    # rendered "[Section pending]" in the HTML preview and the marshal-export
    # LaTeX — assembly drift from the session path that this corrects.
    references = body.get("references", [])
    if references:
        data["references"] = _ensure_paragraphs(references)
    else:
        # No body-supplied references (the live HTML preview / Overleaf export /
        # Commit-Local path doesn't round-trip them through the request body).
        # Fall back to the graph-grounded reference list persisted at process
        # time — references.json, the SAME artifact the session-export path reads
        # — so the References section is populated identically on both paths.
        # Fail-soft: absent/empty ⇒ the scaffold's empty list stands (goldens use
        # a dtxsid with no session dir, so this is a no-op for them).
        dtxsid_for_refs = body.get("dtxsid", "")
        if dtxsid_for_refs:
            from narrative.references_builder import load_persisted_references
            from pipeline.session_store import SESSIONS_DIR
            _sdir_refs = SESSIONS_DIR / validate_dtxsid(dtxsid_for_refs)
            graph_refs = load_persisted_references(_sdir_refs)
            if graph_refs:
                # Numbered after the Background's own references when the list
                # was assembled with them (references.json background_offset).
                import json as _json_refs
                _bg_refs: list = []
                try:
                    _offset = _json_refs.loads((_sdir_refs / "references.json").read_text(
                        encoding="utf-8")).get("background_offset", 0) or 0
                    if _offset:
                        _bg_refs = (_json_refs.loads((_sdir_refs / "background.json").read_text(
                            encoding="utf-8")).get("references") or [])[:_offset]
                except (OSError, ValueError, AttributeError):
                    _bg_refs = []
                data["references"] = _ensure_paragraphs(list(_bg_refs) + graph_refs)

    # Materials and Methods — overlay structured or flat content onto
    # the scaffold's full H2/H3 heading hierarchy.
    methods_data = body.get("methods_data")
    methods_paragraphs = body.get("methods_paragraphs", [])
    if methods_data and methods_data.get("sections"):
        data["methods"] = {"sections": methods_data["sections"]}
    elif methods_paragraphs:
        data["methods"] = {"sections": [], "paragraphs": methods_paragraphs}
    # else: scaffold's heading-only methods structure remains

    # Table 1: Final Sample Counts (the sample-counts-table tree node).  Built
    # from the posted MethodsContext, which already carries
    # genomics_sample_counts on the web path (no session_dir here, so the
    # fingerprint fallback is a no-op).  None ⇒ node shows its pending stub.
    if methods_data and methods_data.get("context"):
        from tables.sample_counts_table import build_sample_counts_from_context
        sample_counts = build_sample_counts_from_context(methods_data["context"])
        if sample_counts:
            data["sample_counts"] = sample_counts

    # "Not collected" domains (section-level collapse): drop the apical table nodes
    # whose data domain the study did not collect BEFORE numbering, so they neither
    # consume a table number nor appear in the List of Tables, and the collected
    # tables renumber contiguously.  `body["apical_sections"]` already holds ONLY
    # the collected apical platforms; gene_expression is collected when genomics is
    # present.  Only once the report has real content — a pure scaffold keeps every
    # heading-only stub so a fresh session previews its full structure.  The helper
    # returns the SAME tree (no copy, byte-identical) when nothing is dropped.
    # This study's own authored content for study-bound freeform nodes
    # (`session_content`) — e.g. its analytical method or supplemental file list.
    # JSON-safe {name: {html, latex}}; resolved onto THIS study's tree by
    # document_tree.study_tree.  Never shared across chemicals.
    from styling_export.freeform_content import load_study_authored
    data["authored"] = load_study_authored(body.get("dtxsid"))
    # The study's data deposit (its supplemental files), listed by the derived
    # Supplemental Data sections and repeated per species (ADR-0029).
    from pipeline.deposit import load_deposit
    data["deposit"] = load_deposit(body.get("dtxsid"))

    from document_model.document_tree import compute_table_numbers, study_tree
    _collected = None
    if body.get("apical_sections") or body.get("genomics_sections") or body.get("sections"):
        _collected = {s["platform"] for s in (body.get("apical_sections") or [])
                      if s.get("platform")}
        if body.get("genomics_sections"):
            _collected.add("gene_expression")
        # JSON-safe signal for the emitters (render_nodes) to prune + renumber the
        # same way here — so the body, the List of Tables and the numbers agree.
        data["collected_platforms"] = sorted(_collected)
    # This study's tree: uncollected tables dropped, data gates applied, study
    # content resolved — the same builder render_nodes uses, so the TOC/numbers
    # computed here match the body exactly.
    _study = study_tree(active_tree, _collected, data["authored"], data)
    if _study is not active_tree:
        active_tree = tree = _study  # overlays + find_node use it too

    # Assign positional table numbers on the document tree before any overlay
    # reads them.  _overlay_apical_sections resolves each section's table number
    # via _find_table_number(DOCUMENT_TREE, ...), which reads node.table_number;
    # those fields are None until compute_table_numbers() has run.  Computing
    # here (rather than relying on a later call leaking numbers across requests)
    # makes a fresh process produce correct numbers on the first call.
    compute_table_numbers(active_tree)

    from rendering.report_data_overlays import (
        _overlay_abstract,
        _overlay_apical_sections,
        _overlay_unified_and_bmd,
        _overlay_genomics,
    )
    _overlay_abstract(data, body)
    _overlay_apical_sections(data, body, tree=active_tree)
    from rendering.report_data_overlays import attach_organ_descriptions_note
    attach_organ_descriptions_note(data, active_tree)
    from rendering.report_data_overlays import apply_table_notes
    if body.get("dtxsid"):
        from document_model.view_config import study_document_facts
        apply_table_notes(data, study_document_facts(body["dtxsid"])["table_notes"])
    _overlay_unified_and_bmd(data, body)
    _overlay_genomics(data, body)

    # Positional table numbers for the data-driven genomics tables — continues
    # the tree sequence (Table 8 → 9, 10, ...) now that genomics_sections is
    # finalized.  Same helper the LaTeX session path calls, so both surfaces
    # number identically; runs before _build_toc_entries so the Tables list
    # picks the numbers up.  A no-op when there are no genomics sections.
    from document_model.document_tree import (
        assign_genomics_table_numbers,
        assign_genomics_figure_numbers,
    )
    assign_genomics_table_numbers(active_tree, data.get("genomics_sections"), data)
    # Positional figure numbers for the charts attached in _overlay_genomics —
    # continues the tree's figure sequence (ADR-0021 D1).  Same helper the LaTeX
    # session path calls, so both surfaces number identically.
    assign_genomics_figure_numbers(active_tree, data.get("genomics_sections"))

    # Summary
    summary_paragraphs = body.get("summary_paragraphs", [])
    if summary_paragraphs:
        data["summary"] = {"paragraphs": summary_paragraphs}

    # Inject the document structure tree so the renderers can walk
    # it for heading hierarchy, table numbering, and section ordering.
    from document_model.document_tree import serialize_tree, find_node, is_leaf_table
    data["document_tree"] = serialize_tree(active_tree)

    # Build manual TOC entries from the document tree BEFORE the section
    # filter strips content.  This lets the tables-list preview render a
    # complete Table of Contents with ready/placeholder styling, even
    # though the body headings are stripped from the compiled document.
    from rendering.report_data_toc import _build_toc_entries, _apply_section_filter
    toc_entries, table_entries, figure_entries = _build_toc_entries(data, tree=active_tree)
    data["toc_entries"] = toc_entries
    data["table_entries"] = table_entries
    data["figure_entries"] = figure_entries

    # Apply section filter for PDF previews.
    # Uses the document tree to determine which data keys and platforms
    # belong to the requested TOC node — no hardcoded maps.
    if section_filter:
        _apply_section_filter(data, section_filter, tree=tree)
        # Tell the renderer whether this is a leaf table preview
        # (no headings, just the table) vs a group/section preview.
        node = find_node(section_filter, tree)
        if node and is_leaf_table(node):
            data["leaf_preview"] = True

    # User-owned content overrides (ADR-0005 round-trip).  The LaTeX export
    # path already loads these (latex_export.build_overleaf_bundle); surface
    # them here too so the HTML preview can mark/render regions a human edited
    # in Overleaf instead of silently showing regenerated content (divergence
    # #2).  Keyed by the same anchor ids the generators emit (node.id /
    # "<node>::<item>").  Empty store → {} → byte-identical to before.
    dtxsid = body.get("dtxsid", "")
    if dtxsid:
        from roundtrip.overrides import load_overrides
        data["overrides"] = load_overrides(dtxsid)

    # Per-node protection marks (ADR-0014 step 5 render channel, wired by 4b).
    # Derive {node.id -> GuardLevel} from the ownership state already overlaid
    # onto `data` (approved/user-edited sections), keyed by the SAME node ids the
    # generators emit. render_common.resolve_protection reads this under
    # data["protection"]; an all-OPEN result is omitted → {} → byte-identical.
    # report_published is False here (the web preview has no report-level publish
    # signal yet — a later step feeds it); the floor simply doesn't apply.
    from workflow.ownership import protection_map
    protection = protection_map(active_tree, data)
    if protection:
        data["protection"] = protection

    # The study's dose unit (its parameters, carried by the Methods context, or
    # the request's): the genomics results and figures state it.  Never mg/kg
    # assumed — a ppm study's web preview read mg/kg here before 2026-11-16.
    if not data.get("dose_unit"):
        _mc = (body.get("methods_data") or {}).get("context") or {}
        _section_units = {s.get("dose_unit") for s in body.get("apical_sections") or []
                          if isinstance(s, dict) and s.get("dose_unit")}
        data["dose_unit"] = (_mc.get("dose_unit") or body.get("dose_unit")
                             or (_section_units.pop() if len(_section_units) == 1 else None))
    from rendering.genomics_summary import DATA_KEY, most_potent_gene_sets
    data.setdefault(DATA_KEY, most_potent_gene_sets(data))
    # An inhaled study's inhaled dose section, from the document among its files.
    from rendering.inhaled_dose import attach_inhaled_dose
    attach_inhaled_dose(data, body.get("dtxsid"))
    from document_model.phrasing import phrasing_for
    from rendering.genomics_results import attach_genomics_results
    phrasing = phrasing_for(body.get("dtxsid"))
    attach_genomics_results(data, active_tree, phrasing)
    from genomics.efdr import load_efdr
    from rendering.genomics_appendix import attach_genomics_appendix
    efdr = load_efdr(body.get("dtxsid"))
    if efdr:
        from pipeline.method_profile import session_method
        method = session_method(body.get("dtxsid")).efdr_generation()
    else:
        method = None
    attach_genomics_appendix(data, active_tree, efdr, phrasing, method)
    from common.dtxsid import is_valid_dtxsid
    from rendering.organ_descriptions import attach_organ_descriptions, study_weighed_organs
    _dtx = body.get("dtxsid", "")
    attach_organ_descriptions(data, study_weighed_organs(_dtx) if is_valid_dtxsid(_dtx) else [],
                              _definition_fact(_dtx, "organ_descriptions"),
                              _definition_fact(_dtx, "organ_description_order"))
    # The gene set figures' sections, as the session-export path places them
    # (rendering.genomic_figures).
    if is_valid_dtxsid(_dtx):
        from pipeline.session_store import SESSIONS_DIR, latest_session_cache
        from rendering.genomic_figures import attach_genomic_figures
        _charts = latest_session_cache(SESSIONS_DIR / _dtx, "_cache_charts_*.json")
        if _charts is not None:
            from common.session_files import read_json_file
            attach_genomic_figures(data, active_tree, phrasing, read_json_file(_charts))
    name_report_in_peer_review(data)
    return data


def build_test_article_forms(
    name: str,
    abbreviation: str = "",
    casrn: str = "",
    dtxsid: str = "",
    pubchem_cid: str = "",
    ec_number: str = "",
) -> dict:
    """
    Build the complete test article identity object with pre-computed name
    forms for every structural position in the NIEHS report template.

    The NIEHS Report 10 (NBK589955) follows strict conventions for how the
    test article is named in different parts of the document.  These are
    not stylistic choices — they reflect a deliberate pattern:

      - Formal positions (titles, captions, headers) always use the full
        IUPAC/common name.  Never abbreviated.
      - Each H1 section re-introduces the abbreviation in its first sentence,
        as if the reader entered via the Table of Contents.
      - The Background section's first mention is the only place that lists
        ALL external identifiers (CASRN, DTXSID, PubChem CID, EC number).
      - After the first-mention introduction, the abbreviation is used
        exclusively for the remainder of that section.
      - "test article" and "the chemical" are used as generic procedural
        nouns only in Methods contexts where the protocol action (not the
        chemical identity) is the focus.

    Each form entry has:
      - "text": the rendered string for that context
      - "placement": list of template positions where this form is used

    The placement tags are consumed by the renderers to select the
    correct form at each structural position.  They also serve as
    documentation for human readers of the data.

    Args:
        name:         Full chemical name (e.g., "Perfluorohexanesulfonamide")
        abbreviation: Short form used in prose (e.g., "PFHxSAm")
        casrn:        CAS Registry Number (e.g., "41997-13-1")
        dtxsid:       DSSTox Substance Identifier (e.g., "DTXSID50469320")
        pubchem_cid:  PubChem Compound ID (e.g., "11603678")
        ec_number:    European Commission number (e.g., "816-398-1")

    Returns:
        Dict with raw identity fields and a "forms" sub-dict containing
        all pre-computed name forms with placement metadata.
    """
    # --- Compute the form strings ---

    # Title pages: "Perfluorohexanesulfonamide (CASRN 41997-13-1)"
    # Used on cover page and inner title page where the full formal
    # identification is required, but not the working abbreviation.
    title_text = name
    if casrn:
        title_text += f" (CASRN {casrn})"

    # Running header: just the full name, no parentheticals.
    # The NIEHS header is: "In Vivo Repeat Dose Biological Potency Study
    # of Perfluorohexanesulfonamide in Sprague Dawley Rats"
    # The name must fit in a ~270pt centered box, so brevity matters.
    running_header_text = name

    # Section intro: "Perfluorohexanesulfonamide (PFHxSAm)"
    # Re-introduces the abbreviation at the start of each H1 section
    # so readers who jump via TOC get the full-name-to-abbreviation mapping.
    section_intro_text = name
    if abbreviation:
        section_intro_text += f" ({abbreviation})"

    # Background intro: the kitchen-sink first mention with ALL identifiers.
    # "Perfluorohexanesulfonamide (PFHxSAm) (CASRN: 41997-13-1, U.S. EPA
    #  Chemical Dashboard: DTXSID50469320, PubChem CID: 11603678, European
    #  Committee Number: 816-398-1)"
    # This is the only place in the entire report where all IDs appear.
    bg_intro_text = name
    if abbreviation:
        bg_intro_text += f" ({abbreviation})"

    id_parts = []
    if casrn:
        id_parts.append(f"CASRN: {casrn}")
    if dtxsid:
        id_parts.append(
            f"U.S. Environmental Protection Agency [EPA] Chemical "
            f"Dashboard: {dtxsid}"
        )
    if pubchem_cid:
        id_parts.append(f"PubChem CID: {pubchem_cid}")
    if ec_number:
        id_parts.append(f"European Committee Number: {ec_number}")
    if id_parts:
        bg_intro_text += " (" + ", ".join(id_parts) + ")"

    # Prose: abbreviation only (or full name if no abbreviation exists).
    # Used everywhere in body text after the section's first-mention intro.
    prose_text = abbreviation if abbreviation else name

    # Table captions: always the full name, never abbreviated.
    # "Summary of Body Weights of Male Rats Administered
    #  Perfluorohexanesulfonamide for Five Days"
    table_caption_text = name

    # Procedural: "test article" — generic noun used in Methods sections
    # when the focus is on the protocol action, not the chemical identity.
    # Only ~2 uses in the entire NIEHS report.
    procedural_text = "test article"

    # Reference list: full name as it appears in citation titles/URLs.
    reference_text = name

    return {
        # --- Raw identity fields ---
        # Preserved so downstream consumers can recompute forms or use
        # individual fields (e.g., DTXSID for database links).
        "name": name,
        "abbreviation": abbreviation,
        "casrn": casrn,
        "dtxsid": dtxsid,
        "pubchem_cid": pubchem_cid,
        "ec_number": ec_number,

        # --- Pre-computed name forms ---
        # Each form has a "text" string and a "placement" list documenting
        # which template positions consume it.  The renderers use
        # these form keys (ta.forms.title, ta.forms.prose, etc.) to select
        # the correct name form at each structural position.
        "forms": {
            "title": {
                "text": title_text,
                "placement": ["cover_page", "inner_title_page"],
            },
            "running_header": {
                "text": running_header_text,
                "placement": ["page_header"],
            },
            "section_intro": {
                "text": section_intro_text,
                "placement": [
                    "abstract_first_sentence",
                    "methods_first_mention",
                    "results_first_mention",
                    "summary_first_sentence",
                ],
            },
            "background_intro": {
                "text": bg_intro_text,
                "placement": ["background_first_sentence"],
            },
            "prose": {
                "text": prose_text,
                "placement": ["body_after_intro"],
            },
            "table_caption": {
                "text": table_caption_text,
                "placement": ["all_table_captions"],
            },
            "procedural": {
                "text": procedural_text,
                "placement": ["methods_procedural_context"],
            },
            "reference": {
                "text": reference_text,
                "placement": ["reference_list_entries"],
            },
        },
    }


def _build_methods_sections_from_tree() -> list[dict]:
    """
    Walk the "methods" node in the document tree and build a flat list
    of {"level": N, "heading": "...", "paragraphs": []} dicts matching
    the format expected by the renderers' methods rendering.

    This replaces a hardcoded 20-entry list — the tree is the single
    source of truth for the M&M heading hierarchy.  If a section is
    added or reordered in document_tree.py, the scaffold PDF picks
    it up automatically.
    """
    from document_model.document_tree import find_node, walk_tree

    methods_node = find_node("methods")
    if not methods_node or not methods_node.children:
        return []

    sections: list[dict] = []

    # Pre-order walk of the methods subtree (excluding the heading-only
    # "methods" parent — we start from its children).  Uses the shared
    # walk_tree primitive (ADR-0006) rather than a local re-implementation.
    # Only prose subsections (heading-bearing narrative/heading-only nodes)
    # become methods "sections"; a data table nested under Methods (e.g. the
    # headingless sample-counts-table) renders through its own dispatch and must
    # NOT masquerade as an empty prose section.
    _PROSE_TYPES = {"narrative", "heading-only"}

    def _visit(node) -> None:
        if node.node_type not in _PROSE_TYPES:
            return
        sections.append({
            "level": node.level,
            "heading": node.title,
            # Stable binding the renderer matches on (methods_subsection_content);
            # carry it so a future title reword can't unlink a subsection's prose.
            "key": node.methods_key,
            "paragraphs": [],
        })

    walk_tree(methods_node.children, _visit)
    return sections


def _definition_fact(dtxsid: str, key: str):
    """One study-level fact of the study's document definition (ADR-0029,
    view_config.study_document_facts: its Foreword, its dose words …), else the
    shared template's."""
    from common.dtxsid import is_valid_dtxsid
    from document_model.view_config import study_document_facts

    if is_valid_dtxsid(dtxsid):
        return study_document_facts(dtxsid)[key]
    from document_model import document_template
    from document_model.document_tree import ACTIVE_TEMPLATE
    return getattr(document_template, f"load_{key}")(ACTIVE_TEMPLATE)


def _series_issn(dtxsid: str) -> str:
    """The series ISSN the study's document definition states (its book_meta,
    ADR-0029 — the NIEHS Report series has had two), else the shared
    template's; empty when neither states one."""
    from common.dtxsid import is_valid_dtxsid
    from document_model.view_config import study_document_facts

    if is_valid_dtxsid(dtxsid):
        meta = study_document_facts(dtxsid)["book_meta"]
    else:
        from document_model.document_template import load_book_meta
        from document_model.document_tree import ACTIVE_TEMPLATE
        meta = load_book_meta(ACTIVE_TEMPLATE)
    return str((meta.get("series") or {}).get("issn") or "")


def scaffold_report_data(
    chemical_name: str = "Test Article",
    casrn: str = "000-00-0",
    dtxsid: str = "DTXSID0000000",
) -> dict:
    """
    Generate a complete report data dict with placeholder content for every
    section defined in the NIEHS Report 10 document-tree template.

    Purpose: produce a full-structure scaffold PDF that shows the exact page
    flow of a canonical NIEHS report — title page, roman-numeral front matter,
    TOC, tables list, all body sections with hard page breaks, landscape pages
    for wide dose-response tables, genomics tables with GO/gene descriptions,
    and arabic-numbered body pages.  Every conditional branch in the template
    is exercised so the user can see where content will appear.

    The placeholder text is marked with «angle quotes» to make it visually
    obvious which content is placeholder vs. real.  When real content is
    supplied for a section, it simply replaces the placeholder dict entry.

    Args:
        chemical_name: Chemical name to use in titles and captions.
        casrn: CASRN string for the title page.
        dtxsid: DSSTox substance identifier.

    Returns:
        A dict ready to overlay real content onto via marshal_export_data()
        (or to render as-is for a scaffold-only preview).
    """
    # --- Placeholder helper ---
    # Wraps text so it's clearly identifiable as scaffold content.
    def ph(text: str) -> str:
        return f"\u00ab{text}\u00bb"

    # Build the test article identity with all name forms.
    ta = build_test_article_forms(
        name=chemical_name,
        abbreviation="PFHxSAm" if chemical_name == "Perfluorohexanesulfonamide" else "",
        casrn=casrn,
        dtxsid=dtxsid,
        pubchem_cid="11603678" if dtxsid == "DTXSID50469320" else "",
        ec_number="816-398-1" if casrn == "41997-13-1" else "",
    )

    # Title uses the running_header form (full name, never abbreviated)
    full_title = _build_full_title(ta)

    # --- Shorthand for name forms ---
    # These pull the pre-computed text strings from the test article forms
    # so the scaffold placeholder content uses the correct name form in
    # each structural context, just like the real report would.
    ta_intro = ta["forms"]["section_intro"]["text"]       # "Full Name (Abbrev)"
    ta_bg = ta["forms"]["background_intro"]["text"]       # "Full Name (Abbrev) (CASRN..., DTXSID...)"
    ta_prose = ta["forms"]["prose"]["text"]               # "Abbrev" or full name
    ta_caption = ta["forms"]["table_caption"]["text"]     # "Full Name"

    # --- Results sub-structures: heading-only scaffolds ---
    # These show the H2 headings that will appear in the Results section
    # but with no narrative text and no table data.  When real .bm2 data
    # is uploaded, the apical_sections entries get populated with actual
    # dose-response tables and LLM-generated narrative.

    # Apical sections — H2 headings matching NIEHS Report 10 structure.
    # Empty table_data means no tables render, but the heading appears
    # in the TOC and the section is visible in the document flow.
    apical_sections = [
        {
            "title": "Animal Condition, Body Weights, and Organ Weights",
            "caption": "",
            "compound": chemical_name,
            "dose_unit": None,   # the scaffold has no tables; no unit is assumed
            "narrative": [],
            "table_data": {},
            "footnotes": [],
        },
        {
            "title": "Clinical Pathology",
            "caption": "",
            "compound": chemical_name,
            "dose_unit": None,   # the scaffold has no tables; no unit is assumed
            "narrative": [],
            "table_data": {},
            "footnotes": [],
        },
    ]

    # Internal Dose Assessment — heading only, no table.
    internal_dose = {
        "paragraphs": [],
    }

    # BMD Summary — heading only, empty endpoints list.
    # The template checks endpoints.len() > 0, so the heading renders
    # but no table appears.
    bmd_summary = {
        "paragraphs": [],
        "endpoints": [
            # One placeholder row so the heading and table structure appear
            {"sex": "Male", "endpoint": "—", "bmd": None, "bmdl": None, "loel": "—", "noel": "—", "direction": "—"},
        ],
    }

    # Genomics — section headings for gene set and gene analyses,
    # with organ sub-headings (liver, kidney) but no table data.
    # Per-organ entries (both sexes stacked), matching the reference Tables 9–12
    # and the shape _convert_genomics_cache / buildGenomicsExportSections emit.
    # Empty `sexes` so the scaffold shows the section structure with no data.
    genomics_sections = [
        {"type": "gene_set", "organ": "liver", "caption": "",
         "sexes": [], "go_descriptions": []},
        {"type": "gene_set", "organ": "kidney", "caption": "",
         "sexes": [], "go_descriptions": []},
        {"type": "gene", "organ": "liver", "caption": "",
         "sexes": [], "gene_descriptions": []},
        {"type": "gene", "organ": "kidney", "caption": "",
         "sexes": [], "gene_descriptions": []},
    ]

    # --- Materials and Methods (structured H2/H3 hierarchy) ---
    # DERIVED FROM THE DOCUMENT TREE — not hardcoded.
    # Walks the "methods" node's children recursively to build the same
    # {"level": N, "heading": "..."} dicts from the tree.  This means
    # adding/removing/reordering M&M subsections in document_tree.py
    # automatically updates the scaffold PDF without touching this file.
    methods_sections = _build_methods_sections_from_tree()

    # ================================================================
    # ASSEMBLE THE COMPLETE SCAFFOLD
    #
    # Content is split into two categories:
    #
    #   BOILERPLATE — text that is identical (or near-identical) across
    #   all NIEHS reports in this series.  Taken verbatim from the
    #   NIEHS Report 10 PDF (NBK589955).  These sections are pre-filled
    #   because they don't depend on study-specific data.
    #
    #   EMPTY — sections whose content is entirely study-specific.
    #   These show the heading (so the full TOC structure is visible)
    #   but contain no body text.  When real content is generated,
    #   it replaces the empty entry.
    # ================================================================

    issn = _series_issn(dtxsid)
    data = {
        # --- Metadata ---
        "title": full_title,
        "author": "5dToxReport",
        "running_header": full_title,
        "chemical_name": chemical_name,
        "casrn": casrn,
        "dtxsid": dtxsid,
        "report_number": ph("NIEHS Report XX"),
        "report_date": ph("Month Year"),
        "issn": issn,
        # Supplier strain designation for the cover, e.g. "(Hsd:Sprague
        # Dawley® SD®)": front matter only — never in the study data.
        "strain": "",
        "report_series": "NIEHS Report Series",
        # Test article identity with all name forms
        "test_article": ta,

        # ==============================================================
        # FRONT MATTER — BOILERPLATE
        # ==============================================================

        # --- Foreword ---
        # The series' fixed text, as the study's document definition states it
        # (its `foreword:`, ADR-0029): each paragraph an INLINE-CONTENT list
        # (render_common's inline model) — plain-string runs and ext-link units,
        # rendered as real links on every surface.
        "foreword": {"paragraphs": _definition_fact(dtxsid, "foreword")},
        # The words the headings name the dose by, per route ("Dose Selection
        # Rationale" for gavage, "Exposure Concentration …" for inhalation),
        # filled into this study's tree by document_tree.study_tree.
        "dose_terms": _definition_fact(dtxsid, "dose_terms"),

        # --- Authors / Contributors (ADR-0028: two front-matter parts) ---
        # Names are study-specific (front_matter.json) → empty until supplied.
        "authors": {"paragraphs": []},
        "contributors": {"paragraphs": []},

        # --- Peer Review ---
        # Boilerplate template text from NIEHS Report 10 page viii.
        # The report title is inserted dynamically; the rest is verbatim.
        "peer_review": {"paragraphs": [
            f"This report was modeled after the NTP Research Report on In Vivo Repeat Dose Biological Potency Study of Triphenyl Phosphate (CAS No. 115-86-6) in Male Sprague Dawley (Hsd:Sprague Dawley\u00ae SD\u00ae) Rats (Gavage Studies) (https://doi.org/10.22427/NTP-RR-8), which was reviewed internally at the National Institute of Environmental Health Sciences and peer reviewed by external experts. Importantly, these reports employ mathematical model-based approaches to identify and report potency of dose-responsive effects and do not attempt more subjective interpretation (i.e., make calls or reach conclusions on hazard). The peer reviewers of the initial 5-day research report determined that the study design, analysis methods, and results presentation were appropriate. The study design, analysis methods, and results presentation employed for this study are identical to those previously reviewed, approved, and reported; therefore, following internal review, the NIEHS Report on the {full_title} was not subjected to further external peer review.",
        ]},

        # --- Publication Details ---
        # Structure is boilerplate.  DOI and report number are
        # study-specific → shown as placeholders.
        # DOI and Report Series Number are assigned by NIEHS only at
        # publication, so they are genuinely unknown pre-publication.  Render
        # them as plain "to be assigned" text rather than ph()-wrapped scaffold:
        # the guillemets ph() adds ("«...»") are non-ASCII and rendered as
        # mojibake ("Â¿") in the compiled PDF, and a placeholder marker should
        # never ship in a deliverable regardless.  The other four lines are
        # real, known values.
        "publication_details": {"paragraphs": [
            "Publisher: National Institute of Environmental Health Sciences",
            "Publishing Location: Research Triangle Park, NC",
            *([f"ISSN: {issn}"] if issn else []),
            "DOI: to be assigned upon publication",
            "Report Series: NIEHS Report Series",
            "Report Series Number: to be assigned upon publication",
        ]},

        # --- Acknowledgments ---
        # Boilerplate template.  Contract numbers are study-specific
        # but the structure and lead-in sentence are standard.
        "acknowledgments": {"paragraphs": [
            "This work was supported by the Intramural Research Program at the National Institute of Environmental Health Sciences (NIEHS), National Institutes of Health and performed for NIEHS under contract.",
        ]},

        # --- Abstract ---
        # Structure is boilerplate (Background/Methods/Results/Summary
        # labeled subsections).  Content is study-specific → empty.
        "abstract": {"sections": [
            {"label": "Background", "text": ""},
            {"label": "Methods", "text": ""},
            {"label": "Results", "text": ""},
            {"label": "Summary", "text": ""},
        ]},

        # ==============================================================
        # BODY — EMPTY (study-specific, headings only)
        # ==============================================================

        # --- Background ---
        # Heading shown; content is study-specific.
        "background": {"paragraphs": []},

        # --- Materials and Methods ---
        # Full H2/H3 heading hierarchy shown (matching NIEHS Report 10
        # TOC exactly), but paragraph content is empty.  This ensures
        # the TOC shows the complete expected structure.
        "methods": {"sections": methods_sections},

        # --- Results: Apical Endpoints ---
        # Table structure shown with headings but no data rows.
        # Landscape page breaks still triggered by the 10-dose design.
        "apical_sections": apical_sections,

        # --- Results: Internal Dose Assessment ---
        # Heading + empty table structure.
        "internal_dose": internal_dose,

        # --- Results: BMD Summary ---
        # Heading + empty table structure.
        "bmd_summary": bmd_summary,

        # --- Results: Genomics ---
        # Section headings (Gene Set BMD Analysis, Gene BMD Analysis)
        # with organ sub-headings but no table data.
        "genomics_sections": genomics_sections,
        "gene_set_narrative": {"paragraphs": []},
        "gene_narrative": {"paragraphs": []},

        # --- Summary ---
        # Heading shown; content is study-specific.
        "summary": {"paragraphs": []},

        # --- References ---
        # Empty list — references are study-specific.
        "references": [],
    }

    return data


def _ensure_paragraphs(obj) -> dict:
    """
    Normalize a section object to always have a 'paragraphs' key.

    Accepts:
      - A dict with 'paragraphs' key — return as-is
      - A list of strings — wrap in {'paragraphs': [...]}
      - A single string — wrap in {'paragraphs': [str]}

    This lets callers pass either the full dict or just the paragraphs.
    """
    if isinstance(obj, dict):
        return obj
    if isinstance(obj, list):
        return {"paragraphs": obj}
    if isinstance(obj, str):
        return {"paragraphs": [obj]}
    return {"paragraphs": []}
