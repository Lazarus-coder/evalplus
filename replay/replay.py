"""Check fixed positive and negative controls on pinned EvalPlus input data."""

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

DATASETS = {
    "HumanEvalPlus.jsonl.gz": "272720b90ac375502c8ed23cd791c2a93dfb22a911641a494da74a426c09f101",
    "MbppPlus.jsonl.gz": "af43697e8791c4c149bdfd6b489d8b5412507551ac20e28a439f650b8225db63",
}
CHECKERS = {
    "3c833c39b842e33f251c83db4347e0a95191909f23b390c12d73ab29a28a4daf": "26d6d00",
    "e61ca02f5efaa78092a805f3bca64e47bdc1a8a6f1499cf64fc25ad2674996ba": "5a01e9e",
}
COMMON_FILES = {
    "__init__.py": "fd8bd103579e95d9a9114272caf122360d6957c5ee4d67dc047884fefe0c48c2",
    "config.py": "d27099cc275ae6e64fb2c440643fc3b5d0952d1633db646e206b538517ffe6f2",
    "eval/_special_oracle.py": "92b126b907ee493121b55de06f6a34058b6e18adc8cf1c48737eedcd83f24cdd",
    "eval/utils.py": "5bf8925c8dd7c8f06b05c0ff4f28672e8e3b61d1b567b6a86b90e80bd8b780a4",
}
# The only candidate source passed to EvalPlus. Never interpolate dataset fields.
CONTROLS = {
    "HumanEval/2": (
        "def truncate_number(x): return round(x % 1, 7)",
        "def truncate_number(x): return -1.0",
    ),
    "HumanEval/23": (
        "def strlen(text): return len(text)",
        "def strlen(text): return 0",
    ),
    "HumanEval/32": (
        "def find_zero(xs): return -xs[0] / xs[1]",
        "def find_zero(xs): return 0.0",
    ),
    "HumanEval/42": (
        "def incr_list(values): return [v + 1 for v in values]",
        "def incr_list(values): return []",
    ),
    "Mbpp/2": (
        "def similar_elements(a, b): return tuple(v for v in reversed(a) if v in b)",
        "def similar_elements(a, b): return ()",
    ),
    "Mbpp/558": (
        """def digit_distance_nums(a, b):
    distance = 0
    while a or b:
        a, x = divmod(a, 10)
        b, y = divmod(b, 10)
        distance += abs(x - y)
    return distance""",
        "def digit_distance_nums(a, b): return -1",
    ),
    "Mbpp/581": (
        """def surface_Area(b, h):
    import math
    return round(b * (b + math.hypot(b, 2 * h)))""",
        "def surface_Area(b, h): return -1",
    ),
    "Mbpp/794": (
        "def text_starta_endb(s): return s if 'a' in s and s.endswith('b') else None",
        "def text_starta_endb(s): return None",
    ),
}


def require(condition, message):
    # These checks must run with -O too.
    if not condition:
        raise RuntimeError(message)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_inputs(data_dir):
    tasks = {}
    for filename, digest in DATASETS.items():
        path = data_dir / filename
        require(sha256(path) == digest, f"Unexpected file digest for {filename}")
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                task = row["task_id"]
                if task not in CONTROLS:
                    continue
                splits = [row["base_input"], row["plus_input"]]
                if task == "HumanEval/32":
                    # Closed-form root only for nondegenerate linear polynomials.
                    splits = [
                        [args for args in split if len(args[0]) == 2 and args[0][1] != 0]
                        for split in splits
                    ]
                if task == "Mbpp/2":
                    # Same tuple conversion as mbpp_deserialize_inputs.
                    splits = [[[tuple(a), tuple(b)] for a, b in split] for split in splits]
                tasks[task] = row["entry_point"], row["atol"], splits
    require(tasks.keys() == CONTROLS.keys(), "Missing control task")
    return tasks


