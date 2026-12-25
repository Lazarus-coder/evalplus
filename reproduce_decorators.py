"""Reproduce the EvalPlus #367 sanitizer check. No solution code is executed.

From a trusted EvalPlus checkout at 26d6d00 or 72a14a4, use Python 3.12.

    python -m pip install tree-sitter==0.27.0 tree-sitter-python==0.25.0 \
        datasets tqdm appdirs tempdir termcolor wget
    gh release download v0.1.10 -R evalplus/humanevalplus_release -p HumanEvalPlus.jsonl.gz
    gh release download v0.2.0 -R evalplus/mbppplus_release -p MbppPlus.jsonl.gz
    PYTHONPATH=. python /path/to/decorators.py

The digest covers the original sanitized references in file order. The second
check adds a synthetic identity decorator to each target before sanitizing.
"""

import ast
import gzip
import hashlib
import json
from pathlib import Path

from evalplus.sanitize import sanitize


def check(name, expected, total):
    path = Path(name + ".jsonl.gz")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
    digest = hashlib.sha256()
    kept = count = 0
    with gzip.open(path, "rt", encoding="utf-8") as rows:
        for line in rows:
            row = json.loads(line)
            source = row["prompt"] + row["canonical_solution"]
            entry = row["entry_point"]
            digest.update(json.dumps(sanitize(source, entry)).encode())
            target = next(
                node
                for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef) and node.name == entry
            )
            lines = source.splitlines(keepends=True)
            lines.insert(target.lineno - 1, "@identity\n")
            decorated = "def identity(fn):\n    return fn\n" + "".join(lines)
            cleaned = ast.parse(sanitize(decorated, entry))
            functions = {
                node.name: node
                for node in cleaned.body
                if isinstance(node, ast.FunctionDef)
            }
            if "identity" in functions and entry in functions:
                kept += any(
                    isinstance(d, ast.Name) and d.id == "identity"
                    for d in functions[entry].decorator_list
                )
            count += 1

    assert count == total
    print(name, "original output SHA-256", digest.hexdigest())
    print(name, "entry point and decorator retained", kept, "/", count)


if __name__ == "__main__":
    check(
        "HumanEvalPlus",
        "272720b90ac375502c8ed23cd791c2a93dfb22a911641a494da74a426c09f101",
        164,
    )
    check(
        "MbppPlus",
        "af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63",
        378,
    )
