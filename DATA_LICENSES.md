# Data and source attribution

This compact artifact contains analytics run records, source snapshots, author-review records and a later SQL inspection sample. It does not include SQLite databases, SWE-bench task archives or the full original run kit.

## BIRD Mini-Dev

Task source: https://huggingface.co/datasets/birdsql/bird_mini_dev (SQLite JSON snapshot retrieved 2026-10-11). Original databases were retrieved from https://bird-bench.oss-cn-beijing.aliyuncs.com/minidev.zip on 2026-10-13. The run manifest inside evidence/confirmation_export.zip records the frozen task and file hashes. Current upstream files can differ; do not silently substitute them in a replication.

The Mini-Dev project at https://github.com/bird-bench/mini_dev identifies CC BY-SA 4.0 terms: https://creativecommons.org/licenses/by-sa/4.0/ . Retain attribution and applicable share-alike terms for dataset material. Source database origins may carry additional terms. Database files are not redistributed in this compact repository.

Cite J. Li et al., “Can LLM Already Serve as a Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs,” NeurIPS 2023, arXiv:2305.03111, and acknowledge the BIRD Mini-Dev maintainers.

Study changes include task exclusions, pilot/confirmation partitions, read-only orchestration, result-comparison rules, and separately attributed review judgments. Original benchmark records and later interpretations are distinguishable in the saved evidence. This is not a full benchmark leaderboard submission.

## Source snapshots and third-party notices

The original export retains source snapshots used by the multi-workflow run kit; some support components derive from Sierra's tau2-bench, commit 4ce7c0397c1eb65c9bbe59aeacfe1ca44a1cd699. The upstream MIT notice is included at licenses/tau2-MIT.txt. The export itself does not contain the full upstream distribution. Source: https://github.com/sierra-research/tau2-bench . Cite Yao et al., “tau-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains,” arXiv:2406.12045 when using that component.

The manuscript's engineering development evidence concerns SWE-bench-family tasks; this compact artifact does not redistribute the SWE-bench datasets or evaluator. Source: https://github.com/SWE-bench/SWE-bench . Cite Jimenez et al., “SWE-bench: Can Language Models Resolve Real-World GitHub Issues?”, ICLR 2024, arXiv:2310.06770, and obtain upstream materials under their own terms for that workflow.

No blanket license is asserted over external datasets, issue patches or source repositories. No additional open-source license is selected for the authors' study code in this release.
