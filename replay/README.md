# EvalPlus output checks under Python optimization

[EvalPlus PR #369](https://github.com/evalplus/evalplus/pull/369) replaces grading assertions that disappear when Python compiles the checker with `-O`. This replay runs `evalplus.eval.untrusted_check` on eight fixed positive and eight fixed negative programs. All inputs come from the public HumanEval+ and MBPP+ releases. The programs are synthetic controls. These counts do not estimate the effect on any model or leaderboard.

| Checker | Interpreter | Wrong outputs credited | Negative programs passed | Positive programs passed |
| --- | --- | ---: | ---: | ---: |
| 26d6d00 | Normal | 0 / 3,366 | 0 / 8 | 8 / 8 |
| 26d6d00 | `-O` | 3,366 / 3,366 | 8 / 8 | 8 / 8 |
| 5a01e9e | Normal | 0 / 3,366 | 0 / 8 | 8 / 8 |
| 5a01e9e | `-O` | 0 / 3,366 | 0 / 8 | 8 / 8 |

## What counts

Each program runs once in detailed mode and once in fast mode over its task's concatenated base and extra inputs. The eight tasks have 3,450 selected input rows in total. Negative programs happen to return a valid answer on 84 rows, such as returning zero for the length of an empty string. The denominator excludes those rows. Counts use detailed mode once. Fast mode must return the same program verdict and the same per-input results through the first failure or the end of the task.

| Tasks | Cases exercised |
| --- | --- |
| HumanEval/2, /23, /42 | Float tolerance, string length and list outputs |
| HumanEval/32 | Polynomial residuals on the 38 nondegenerate linear inputs, which have a closed-form root |
| Mbpp/2, /794 | Set equality and the non-None matching rule |
| Mbpp/558, /581 | Alternative accepted answers using zero-padded digits and vertical pyramid height |

Except for the stated polynomial subset, the replay uses every base and extra row of each selected task. It computes expected values from the input data. The only candidate code passed to the checker is the fixed source in `CONTROLS`. No submissions, canonical solutions or test code from the datasets are executed. The checker runs candidate Python in a child process. Use only the reviewed fixtures and trusted project revisions.

## Reproduce

Use an isolated Python 3.12 environment with `numpy==2.5.5` and `psutil==7.2.2`. The run above used CPython 3.12.15 on macOS. On macOS the script disables EvalPlus's unsupported process data limit for these controls only.

Put the original compressed [HumanEvalPlus.jsonl.gz](https://github.com/evalplus/humanevalplus_release/releases/download/v0.1.10/HumanEvalPlus.jsonl.gz) and [MbppPlus.jsonl.gz](https://github.com/evalplus/mbppplus_release/releases/download/v0.2.0/MbppPlus.jsonl.gz) in `data/`. Use clean EvalPlus checkouts at these revisions, with original Git line endings.

- `baseline/` at [26d6d00](https://github.com/evalplus/evalplus/commit/26d6d00bb1fd0fa37f39c99d5290da67891d1c5e)
- `fixed/` at [5a01e9e](https://github.com/evalplus/evalplus/commit/5a01e9e71f929b600c3f469b65388c2d2da0d0b7)

The script checks SHA-256 digests of both archives and the five checker files. It requires no network access. Run the four commands separately. The optimized baseline exits 1 because it credits wrong outputs. The other three exit 0.

```sh
python -I -B replay.py baseline data
python -I -B -O replay.py baseline data
python -I -B replay.py fixed data
python -I -B -O replay.py fixed data
```

Prepared with Codex.