def gold_and_negative_match(task, args, atol):
    """Return a reference value and whether the negative control happens to pass."""
    x = args[0]
    if task == "HumanEval/2":
        return math.modf(x)[0], False
    if task == "HumanEval/23":
        return len(x), not x
    if task == "HumanEval/32":
        return -(x[0] / x[1]), abs(x[0]) <= atol
    if task == "HumanEval/42":
        return [1 + v for v in x], not x
    if task == "Mbpp/2":
        shared = set(x).intersection(args[1])
        return list(shared), not shared
    if task == "Mbpp/558":
        # The primary reference aligns the leading digits. The accepted alternate
        # aligns the trailing digits, as the positive control does via divmod.
        left, right = map(str, args)
        return sum(abs(ord(a) - ord(b)) for a, b in zip(left, right)), False
    if task == "Mbpp/581":
        # The primary reference uses slant height, the alternate vertical height.
        return x * (x + 2 * args[1]), False
    if task == "Mbpp/794":
        matched = re.search(r"a.*b$", x) is not None
        return matched, not matched
    raise ValueError(task)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    package = args.checkout.resolve() / "evalplus"
    digest = sha256(package / "eval/__init__.py")
    require(digest in CHECKERS, "Use a pinned, trusted EvalPlus checkout")
    for source, checksum in COMMON_FILES.items():
        require(sha256(package / source) == checksum, f"Unexpected digest for {source}")
    sys.path.insert(0, str(package.parent))
    from evalplus.eval import untrusted_check

    require(
        Path(untrusted_check.__code__.co_filename).resolve() == package / "eval/__init__.py",
        "Wrong checker imported",
    )
    if sys.platform == "darwin":
        # EvalPlus's default data limit is unsupported on some macOS versions.
        # This setting is confined to this process and the fixed controls above.
        os.environ["EVALPLUS_MAX_MEMORY_BYTES"] = "-1"
    tasks = read_inputs(args.data_dir)
    print(f"Checker {CHECKERS[digest]}, optimization {sys.flags.optimize}")
    print("task           base  plus  wrong  credited  positive  negative")
    total = wrong = credited = passed = 0
    for task, candidates in CONTROLS.items():
        name, atol, (base, extra) = tasks[task]
        inputs = base + extra
        total += len(inputs)
        expected, matches = zip(*(gold_and_negative_match(task, x, atol) for x in inputs))
        require(not all(matches), f"Weak negative control for {task}")
        statuses = []
        for positive, code in zip((True, False), candidates):
            params = (
                task.split("/")[0].lower(),
                code,
                inputs,
                name,
                expected,
                atol,
                [0.01] * len(inputs),
            )
            status, bits = untrusted_check(*params, fast_check=False)
            fast_status, fast_bits = untrusted_check(*params, fast_check=True)
            require(len(bits) == len(inputs), f"Incomplete detailed run for {task}")
            prefix = bits if all(bits) else bits[: bits.index(0) + 1]
            require(
                status == fast_status == ("pass" if all(bits) else "fail") and fast_bits == prefix,
                f"Inconsistent fast or detailed run for {task}",
            )
            statuses.append(status)
            if positive:
                require(all(bits), f"Positive control failed for {task}")
            else:
                require(
                    all(b for b, m in zip(bits, matches) if m),
                    f"False rejection for {task}",
                )
                n = matches.count(False)
                errors = sum(b for b, m in zip(bits, matches) if not m)
                wrong += n
                credited += errors
                passed += int(status == "pass")
        print(
            f"{task:<14} {len(base):4} {len(extra):5} {n:6} {errors:9} "
            f"{statuses[0]:>9} {statuses[1]:>9}",
            flush=True,
        )
    print(f"Inputs {total}, incidental matches by negative controls {total - wrong}")
    print(
        f"Wrong outputs credited {credited}/{wrong}, negative programs passed {passed}/{len(tasks)}"
    )
    return int(credited > 0)


if __name__ == "__main__":
    sys.exit(main())
