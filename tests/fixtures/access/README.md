# Synthetic access replay

Original 59,318-byte JSONL snapshot from Theseus Research #153, access-fusion
pilot, 2026-12-05. SHA256 955c5e3d689f8218ad527157557a89fd5378c731f521b09122b72a7781b0862a.
Only the owned x86-64 call, alias and loop fixtures are represented; no vendor
firmware or CR16C captures. Source hashes inside the snapshot refer to the
original experiment files, not paths available in this repository.

The regression reconstructs inputs from preserved source sequences and checks
the entire original aggregate after converting structured scope objects to
canonical JSON strings. This tests adapter migration parity, not fresh execution
of REA, Ghidra, PyPcode or angr. The empty loop run is not an empty global bound.
