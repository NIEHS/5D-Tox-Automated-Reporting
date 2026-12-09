"""
pipeline.file_kinds — reading the file check's fingerprints.

The file check describes every file of a study with a fingerprint: a
``bmdx_pipe.FileFingerprint`` while the pool is in memory, a plain dict once it
is read back from ``_fingerprints.json``.  The modules that read one kind of
file for themselves (the study facts workbook, the report definition, the
excluded values, the team's benchmark dose analyses, the synthetic-null
analyses, the PDFs) all start the same way: find their files among the
fingerprints.  This is that start, written once.

A leaf: it imports no other first-party module.
"""

from __future__ import annotations


def fp_get(fp, key: str, default=None):
    """One field of a fingerprint, whether a FileFingerprint or a dict."""
    return fp.get(key, default) if isinstance(fp, dict) else getattr(fp, key, default)


def named_files(fps: dict, *, data_type: str | None = None,
                file_type: str | None = None) -> dict[str, str]:
    """{file id: file name} of the fingerprints of one kind of data
    (``data_type``), of one kind of file (``file_type``), or of both."""
    return {
        fid: fp_get(fp, "filename") for fid, fp in fps.items()
        if (data_type is None or fp_get(fp, "data_type") == data_type)
        and (file_type is None or fp_get(fp, "file_type") == file_type)
    }
