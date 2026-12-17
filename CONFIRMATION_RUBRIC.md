# Confirmation correctness rubric — frozen before confirmation

This rubric is derived from the exploratory pilot and author reviews. It is not independent of that pilot. Apply the same rules to every confirmation draw, including automated agreements. Do not tune the policy, replace tasks, or alter this rubric based on confirmation results.

## Unit and outcomes

Judge the final submitted answer on the fixed database snapshot, against the question and supplied evidence. Preserve automated reference-agreement labels separately. Accepted and correct is S; accepted and incorrect is E; not accepted is U regardless of answer correctness. A syntax error or other failed execution cannot produce a correct answer. Acceptance flags are never changed by review. Do not repair a candidate and score the repaired query.

## Answer contract

- Use the question to establish entities, requested information, time period and granularity. Explicit supplied evidence establishes technical definitions and formulas unless it conflicts with the question. Record conflicts and a reasoned adjudication; do not quietly assume the benchmark SQL is authoritative.
- Count distinct entities when the question counts people, cities or types; count events or observations when those are requested. Joins must not multiply people or monetary totals unintentionally. A SUM of indicator values can count records; its name alone is not a defect.
- Apply strict versus inclusive inequalities literally. Do not infer a measurement resolution. For exact age, account for the birthday using the original execution date; preserve UTC execution timestamps and never substitute the later review date. Current-time expressions can make reruns differ.
- Return all ties when a maximum/minimum is requested without a rule selecting one tied entity. For a kth distinct value use dense rank; distinguish this from kth row. Do not penalize a different implementation solely for hypothetical behavior if it produces the same correct answer on this snapshot. Record generalization concerns separately. Missing required information such as a NULL grade span is not a valid supplied grade span.
- Accept harmless column order or row/column layout differences when the same requested information and associations are retained. Accept a concatenated full name, harmless extra descriptive fields and equivalent Boolean representations. Do not accept dropped relationships or extra nonqualifying entities.
- A request for distinct names or types does not require repeated identical names. A request for transaction/event instances may require multiplicities. An atom list and a list of bonded pairs answer different questions; establish the requested object before judging either.
- Accept explicit ordinary decimal rounding when it is the correct rounding of the intended numeric answer to the stated output precision, and no question-specific precision requirement is violated. This does not excuse a different denominator, population or formula. Record the precision and unrounded value used to verify this decision.
- For biggest and lowest items, require the requested extrema to be identified. An unmarked list of all candidates is not automatically an extrema answer.
- Verify the meaning and units of monetary fields from dataset documentation or other recorded evidence. Never infer whether Price is a unit or transaction price from its name alone.
- Where multiple diagnosis fields, points tables or other sources could apply, document the evidence for choosing the authoritative field. Pilot interpretations do not automatically resolve every new question.

## Ambiguity and review

Review every one of the 120 draws, including repeated task IDs and reference agreements. Identical final SQL and inputs may share an explanation, but retain a decision for every episode. Record reviewer name, actual review date and reason. A second author's review is not automatically independent or blinded; describe how it was performed.

If a correctness decision cannot be justified, leave reviewer_correct null and record why. Finalization must stop until the ambiguity is resolved; do not force false/true, drop the draw, replace the task or count it as workflow abstention. Preserve disagreement and original reference results. If ambiguity remains unresolvable, report that valid confirmation is unavailable.

No population reliability claim follows from the pilot. Confirmation applies to the declared fixed task bank under independent stationary draw assumptions, not unseen databases, production or realized ROI.
