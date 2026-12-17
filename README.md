# Pilot-to-scale text-to-SQL evaluation audit

Reproducibility materials for AIxDKE 2027 paper 74, by Rudresh Teotia and Priyanka Gadia. Accepted as a three-page Concise Paper. Title: *From Pilot to Scale: Reliability Gates and Cost Evidence for LLM-Assisted Enterprise Workflows*. Final publication metadata and DOI are pending.

## Reproduce the reported analysis

Use Python 3.12 or 3.13; no packages or API key are needed for this command:

```sh
python3 reproduce.py
```

It verifies the saved export checksums and recomputes the reference-based confirmation counts, exact bounds, API ledger total and targeted pilot-review sensitivity table. Expected confirmation: 71 reference matches, 49 disagreements, 0 unresolved; lower agreement 0.4982033784, upper disagreement 0.5017966216. The revised automated gate fails. Total recorded analytics API cost including uncertain reservations: USD 1.6063012.

This saved-data analysis does not rerun the language model or independently adjudicate SQL meaning.

## Evidence and code

- `evidence/confirmation_export.zip`: original run export, containing manifests, task schedule, calls, prompt payloads, output records, cost ledger, original source snapshots and the amendment. Its CHECKSUMS.json covers retained files. Third-party source inside the export retains upstream licensing; see DATA_LICENSES.md and licenses/.
- `source_snapshot/`: study orchestration and evaluation source extracted unchanged from the original export. Prompts are in the analytics runner; exact requests are also retained in the export.
- `evidence/pilot_first_eight.json` and `pilot_remaining_review.json`: attributed, targeted author-review decisions. These records are not independent or blinded validation.
- `confirmation_amendment.json` and `CONFIRMATION_RUBRIC.md`: criterion and rubric fixed after pilot review and before confirmation.
- `confirm_amended_snapshot.py`: additive launcher for the revised 20% criterion. Historical scripts and manifests retain earlier settings as provenance.

## Dataset access and full reruns

The original SQLite databases are excluded from this repository. DATA_LICENSES.md links the BIRD Mini-Dev sources and describes snapshot provenance and third-party terms. The run manifest supplies exact data hashes and task IDs. Review the terms of the upstream datasets and obtain the matching snapshots before attempting SQL re-execution. A newly downloaded upstream file may differ from the frozen bytes.

The extracted source records how collection was performed; this compact repository is not a one-command replacement for the original bundled run kit. Full model reruns require the original dependencies, data layout and provider credentials, cost money, and may yield different responses. The original package environment is recorded in the manifest. Never add API credentials or .env files to the repository.

## Interpretation

The pilot covers 40 questions under four policies. Twenty-six questions receive targeted author review, while fourteen retain automatic labels. Confirmation samples 120 requests with replacement from a separate 326-question bank, giving 98 distinct questions. The original confirmation uses automatic reference agreement. A subsequent random-sample SQL inspection is reported separately below. No enterprise ROI, production reliability, policy optimality or adaptive-allocation superiority is established.

## Independent review

Thirty executions were sampled without replacement from the 120 recorded executions (seed 20261209; 28 distinct questions). The packet withheld reference SQL, automated labels and pilot judgments. One reviewer declared independence and no prior label access; the author confirmed that the review was based only on SQL inspection. The reviewer is identified as R1 in this public copy.

The submitted judgments mark 26 correct and four incorrect. Seven of 11 sampled reference disagreements receive positive reviewer judgments; all 19 reference matches do too. Follow-up clarification retains C10 under the supplied subtraction convention and treats C12 as indeterminate because customer versus monthly-record aggregation is unspecified. The qualified account is 26 positive judgments, three other negative judgments and one indeterminate case. The raw submitted labels remain available. Review uncertainty does not change workflow acceptance or the original automated gate.

`evidence/sql_review/` includes cases, submitted judgments, the now-unblinded mapping, clarification provenance and subsequent local execution checks. Review was completed before unblinding; this public copy reveals the mapping and must not be used for a fresh blinded audit. Local database checks were assistant-assisted and are separate from reviewer judgments. One reviewer query timed out; an efficient diagnostic query is recorded separately. Matching two SQL outputs does not itself establish semantic correctness.

Run the following without API calls or database downloads to validate the review counts and case mappings:

```sh
python3 reproduce_review.py
```

The 26/30 raw judgment rate is not a validated production-reliability estimate. The finite-population interval saved in analysis.json is conditional on the original binary judgments, which the later C12 clarification qualifies. No gate-pass claim follows.

## Citation and licensing

Cite the paper using its final conference metadata when available. Dataset and third-party software attribution is in DATA_LICENSES.md. No additional open-source license is granted for author-written code in this release. Third-party materials retain their stated licenses. This is a public research artifact, not a claim that all contents share a single software license. The authors may add a suitable code license in a later release.
