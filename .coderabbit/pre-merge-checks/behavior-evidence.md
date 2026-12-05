---
id: behavior-evidence
name: Changed behavior test evidence
mode: warning
report: coderabbit
paths:
  - "src/**"
  - "tools/pr/**"
---
Inspect changed scope, provenance, claim type, unknowns, bounds and relevant tests. Passed if unchanged or relevant assertions support each material contract. Warning only for a concrete missing or contradictory assertion, citing the code and tests. Inconclusive when evidence is unavailable. Do not infer execution, coverage, or promotion authority from this check.
