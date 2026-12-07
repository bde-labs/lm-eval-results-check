# lm-eval-results-check

Offline arithmetic consistency checker for EleutherAI `lm-evaluation-harness` `results.json` accuracy, standard error, and group-mean scores.

[![Checks](https://github.com/bde-labs/lm-eval-results-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/lm-eval-results-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx`, install with `pipx`, or run the module from a clone (Python 3.9+, standard library only; reads only the paths you give it, writes nothing, and never uses the network):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/lm-eval-results-check lm-eval-results-check path/to/results.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/lm-eval-results-check
lm-eval-results-check [--json] PATH...

# Or clone and run on the bundled synthetic sample
git clone https://github.com/bde-labs/lm-eval-results-check.git && cd lm-eval-results-check
python3 -B -m lm_eval_results_check samples/valid-results.json
bash check
```

Example output on `samples/valid-results.json`:

```text
files read=1 ignored=0 stopped=0 unreadable=0 leaf-tasks=3 groups=1 git-hashes=1 limited=0
tested implied-n=4 n-mismatch=1 n-files=0 group-mean=0
skipped stderr-not-number=0 stderr-zero=0 process-results=0 group-no-children=0 group-untestable=1
result errors=0
not checked: metrics other than acc and acc_norm, group standard errors, per-sample files, whether a score is correct, whether a file was rerun or copied, how good a model is
```

## How it works

For a yes-or-no score, the harness writes the accuracy `p` and its standard error `sqrt(p(1-p)/(n-1))`, where `n` is the number of questions scored. So the two numbers together imply `n = p(1-p)/stderr^2 + 1`. That count must be a whole number, `p` times it must be a whole number of correct answers, it must be the same for `acc` and `acc_norm`, and it must be the same in every file that scored the same task version. When all direct subtasks of a group have the same implied question count, size-weighted (`weight_by_size: true`) and unweighted (`weight_by_size: false`) means agree, so the group score must equal that mean. A number that was edited by hand, rounded or copied from elsewhere usually breaks one of these.

## CLI behavior and exit codes

- Each `PATH` is a results file or a directory. A directory is searched, with its subdirectories, for `*.json` files. A found file without a top-level `results` key is ignored and counted; a file you name directly must have one.
- Each finding is one line: `<file> <task> <metric> <check> error: <message>`. Lines about a whole file use `-` for the task and metric. A task name that is not 1 to 200 letters, digits or `_ . : + -` prints as `?`. Characters in a file name outside printable ASCII print as backslash escapes (`\xNN`, `\uNNNN`).
- Then a `files` line, a `tested` line, a `skipped` line, `result errors=<n>` and a `not checked:` line.
- `--json` prints the same as one JSON object instead.
- Exit codes:
  - `0`: no errors
  - `1`: at least one error finding
  - `2`: any path cannot be read (a file that is not a regular file included), or any file is not UTF-8, is not valid JSON or repeats a key, or CLI usage error

## Checks

Only metrics named `acc,<filter>` and `acc_norm,<filter>` are tested. A leaf task is a name in the file's `configs`; any other name in `results` is a group.

- `json`: the file is not UTF-8, is not valid JSON, or repeats a key in an object. `NaN` and `Infinity` are read as numbers.
- `layout`: `results`, `configs` or `versions` is missing or not an object (the file is not checked further); a task entry or leaf config that is not an object; a leaf with no `versions` entry; a metric key with a filter that is not 1 to 50 letters, digits or `_ . : + -`; a value that is not a number from 0 to 1; a leaf value with no matching `_stderr` key; a negative stderr.
- `implied-n`: the implied question count is not a whole number of at least 2 (within 1 part in 100,000), is more than 10^15, or gives a correct-answer count that is not a whole number (within 1 part in a million of the count); or the stderr is 0 while the accuracy is not 0 or 1, or the accuracy is 0 or 1 while the stderr is not 0.
- `n-mismatch`: `acc` and `acc_norm` with the same filter imply different counts.
- `n-files`: the same task, `versions` value and metric imply different counts in two files. Files whose `config` is missing, is not an object or sets a `limit` are left out and counted as `limited`.
- `group-mean`: a group value differs from the mean of its direct subtasks by more than 1 part in a billion. Direct subtasks are the entries after the group whose `alias` is indented one level deeper (`" - name"` is one level, `"  - name"` two). Because `results.json` does not record a group's `weight_by_size` setting, a group is tested only when every direct subtask is a leaf with the same whole implied question count for that metric (where weighted and unweighted means are identical). Groups whose direct subtasks have unequal implied counts are skipped as `group-untestable`.
- Skipped, counted and not reported as errors: a stderr that is not a number (such as `N/A`), a stderr of 0 with an accuracy of 0 or 1, a task whose config has `process_results`, a group with no direct subtasks, a group with a subtask that cannot be tested or with unequal subtask question counts.

## Limits and non-goals

This is arithmetic consistency only. It cannot tell a correct score from a wrong one, a rerun from a copy, or a good model from a bad one. A file that passes can still be wrong. The tolerances were measured on public harness result files read on 2026-12-02 and 2026-12-04.

Not checked: metrics other than `acc` and `acc_norm`, group standard errors, per-sample files, whether a score is correct, whether a file was rerun or copied, and how good a model is.

## Contributing

Bug reports, fixtures, and questions are welcome via [GitHub Issues](https://github.com/bde-labs/lm-eval-results-check/issues) and [GitHub Discussions](https://github.com/bde-labs/lm-eval-results-check/discussions).
