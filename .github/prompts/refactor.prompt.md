---
agent: agent
description: Clean up dead code, reduce duplication, and simplify structure without changing behavior
---

# Refactor & Cleanup

Improve structure without changing observable behavior. Tests must pass before and after.

## Before starting
- [ ] Test suite passes; note the current result
- [ ] Scope is clear: function, module or package

## Targets
- Dead code: unused imports, functions, commented-out blocks
- Duplication: repeated logic → shared helper (rule of three, no premature abstraction)
- Structure: long functions → named steps; SQL in routers → repository; mixed concerns → split
- Naming: match the water-quality domain (site, indicator, measurement, forecast)
- Magic numbers/strings → named constants

## Constraints
- No behavior changes, no mixing with feature work
- Don't touch `ml/` unless the task is about `ml/`
- Run tests after each meaningful step

## Output
Summarize what was removed, extracted and renamed, and the test result before/after.
