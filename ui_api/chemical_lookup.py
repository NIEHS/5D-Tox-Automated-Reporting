"""
ui_api.chemical_lookup — the chemical a DTXSID names (PubChem; CTX when it is
set up), looked up once and kept for ten minutes, and its structure drawing.

A lookup is offered to a person to confirm; nothing is written to a study
here. Re-exported by ``ui_api.studies``.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from safeguards.refusals import StudyRefusal
from ui_api.session_relations import require_study_id

# ---------------------------------------------------------------------------
# The chemical a DTXSID names (PubChem; CTX when a key is set)
# ---------------------------------------------------------------------------

# Looked-up identities, so the confirm step and the create agree (10 minutes).
_LOOKUP_TTL_S = 600
_LOOKUPS: dict[str, tuple[float, dict]] = {}
_LOOKUP_LOCK = threading.Lock()


def _now_z() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def lookup_chemical(dtxsid: str, *, fresh: bool = False) -> dict:
    """The chemical a DTXSID names, from PubChem (and the EPA CTX service when
    its key is set): ``{dtxsid, identity: {name, casrn, pubchem_cid,
    molecular_formula, molecular_weight, iupac_name, inchikey}, dtxsid_matched,
    service, say_source, structure_url, looked_up_at, needs, needs_say}``.

    ``needs``: what the lookup could not give and the person is asked for,
    ``["casrn"]`` when the service gives no CAS number, else ``[]``. It is an
    ask, not a block (the maintainer, 2026-10-16, revised: only the DTXSID is
    required): the study can be created without it, and the CAS number then
    shows as pending. ``needs_say`` says so in plain words (None when nothing
    is asked).

    ``dtxsid_matched``: the service lists this DTXSID for the compound (PubChem's
    full synonym list, or CTX returned it). Refuses ``identity_not_found`` when
    no compound answers, ``identity_lookup_unreachable`` when the service could
    not be asked (never a made-up name). A found result is kept 10 minutes."""
    import os
    from narrative import chem_resolver as cr

    require_study_id(dtxsid)
    with _LOOKUP_LOCK:
        hit = _LOOKUPS.get(dtxsid)
    if hit and not fresh and time.monotonic() - hit[0] < _LOOKUP_TTL_S:
        return dict(hit[1])

    ctx = bool(os.environ.get("CTX_API_KEY"))
    service = "PubChem" + (" and CTX" if ctx else "")
    with cr.recording_failures() as failures:
        found = cr.resolve_chemical(dtxsid, "dtxsid")
        synonyms = cr.pubchem_synonyms(found.pubchem_cid) if found.pubchem_cid else []
    if not found.pubchem_cid or not found.name:
        if failures:
            raise StudyRefusal("identity_lookup_unreachable",
                               f"{service} request failed: {failures[0]}", 503,
                               {"service": service, "id": dtxsid})
        raise StudyRefusal("identity_not_found",
                           "; ".join(found.resolution_notes) or f"no compound for {dtxsid}",
                           404, {"service": service, "id": dtxsid})
    matched = dtxsid in synonyms or (ctx and found.dtxsid == dtxsid and not failures)
    result = {
        "dtxsid": dtxsid,
        "identity": {"name": found.name, "casrn": found.casrn or None,
                     "pubchem_cid": found.pubchem_cid,
                     "molecular_formula": found.molecular_formula or None,
                     "molecular_weight": found.molecular_weight or None,
                     "iupac_name": found.iupac_name or None, "inchikey": found.inchikey or None},
        "dtxsid_matched": bool(matched),
        "service": service,
        "say_source": f"Looked up in {service} just now."
                      + ("" if ctx else " The CompTox (CTX) lookup is not set up on this server."),
        "structure_url": f"/api/v2/chemicals/{dtxsid}/structure.png",
        "looked_up_at": _now_z(),
        # What the person is asked for: the CAS number, when the service gives
        # none. An ask, not a block (decided 2026-10-16, revised).
        "needs": [] if found.casrn else ["casrn"],
        "needs_say": None if found.casrn else (
            f"{service} gives no CAS number for {found.name}. It can be typed when it is "
            "known; it is recorded as stated by a person. Otherwise it shows as pending."),
    }
    with _LOOKUP_LOCK:
        _LOOKUPS[dtxsid] = (time.monotonic(), dict(result))
    return result


def cached_lookup(dtxsid: str) -> dict | None:
    """The lookup of the DTXSID that found a chemical in the last 10 minutes,
    or None. No network: a create with its identity pending uses it to refuse
    leaving pending a chemical the lookup did find."""
    with _LOOKUP_LOCK:
        hit = _LOOKUPS.get(dtxsid)
    if hit and time.monotonic() - hit[0] < _LOOKUP_TTL_S:
        return dict(hit[1])
    return None


def chemical_structure(dtxsid: str) -> bytes:
    """The compound's structure picture (PNG) for a DTXSID; refuses
    ``structure_unavailable`` when the service returns none."""
    from narrative import chem_resolver as cr
    found = lookup_chemical(dtxsid)
    png = cr.structure_png(found["identity"]["pubchem_cid"])
    if not png:
        raise StudyRefusal("structure_unavailable",
                           f"PubChem returned no structure picture for CID "
                           f"{found['identity']['pubchem_cid']}", 404, {"service": "PubChem"})
    return png
