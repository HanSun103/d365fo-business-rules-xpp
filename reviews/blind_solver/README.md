# Blind solver

A reviewing agent got the two rules pages and the input files of the four sample runs, without the
lists of planted errors, the code or any results. It wrote `solver.py` and the files in `answers/`.

`compare.py` runs the Python reference again and compares every answer:

```
uv run python reviews/blind_solver/compare.py
```

There are 224 result lines: 142 migration rows, 81 employee lines, and one line for an approved
amount without an employee. `solver.py` is kept as it was written, for reference. It expects the
folder layout it was given and is not part of the project.
