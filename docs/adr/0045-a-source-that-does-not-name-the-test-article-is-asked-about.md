# ADR-0045: A source that does not name the test article is asked about; a model's reading is a suggestion

Date: 2026-12-14. Status: Accepted (the maintainer chose: the check on the sources
gathered for the Background and those a person added; a miss is a flag the person
validating answers before the reference counts as validated; the title and the text
the writer was given are searched; and a model may be asked to read the citing
sentences against the source, as a suggestion).

## Context

The customer asked that a citation "refers to the right chemical" (2026-12-09). The
two verdicts of ADR-0043 ask whether the entry is the work, and whether the source
supports the sentence. Neither asks whether the source is about the test article at
all. A Background is written from public documents found by the chemical's
identifiers, and a document of an isomer, of a compound of a similar name, or of a
class the chemical belongs to can be among them.

A program cannot say such a source is wrong: a rightly cited source need not name the
chemical, and a wrong one may name it in passing. It can say that a source does not
name it.

## Decision

1. **The question is asked of two origins.** Sources gathered for the Background and
   sources a person added. Not of the knowledge base's papers (about a gene or a
   pathway), the boilerplate library (a method, a program), or a document among the
   study's own files.
2. **What is searched, and for what** (`rendering/reference_chemical.py`). The
   reference's entry as printed, and the text the writer was given of the source where
   that is on record: the document read, or a paper's abstract, read back from the
   recorded prompt of the Background's last run
   (`narrative.background_writer.documents_said`, the inverse of the two formatters
   that lay the prompt out). Searched for: the study's name of the chemical, its CAS
   number and its DTXSID, and the names the sources were gathered by (the IUPAC name
   and the synonyms of the chemical's public record), which a Background run keeps
   from now on. A name is found as whole words, whatever its punctuation; a synonym
   shorter than six characters is not searched for. Derived on every read; nothing is
   stored.
3. **A source that names it nowhere carries a third verdict**
   (`rendering/reference_verdicts.py`, `chemical`): it is rightly cited for this
   chemical. Validated or rejected, and either answer says why, since a program found
   no reason of its own. It is part of what settles the reference, it is counted with
   the other verdicts, and publishing waits for it as for them. It holds while the
   entry reads the same.
4. **A model's reading is a suggestion** (`narrative/citation_reading.py`). A person
   may ask a language model, for one reference whose text is on record, whether what
   each citing sentence states is about the test article according to the source: yes,
   no, or cannot tell, with the words of the source the answer rests on. The answers
   (`reference_readings.json`) are shown beside the sentences as a model's reading.
   They are no verdict and count toward nothing. They hold while the sentence is still
   printed citing the source and the source's text is what the reading was made on.
   The sentences and the text go only to a model the study's data may go to
   (`narrative.model_policy`); a long text is sent as its beginning and the passages
   around each mention of the chemical.

## What was given up

- A source whose text is not on record (a source added by a person; a source the
  writer was given the entry of and nothing more) is searched by its entry alone, and
  is flagged more often than its content would warrant. The page says so.
- The search knows the names on record. A Background written before runs kept the
  names its sources were gathered by is searched by the study's name, CAS number and
  DTXSID only: on the published NIEHS-13 report that flags 1 of 19 sources, a
  monograph that uses another name of the chemical.
- A source that names the chemical in passing and is about another is not flagged.
  That is what the second verdict of ADR-0043, and the model's reading, are for.
