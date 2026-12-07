# mineassure-assurance

The executable assurance ontology and invariant engine for mining contractor costs. Dependency free, exact decimal arithmetic, deterministic verification.

```python
from mineassure_assurance import AssuranceGraph, Money, verify

graph = AssuranceGraph()
# add contract, evidence, invoice and decision nodes
verdict = verify(graph)
print(verdict.summary())
```

## Conformance

An implementation conforms to the assurance method when it passes the invariant suite in `tests/test_ontology.py`. The suite includes a baseline graph that satisfies all fourteen invariants and one targeted mutation per invariant.

## CLI

```powershell
$env:PYTHONPATH = "src"
python -m mineassure_assurance.cli check snapshot.json --as-of 2026-03-01T00:00:00+00:00
python -m mineassure_assurance.cli export-ontology ontology.json
```

## License

Proprietary. Copyright 2026 Nexus Agronomics. All rights reserved. See `LICENSE`.
