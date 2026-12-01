# CUEC author-review integration — 29 November 2026

This append-only integration combines PR #8 (`101891f5dab69e177a714f54db73001c35775896`)
with the later original PR #7 (`bdb06ca01074e2015fae694ef4a7bf0a90edc3d2`).
Their common ancestor is `ac1af420d4e0ff36ae4504e13499948a619dfeac`.
All source commits, Martin Uzik's implementation, immistyle's original code and
izzetp's criteria credit remain in history. No source PR is closed by this work.

The later author's control-ID formats and custom-pattern option, normalized
UEC/CUEC family, source-text column, labelled model summary and code-rewritten
finding references are preserved. Original CO-2.7 remains a source-display check;
#8's differing strict-summary proposal is superseded. Attribution uses the
original author's scoring contract and remains synthetic plumbing, not a claim
of real-model accuracy. The prompt remains byte-identical to #7.

From #8 this keeps pinned-schema validation, strict duplicate-key/label parsing,
per-run status and exact extracted-text hashes, stale-output invalidation before
preflight, disabled SDK retries and uncertain provider outcome recording, plus
actual PDF/DOCX/TXT parser smoke tests. Added regressions cover short table
controls, inline references, distinct alias headings, source-field spoofing and
complete typed-text model content. Known old syntax such as bold/fenced labels
continues to work; a second conflicting label is rejected.

## Review conditions and chronology

- November 24: immistyle approved the code at #7's `bdb06ca`, while explicitly
  asking for green CI, a live-run evidence hash and Mathijs's CODEOWNERS decision.
- November 25: in [issue #6](https://github.com/SAAF-Project/CUEC_Crosscheck/issues/6#issuecomment-7174622641),
  immistyle states that Martin receives Maintain access and code ownership,
  requires green CI before #7 merges, and lists the live run as a follow-up.
  The same comment asks to retain #8's schema, retry, output-clearing and parser
  improvements and reconcile the summary/source approach.
- The author's fork head has no recorded CI runs when checked on November 29.
  This integration can provide synthetic CI evidence for its exact head, not
  retroactive evidence that #7 already ran.
- No live API request or paid evaluation was made by this work. No separate
  Mathijs confirmation, human approval of this new diff, or waiver of either
  dated review is invented. Original reviewers/maintainers decide the remaining
  acceptance conditions before integration. There is no automatic merge.

## Reproduction and limits

The #8 integration recorded 92 synthetic tests and retained all 57 original #7
methods. The earlier Python 3.9 test result did not cover a clean installation
of the pinned runtime. Use the [current setup instructions](../README.md#setup)
for the supported runtime, then run `python -m unittest discover -s tests -q`.
Install the existing pinned `requirements.txt` in an isolated environment, run
`python -m pip check`, then `python scripts/smoke_documents.py` to exercise real
parsers with generated documents. `python scripts/check_standards.py` measures
nine structural standards and ten LLM-check definitions; it does not execute
those evaluations or establish pilot readiness.

The model/provider remain unchanged. No implicit fallback or retry is added.
Real-model matching, injection resistance, document-processing legality,
retention, budget enforcement, authenticated review and robust crash recovery
remain open. `agent.yaml` stays `building`; selected paths are operator inputs,
while document content is untrusted. A fresh log sidecar is not a signed,
source-version-bound evidence record.

## Validation and rollback

A complete Git bundle was verified before the merge, restored into a separate
checkout and checked with `git fsck --full --strict`. Private evidence retains
source/base/head/tree, bundle hash, test outputs and a merge-revert rehearsal.
Keep it at least until 8 March 2027. Revert the eventual integration merge with
`git revert -m 1 <merge-commit>` only after checking later changes; no force-push,
history rewrite, source-branch deletion or repository archiving is required.

Thank you for your contribution. In preparation for the SAAF symposium on
8 December 2026, this follow-up was prepared without prior individual
coordination, preserves the original contribution and keeps validation and
remaining acceptance work explicit in PR #8 and this handoff.
