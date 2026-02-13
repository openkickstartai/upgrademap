# UpgradeMap

**Know exactly what breaks before you upgrade.** Personalized dependency upgrade impact analyzer that cross-references breaking API changes against YOUR codebase.

## Problem

A core dependency releases a new major version with 200 breaking changes. Which ones actually affect you? UpgradeMap tells you: "47 usages found, only 6 affected, across 3 files, ~22 lines to change."

## Install

```bash
pip install -r requirements.txt
```

## Usage

Prepare two files representing the old and new public API of the library:

```bash
python cli.py --old-api old_api.py --new-api new_api.py --project ./src --package mylib
```

### JSON output (for CI)

```bash
python cli.py --old-api old_api.py --new-api new_api.py --project ./src --package mylib --json
```

### Example output

```
==================================================
  UpgradeMap Impact Report
==================================================
Total usages:    47
Affected usages: 6
Affected files:  3
--------------------------------------------------
  src/db.py:12 — connect
    ⚠  Param 'timeout' removed from 'connect'
  src/api.py:45 — Router.add_route
    ⚠  'Router.add_route' was removed
==================================================
```

## How it works

1. **Extract** — Parse old & new API source with Python `ast` to extract public symbols and signatures
2. **Diff** — Detect removed symbols, removed parameters, and signature changes
3. **Scan** — Walk your codebase to find every import and call of the target package
4. **Analyze** — Cross-reference breaking changes with actual usages
5. **Report** — Output only what affects YOU

## Run tests

```bash
pytest test_upgrademap.py -v
```

## License

MIT
