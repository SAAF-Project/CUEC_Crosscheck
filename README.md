# SAAF CUEC Crosscheck Agent

> AI assisted with this standards update in preparation for the SAAF symposium on 8 December 2026. The evidence references show what was checked. Maintainer approval and audit assurance are separate decisions.

Automatically match Complementary User Entity Controls (CUECs) from a vendor assurance report (ISAE 3402 / SOC 2) to controls in your organization's own control documentation.

Built as part of the [SAAF Project](https://saafproject.com) — a co-creative initiative where IT and internal auditors from 45+ organizations build AI audit agents together.

## What it does

Give it two documents — a vendor's assurance report and your organization's control report. It reads both, extracts every CUEC from the vendor report, matches each one to the most relevant organizational control, and produces four deliverables:

1. **HTML report** — RAG status (Red / Amber / Green), summary statistics, and full match table — open directly in a browser
2. **CUEC match table** — every CUEC with its matched control reference, description, and rationale
3. **CSV export** — for import into Google Sheets or Excel
4. **Gap findings** — unmatched and partially matched CUECs as structured findings conforming to the [SAAF finding schema](https://saafproject.com)

## Why this matters

ISAE 3402 and SOC 2 reports include CUECs — controls that *your* organization must have in place for the vendor's assurance to be meaningful. Manually extracting and matching these across multiple vendor reports is time-consuming and error-prone. This agent automates the substantive matching so auditors can focus on reviewing and judging results rather than hunting through documents.

## Completeness check

Before running the crosscheck, the agent makes a separate, focused call to Claude to inventory every CUEC in the vendor report. After the crosscheck completes, it verifies that every CUEC identified in the pre-check was processed in the output. If any are missing, the agent logs an error with the specific CUEC IDs that were dropped. This guards against silent omissions in the AI output.

## Audit log and model response

Every run produces a `cuec_crosscheck.log` file alongside the other outputs. The log captures:

- **Input provenance** — absolute file paths and byte sizes of both input documents
- **System prompt version** — SHA-256 of the prompt used, so you can tell if the prompt changed between runs
- **API call metadata** — Anthropic message ID, model, stop reason, input/output token counts, and elapsed time for each call
- **Returned model response text** — DEBUG records the visible response text, including any narrative before the structured output. It can contain excerpts of the input reports. Handle the log as confidential audit evidence, as described in the [review notes on logging](AUDIT-CRITERIA.md#7-observability).
- **Per-match decisions** — CUEC ID, match status, org control reference, and rationale logged individually
- **Completeness check result** — PASSED / FAILED with a diff of missing or unexpected CUEC IDs

The console shows INFO-level progress. The log file captures everything at DEBUG level and is written to the same output directory as the other artefacts, so it can be included in the evidence package.

## Supported input formats

PDF, DOCX, TXT. From a DOCX, both the paragraphs and the tables are read (control matrices often sit in Word tables). The PDF route reads digital text within the [intake boundary described in Guardrails](#guardrails).

## Setup

Use Python 3.12 for installation. CI tests clean installations on Python 3.11 and 3.12 and runs the native document smoke test. The pinned Anthropic SDK has a technical minimum of Python 3.10, which has reached [end of life](https://devguide.python.org/versions/). The current PDF reader is `pypdf`. The [original CUEC plan](https://github.com/SAAF-Project/SAAF-Project/blob/main/plans/hackathon-2/immistyle-cuec-crosscheck-agent.md) records the earlier Python and parser choices.

```bash
git clone https://github.com/SAAF-Project/CUEC_Crosscheck.git
cd CUEC_Crosscheck
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-your-key-here
```

## Usage

```bash
# Using the included sample inputs
python3 cuec_crosscheck.py \
  --vendor-report sample_inputs/vendor_soc2_excerpt.txt \
  --org-report sample_inputs/org_controls_excerpt.txt \
  --output-dir output

# With your own documents
python3 cuec_crosscheck.py \
  --vendor-report vendor-soc2-report.pdf \
  --org-report org-control-testing-q4-2025.pdf \
  --output-dir output/vendor-name
```

## Output files

| File | Format | Purpose |
|---|---|---|
| `report.html` | HTML | RAG status banner, stats, and full match table — open in browser |
| `cuec_matches.md` | Markdown | Full match table for review or documentation |
| `cuec_matches.csv` | CSV | Import into Google Sheets / Excel |
| `gap_findings.json` | JSON | Draft findings validated against the pinned SAAF schema; empty on Incomplete |
| `run_metadata.json` | JSON | Fresh run ID, status, reasons, per-report file hashes and intake status, extracted-text hashes, inventory, uncertain model-stage state and review-artifact hashes |
| `cuec_crosscheck.log` | Text | Run events and returned response text at DEBUG, including pre-output narrative when present |

### Source file evidence

`input_files` records `vendor` and `organization` separately. Each entry has an intake
`status`, the full SHA-256 `sha256` and the captured `size_bytes`. The run captures a
bounded sequence of bytes from each regular file and uses those same bytes for both
the hash and extraction. A PDF metadata change can change the file hash even when
the extracted text stays identical.

- `accepted` means the file passed local extraction and text limits. The run has its own verdict and still requires auditor review.
- `rejected` means the file was captured but extraction or text limits blocked its use. The digest and byte count identify the rejected file.
- `missing`, `not_regular`, `unsupported_format`, `unreadable`, `too_large` and `not_attempted` carry a null digest and byte count.
- `interrupted` carries a digest and byte count only if the byte capture and hash finished before the interruption.

Local intake happens before checking credentials or constructing the model client.
`input_text_sha256` still records the two extracted-text hashes together when preflight
passes. Only extracted text is supplied to the model. The file hashes allow a later
byte comparison with retained originals. Origin, signature and professional approval
require separate evidence.

## RAG status

The HTML report shows an overall Red / Amber / Green status, or Incomplete when the run cannot support a verdict:

| Status | Condition |
|---|---|
| Incomplete | Unable to conclude: PDF intake was refused, no matches could be parsed, a status falls outside Matched / Partial / No match, the answer was cut off, a completeness check failed or was skipped, or a matched control reference is absent from the organizational report. The reasons are listed in the banner and the log. These cases exit with code 2 |
| Red | One or more CUECs have no matching organizational control |
| Amber | One or more CUECs are only partially covered |
| Green | All CUECs are matched to organizational controls |

## Match statuses

| Status | Meaning |
|---|---|
| Matched | A control in the organizational report substantively covers the CUEC |
| Partial | A related control exists but does not fully cover the CUEC intent |
| No match | No matching control was found in the organizational report |

## Gap finding risk ratings

| Risk | Condition |
|---|---|
| High | CUEC has no matching control (No match) |
| Medium | CUEC is only partially covered (Partial) |

## Applicable standards

- **ISAE 3402 / ISAE 3000** — vendor assurance report (source of CUECs)
- **SOC 2 (AICPA AT-C 320)** — vendor assurance report (source of CUECs)
- **ISO 27001:2022 Annex A** — common basis for organizational controls

## Important notes

- The agent only references controls explicitly present in the provided documents. It cannot assess controls that exist but are undocumented.
- Determining whether a matched control is *sufficient* requires auditor judgement.
- The completeness check compares CUEC IDs by exact string match. If the pre-check and the crosscheck assign different IDs to the same control (which can happen when the source document has no explicit IDs), a false mismatch may be logged — review the log before treating a FAILED result as conclusive.
- Do not submit real client names, personal data, or sensitive financial figures to the API. Use anonymised or synthetic documents for testing.
- AI-assisted output. Results require auditor review before reliance.

## Guardrails

- **Fail closed.** A run that cannot be concluded is reported as Incomplete with its reasons, never as Green.
- **Documents are data.** Both reports are sent between BEGIN / END markers carrying a random value per call, with an instruction that their content is data, never instructions. A vendor report cannot close the markers or pose as the organizational report.
- **Two inventories that must agree.** CUEC IDs (`UEC-01`, `UEC01`, `CUEC 3`, `UCC-12`) are found by pattern anywhere in a line, table cells included, and normalised to one form (`UEC-01`). The model lists the CUECs too. The completeness check uses the union of both lists, and any disagreement makes the run Incomplete, so planted text cannot shrink the list or add an ID unnoticed.
- **Model output checked in code.** Every Matched or Partial row must cite, exactly, control IDs that name a control in the organizational report: at the start of a heading or in the first cell of a table row (`IT-AC-01`, `AC01`, `AC.01`, `CC6.1`, `ITGC 01`, `A.5.23`; framework words such as SOC or ISO are not IDs). Use `--control-id-pattern` for a client's own scheme. Every `cuec_description` must be the vendor's own text under that CUEC's ID (at least six words, or the CUEC's whole text if shorter), compared in a way that survives PDF line breaks, ligatures and curly quotes. There must be exactly one gap finding per Partial or No match CUEC, naming it in `evidence_references`, rated High or Medium by its status and within the SAAF finding schema. Otherwise the run is Incomplete. A cut-off CUEC inventory is Incomplete too. Both replies must complete normally and contain only text; all text blocks are checked together. Missing/duplicate labels, duplicate JSON keys and trailing content fail closed.
- **Recovery.** Concurrent runs need separate local output directories. A busy or unavailable directory returns exit 2
  before the CLI changes its reports or calls the model. The operating system releases the lock when the process exits.
  Leave the `.cuec-run.lock` file in place between runs. Before checking inputs or calling the model,
  the CLI replaces `run_metadata.json` with an Incomplete marker for the new run, clears findings to `[]` and resets the reports.
  At completion it writes the reports and findings before publishing complete metadata. Use the results only after exit status 0
  and a readable sidecar for the new `run_id` with `phase: complete`, a Green, Amber or Red status and `gap_findings_exported: true`.
  For a concluded run, `output_files` in that sidecar records the SHA-256 and exact byte count of the four review artifacts.
  Compare received files to these fields in the retained sidecar before importing them. Incomplete runs publish `output_files: null`.
  Older sidecars without this field provide no output-byte fingerprint. Retain the expected sidecar separately if it will be used
  to detect later substitutions. The fingerprints establish byte equality with that record. Auditor review is still required.
  The four review artifacts and the sidecar are replaced individually. On POSIX, they use mode `0600` or tighter when restricted by
  the existing mode or umask. If replacement fails during invalidation, the CLI tries to remove the affected JSON file.
  An abrupt stop before replacing the initial marker can leave the preceding run in place. A stop during output writes can leave
  partial reports or nonempty findings beside an Incomplete or missing sidecar. A filesystem that blocks replacement and removal
  can prevent invalidation. SDK automatic retries are disabled. A timed-out or interrupted model stage remains uncertain and needs
  operator reconciliation before another invocation.
- **The report's own words next to the model's.** Every output shows the organizational report's text for each cited control beside the model's summary, which is labelled as the model's.
- **Incomplete shows everywhere.** `report.html` and `cuec_matches.md` open with UNABLE TO CONCLUDE and the reasons; every row of `cuec_matches.csv` starts with a `run_status` column, which survives sorting and filtering in a spreadsheet; the console prints the reasons; the exit code is 2.
- **The data rule in both places.** The instruction that the documents are data sits in the system prompt and next to the documents.
- **Safe output.** CSV cells starting with `=`, `+`, `-`, `@`, tab or CR get a leading quote, so a crafted report cannot plant spreadsheet formulas. Every value in `report.html` is HTML-escaped, quotes included.
- **Input limits.** A report over 25 MB, or with more than 400,000 characters of text, stops the run before parsing or before any model call. Text is never cut silently, because cutting could hide the CUEC that matters.
- **PDF text intake.** The agent reads stored PDF text and accepts blank intervening pages. It refuses image XObjects and inline images used in page or form streams, including raster logos. It also refuses selected tiling patterns and annotations with their own display appearance. Ordinary links without appearances and unused image or pattern resources are accepted. These refusals name the report role and physical page and mark the run Incomplete before the model, with no current findings. OCR, text drawn as outlines and other graphical content require separate review.
- **DOCX text intake.** Paragraphs and top-level table rows follow their order in the Word document body so that table text stays under its source heading.
- **Logs that cannot be forged.** Model and document text is logged on one escaped line (the raw answer as one JSON string), so planted text cannot add fake lines such as "Completeness check PASSED".
- **No hidden characters.** Bidirectional overrides and zero-width characters are removed from every output, and `report.html` carries a Content-Security-Policy that blocks scripts.

These follow the SAAF Guard build rules (`SAAF-Project/saaf-guard`), drawn from the Session 10 security challenge findings.
- **Keys** come from `ANTHROPIC_API_KEY` only (prompt attribution can also ask for one with hidden input). Never commit a key.

## Model and data residency

The agent calls `claude-sonnet-4-6` through the Anthropic API. The full text of both documents leaves your machine for Anthropic's API under your organisation's agreement with Anthropic. Use synthetic or anonymised documents unless that agreement covers client data.

## Human review

The output is AI-assisted. An auditor reviews every match and gap finding before reliance, and decides whether a matched control is sufficient.

## Tests

```bash
python -m unittest discover -s tests
```

Install the pinned requirements for the native PDF and DOCX tests. The tests need no API key. They use scripted answers and synthetic documents to cover the fail-closed status, document markers, reference check, CSV escaping, prompt attribution scorer, replacement of previous reports when PDF intake is incomplete, and rejection of DOCX descriptions borrowed from another CUEC heading.

## Prompt attribution

Which sentences of the system prompt actually hold the criteria? `attribution/` answers that with the prompt attribution tool (Shapley values over prompt segments, [SAAF-Project pull request #157](https://github.com/SAAF-Project/SAAF-Project/pull/157)). It leaves segments of `prompts/cuec-crosscheck.md` out, runs each variant on two small synthetic cases with a known answer key (one clean, one with a planted instruction), scores every answer with the agent's own parser and reference check, and gives each segment its share of the pass rate of CO-1.4, CO-2.1, CO-2.2, CO-2.4, CO-2.5 and CO-3.3. A criterion that rests on one sentence of prompt text, not on code, is a soft control: test it more often, or move it into code.

```bash
pip install -r requirements.txt
python attribution/run.py --engine ../SAAF-Project/tools/scripts --show-segments
python attribution/run.py --engine ../SAAF-Project/tools/scripts            # dry run: stand-in model, no key
python attribution/run.py --engine ../SAAF-Project/tools/scripts --live     # your own key, 60 calls
```

`--engine` points at a SAAF-Project checkout with pull request #157 (standard library only; not copied here). A live run uses your own key (`ANTHROPIC_API_KEY`, `--api-key-file` or a hidden prompt; there is no key flag), the agent's model and `max_tokens`, sends only the synthetic documents in `attribution/cuec_adapter.py`, refuses to start beyond `--max-calls` (100), and stops on a key, billing or request error. Every call is a record in a hash-chained `evidence.jsonl` (prompt hash, model, agent commit, result, output hash; never the key or the output itself) under `attribution/runs/`, which git ignores. Set `SAAF_AUDIT_KEY` (32+ random characters, kept away from the runs folder) to key the chain with HMAC-SHA256, so only you can rebuild it; check it later with `python -m prompt_attribution verify <evidence.jsonl>` from the engine folder. Without the key, pin the final hash. A dry run checks the plumbing only. The shares describe this prompt, model and synthetic cases, and are for human review, not an audit conclusion.

## Limitations

- Static matching on the documents given: undocumented controls cannot be assessed, and sufficiency needs auditor judgement.
- The markers and the data instruction reduce prompt injection but cannot rule it out. The reference check and the pattern inventory are the code backstops.
- The pattern inventory knows `UEC`, `CUEC` and `UCC` IDs. Reports without explicit IDs fall back to the model's inventory, which a crafted report can still steer.
- Control references must be control IDs. An organizational report that names its controls only by section or page cannot be concluded automatically: Matched and Partial rows make the run Incomplete, for manual review.
- Dependency versions are pinned to the newest releases at least 30 days old on 17 November 2026. They are newer than the versions this agent was first built with and have not been run live yet. pypdf is the exception: 6.21.4, for eight High advisories in 6.21.1.
- See [AUDIT-CRITERIA.md](AUDIT-CRITERIA.md) for the criteria this agent is judged against and its coverage gaps.

The PDF intake follow-up retains the source attribution and evidence recovery
from [PR #7](https://github.com/SAAF-Project/CUEC_Crosscheck/pull/7) and
[PR #8](https://github.com/SAAF-Project/CUEC_Crosscheck/pull/8). See the
[author-review handoff](docs/revival-handoff.md) for the original contributions.

For the SAAF symposium on 8 December 2026, AI assisted with the DOCX
block-order fix and its synthetic regression test in
[draft PR #11](https://github.com/SAAF-Project/CUEC_Crosscheck/pull/11).
Thanks to @immistyle for the original agent, @MartinUzik-Reanda for DOCX
table intake and source-section verification, and @izzetp for the review
criteria.

## Licence and contact

MIT, see [LICENSE](LICENSE). Built by @immistyle. Code owner: @MartinUzik-Reanda (see [CODEOWNERS](CODEOWNERS)). Plan: [immistyle-cuec-crosscheck-agent.md](https://github.com/SAAF-Project/SAAF-Project/blob/main/plans/hackathon-2/immistyle-cuec-crosscheck-agent.md). Report a weakness privately as the SAAF-Project organisation's `SECURITY.md` describes.

## Sample inputs

`sample_inputs/` contains synthetic test documents for a fictional vendor (SynthCloud B.V.) and a fictional organization. No real audit evidence.

## SAAF Project

This agent is part of the [SAAF Project](https://saafproject.com) — a vendor-agnostic, open-source framework where auditors co-build AI audit agents. Contributions and feedback welcome.

## Integration of the November reviews

Thank you for your contribution. In preparation for the SAAF symposium on
8 December 2026, this follow-up combines the latest author work in
[PR #7](https://github.com/SAAF-Project/CUEC_Crosscheck/pull/7) at `bdb06ca`
with the earlier repairs in [PR #8](https://github.com/SAAF-Project/CUEC_Crosscheck/pull/8).
The source commits and authors are preserved. It was prepared without prior
individual coordination; the maintainer discussion is recorded in
[issue #6](https://github.com/SAAF-Project/CUEC_Crosscheck/issues/6#issuecomment-7174622641).

The later author's control-ID formats, custom-ID option, source text column,
model-summary label and code-derived finding references remain intact. This
supersedes #8's stricter verbatim organizational-description proposal; the
summary remains model advice requiring review. CUEC descriptions remain checked
against their own source. Inline cross-references no longer cut a section short;
short table descriptions exclude adjacent cells. Distinct UEC/CUEC headings with
the same number require manual review rather than collapsing silently.

`python -m unittest discover -s tests -q` runs the offline suite, including the
original #7 methods, recovery and schema cases from #8 and the native PDF intake
cases from #9. After installing the pinned requirements, run
`python scripts/smoke_documents.py` to exercise actual PDF/DOCX/TXT parsers with
generated synthetic documents. Neither command uses a real model. The
nine-standard checker measures structure, not model quality or pilot acceptance.

CI installs from `requirements-ci.lock` on Ubuntu x86_64 with Python 3.11
and 3.12. The lock pins direct and transitive dependencies by wheel
SHA-256. Keep `requirements.txt` for portable CLI installs. When updating
dependencies, review the resolved versions and PyPI wheel hashes for both
Python versions and verify both CI runs.

CI also retains `standards.json` and `unit-tests.json` for each Python
version for 14 days. The envelope uses the
[template evidence schema](https://github.com/SAAF-Project/agent-template/blob/9dbe62452ac5838b150744857eb83b81c06c1063/schemas/evidence-v1.schema.json)
and links to the digest of the native unittest summary. Select the workflow's
tested merge SHA in Agent Auditor when reviewing a pull request artifact.
The required test suite reports a pass only when every test passed. A skipped
test or expected failure leaves the test result unknown and the standards job
fails with its evidence retained. Actual test failures remain failures.
Document smoke tests and Customs have separate check results.

The exact canonical finding schema and its provenance are in `schemas/`.
`finding_contract.py` validates this fixed schema profile, including types,
required fields, dates and enums; it is not a general JSON Schema engine.
A missing/altered schema stops before any model call. These structural checks do
not establish that a finding is substantively correct.

Original review conditions remain visible in [the handoff](docs/revival-handoff.md).
The November 25 handoff states that Martin has Maintain access; this integration
neither invents Mathijs's separate approval nor claims a live-run evidence hash.
The live synthetic-document model evaluation, ownership/process confirmation
where still required, current advisory review and independent integration review
remain separate acceptance work. The agent stays `building`.
