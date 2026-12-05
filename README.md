# Theseus Semantic Evidence

Reproducible research into semantic evidence from different program-analysis representations. The initial typed Python core keeps candidate values, observed witnesses, conditional upper bounds, and uncertainty distinct. It does not certify analyzer correctness or prove reachability from agreement.

Research coordination and experiment history: [Theseus Research #153](https://github.com/TeaShaman-cyber/theseus-research/issues/153). The planned adapters cover CFG/SSA and memory-access evidence from REA, Ghidra, PyPcode, angr, and offline Warehouse experiments. Publicly available real firmware can be a reproducible integration fixture with pinned source identity and documented redistribution terms. No hardware control is part of this core.

Run `tools/dev/check` from a checkout with Python 3.11 and an available base ref. See [QA policy](docs/qa.md) for all verification profiles and [AGENTS.md](AGENTS.md) for scope.
