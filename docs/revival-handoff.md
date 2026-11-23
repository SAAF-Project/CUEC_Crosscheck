# CUEC revival review handoff, 23 November 2026

Local branch `codex/saaf-2027-cuec` starts from the existing PR #7 head
`ac1af420d4e0ff36ae4504e13499948a619dfeac`. All original commits and author/coauthor
records are preserved, including MartinUzik-Reanda's implementation and izzetp's
criteria contribution. This repair is an append-only update of the existing contribution, not a replacement
implementation or an approval. Original history and credit remain intact. No merge,
closure, owner acceptance or live provider run is implied.

Read review sources: immistyle's CHANGES_REQUESTED review of 19 November and
izzetp's issue comment `7024287670` on the same date. This handoff does not assert
that DeLangeL98 approved PR #4; where review evidence is absent, the safe wording
is “drafted with DeLangeL98 as auditor,” pending confirmation by the people involved.

Implemented and reproduced in tests:

- Control references are recognized only in headings/first table cells. Prose
  standards such as SOC-2/NIST-800/COVID-19 do not become invented control IDs.
  Common compact, dotted and spaced formats are covered.
- Organizational descriptions must be source excerpts under the cited control.
  A genuine ID beside invented text no longer appears verified.
- Each gap finding binds to exactly one actual Partial/No match CUEC with the
  correct risk; duplicate, missing and unrelated findings fail closed.
- JSON uses a proper decoder, separate unique labels and explicit shape checks.
  String brackets, escaped quotes and prose mentions no longer confuse parsing;
  missing GAP_FINDINGS cannot silently reuse CUEC_MATCHES.
- Short complete CUECs, hyphenated PDF-extracted text, invisible characters,
  inline cross-references, ranges and unambiguous UEC/CUEC aliases are covered.
- Incomplete runs export no gap findings, and overwrite the findings file with
  an empty list to avoid stale prior output. A status sidecar records reasons and
  SHA-256 hashes of the exact extracted input text, not a later read of the files.
- Initialization invalidates earlier output before file/key checks. Existing
  complete findings cannot survive a missing credential/file or provider failure.
  Every invocation has a fresh run ID; attempted/completed model stages and an
  uncertain provider outcome are persisted before calls. Inventory/crosscheck
  exceptions stop without resubmission; SDK automatic retries are disabled.
- The attribution scorer uses the new source-description check. Its stand-in
  model remains explicitly synthetic. CI's “Proof Run” label was corrected.

Validation: `python -B -m unittest discover -s tests -q` runs 78 offline tests
with additional parameterized subcases and scripted model/logging stand-ins.
They pass on Python 3.9 without installed SDKs and in an isolated Python 3.12
environment with the original pinned requirements installed. `pip check` and
real PDF/DOCX/TXT synthetic parser smoke also pass. No credentials or model
network calls are used. `scripts/check_standards.py` still reports the existing nine standards
and ten LLM-check definitions. That structural result is not functional maturity
or evidence that the ten LLM checks have passed. `git diff --check` passed.

Remaining release work: human re-review of this diff, CODEOWNERS mandate decision
by the authorized maintainer, a current reviewed
secret/advisory scan, and an explicitly authorized bounded live run on realistic
synthetic PDF/DOCX data with the pinned dependencies. No live budget was spent or
invented. Section/page-only control references remain deliberately unsupported;
custom layouts/OCR can still produce Incomplete. The runtime has no authenticated
human signoff, tenant isolation or real-data approval from this repair.

After the original maintainers accept and merge the repaired #7, they can decide
whether #4 is superseded. Do not close #4 merely because this local repair exists.

The final repair also includes the pinned canonical finding schema and an offline validator for its exact vocabulary, duplicate-JSON-key rejection, preflight schema integrity checks and nine new contract tests. A separate CI smoke exercises real installed PDF/DOCX/TXT parsers using generated synthetic inputs. Structural nine-file presence remains separate from human review, model evaluations and actual production readiness.
