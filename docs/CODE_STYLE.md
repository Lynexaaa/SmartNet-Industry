# Code Style

- Use short, plain local names. Keep test names to 3–6 words after `test_`.
- Preserve public names, module names, data keys, file names, and user-facing strings.
- Keep comments only for numbers, units, formulas, or non-obvious reasons.
- Write remaining comments as one short, plain sentence.
- Use one-line docstrings; use Args/Returns blocks only for public functions with over two parameters.
- Avoid emoji, banners, divider comments, long headers, and responsibility-style wording.
- Use consistent spacing and keep lines under 100 characters.
- Remove unused imports and variables; avoid blank lines inside short functions.
- Use plain English; keep existing French UI text and fixed project names.
- Do not change behavior, thresholds, formulas, seeds, defaults, errors, or operation order.
- Do not change strings in the UI, tests, or data structures.

After finishing any [CODE] task, apply these style rules to the new code of that task before saying it is done. Never change behaviour or data while doing it. Report any rename as 'old -> new'.
