"""Offline tests for lm_eval_results_check. Every file is made up in memory."""

import io
import json
import math
import pathlib
import unittest

from lm_eval_results_check.cli import FOOTER, USAGE, main


def se(p, n):
    """The standard error the harness writes for accuracy p over n questions."""
    return math.sqrt(p * (1.0 - p) / (n - 1))


def entry(alias, p, n, norm=None, norm_n=None):
    result = {"alias": alias, "acc,none": p, "acc_stderr,none": se(p, n)}
    if norm is not None:
        result["acc_norm,none"] = norm
        result["acc_norm_stderr,none"] = se(norm, norm_n if norm_n else n)
    return result


def clean():
    """Three made-up leaf tasks (100, 250 and 1000 questions) and one group over the first two."""
    return {
        "results": {
            "suite": {"alias": "suite", "acc,none": 160 / 350, "acc_stderr,none": 0.02},
            "alpha": entry(" - alpha", 0.55, 100, 0.61),
            "beta": entry(" - beta", 0.42, 250),
            "gamma": entry("gamma", 0.737, 1000),
        },
        "configs": {"alpha": {"task": "alpha"}, "beta": {"task": "beta"}, "gamma": {"task": "gamma"}},
        "versions": {"suite": "N/A", "alpha": 1.0, "beta": 1.0, "gamma": 2.0},
        "n-shot": {"alpha": 0, "beta": 0, "gamma": 0},
        "config": {"model": "made-up", "limit": None},
        "git_hash": "abc1234",
    }


def equal_sized():
    """Like clean(), but both direct subtasks of suite have 100 questions."""
    data = clean()
    data["results"]["suite"]["acc,none"] = (0.55 + 0.42) / 2
    data["results"]["beta"] = entry(" - beta", 0.42, 100)
    return data


def dump(obj):
    return json.dumps(obj).encode("utf-8")


class FakeFS:
    """In-memory files; a path is a directory when some file name starts with it plus '/'."""

    def __init__(self, files, broken=()):
        self.files = files
        self.broken = set(broken)

    def is_dir(self, path):
        return path in self.broken or any(name.startswith(path + "/") for name in self.files)

    def walk(self, path):
        if path in self.broken:
            raise OSError("cannot list")
        return sorted(n for n in self.files if n.startswith(path + "/") and n.endswith(".json"))

    def read(self, path):
        if path not in self.files:
            raise OSError("missing")
        return self.files[path]


def run(files, argv, broken=()):
    out, err = io.StringIO(), io.StringIO()
    code = main(argv, out, err, FakeFS(files, broken))
    return code, out.getvalue(), err.getvalue()


def tail(read=1, ignored=0, stopped=0, unreadable=0, leaves=3, groups=1, hashes=1, limited=0,
         implied=4, pairs=1, files=0, means=0, not_number=0, zero=0, process=0, childless=0,
         untestable=1, errors=0):
    return (
        "files read=%d ignored=%d stopped=%d unreadable=%d leaf-tasks=%d groups=%d git-hashes=%d limited=%d\n"
        "tested implied-n=%d n-mismatch=%d n-files=%d group-mean=%d\n"
        "skipped stderr-not-number=%d stderr-zero=%d process-results=%d group-no-children=%d"
        " group-untestable=%d\n"
        "result errors=%d\n%s\n"
        % (read, ignored, stopped, unreadable, leaves, groups, hashes, limited, implied, pairs, files,
           means, not_number, zero, process, childless, untestable, errors, FOOTER)
    )


def one(obj, name="r.json"):
    return run({name: dump(obj)}, [name])


class LayoutTests(unittest.TestCase):
    def test_clean_file_has_no_errors(self):
        self.assertEqual(one(clean()), (0, (
            "files read=1 ignored=0 stopped=0 unreadable=0 leaf-tasks=3 groups=1 git-hashes=1 limited=0\n"
            "tested implied-n=4 n-mismatch=1 n-files=0 group-mean=0\n"
            "skipped stderr-not-number=0 stderr-zero=0 process-results=0 group-no-children=0 group-untestable=1\n"
            "result errors=0\n"
            "not checked: metrics other than acc and acc_norm, group standard errors, per-sample files, "
            "whether a score is correct, whether a file was rerun or copied, how good a model is\n"), ""))

    def test_missing_tables_stop_the_file(self):
        files = {"a.json": dump({"x": 1}), "b.json": dump({"results": [], "configs": {}})}
        self.assertEqual(run(files, ["a.json", "b.json"]), (1, (
            "a.json - - layout error: the file has no top-level results object\n"
            "b.json - - layout error: results is missing or not a JSON object\n"
            "b.json - - layout error: versions is missing or not a JSON object\n"
            + tail(stopped=2, leaves=0, groups=0, hashes=0, implied=0, pairs=0, means=0, untestable=0, errors=3)), ""))

    def test_bad_entries_and_values(self):
        data = clean()
        results, configs, versions = data["results"], data["configs"], data["versions"]
        results["delta"] = 5
        configs["delta"] = {"task": "delta"}
        versions["delta"] = 1.0
        results["eps"] = entry("eps", 0.5, 10)
        configs["eps"] = "eps"
        results["zeta"] = entry("zeta", 0.5, 10)
        configs["zeta"] = {"task": "zeta"}
        results["eta"] = {"alias": "eta", "acc,none": "0.5", "acc_norm,none": 1.5,
                          "acc_stderr,none": 0.1, "acc_norm_stderr,none": 0.1}
        results["theta"] = {"alias": "theta", "acc,none": 0.5, "acc_norm,none": 0.5,
                            "acc_norm_stderr,none": -0.1, "acc,bad filter": 0.5}
        for task in ("eta", "theta"):
            configs[task] = {"task": task}
            versions[task] = 1.0
        raw = dump(data).replace(b'"acc,none": "0.5"',
                                 b'"acc,none": "0.5", "acc_norm,flt": NaN, "acc_norm_stderr,flt": 0.1')
        self.assertEqual(run({"v.json": raw}, ["v.json"]), (1, (
            "v.json delta - layout error: the task entry is not a JSON object\n"
            "v.json eps - layout error: the task config is not a JSON object\n"
            "v.json zeta - layout error: the task has no versions entry\n"
            "v.json eta acc,none layout error: the value is not a number from 0 to 1\n"
            "v.json eta acc_norm,flt layout error: the value is not a number from 0 to 1\n"
            "v.json eta acc_norm,none layout error: the value is not a number from 0 to 1\n"
            "v.json theta acc,none layout error: the value has no acc_stderr,none key\n"
            "v.json theta acc_norm,none layout error: the stderr is negative\n"
            "v.json theta ? layout error: a metric key has an unexpected filter\n"
            + tail(leaves=8, implied=5, errors=9)), ""))

    def test_invalid_json_exits_2(self):
        files = {"a.json": b"\xff{}", "b.json": b'{"results": ', "c.json": b'{"results": {}, "results": {}}'}
        self.assertEqual(run(files, ["a.json", "b.json", "c.json"]), (2, (
            "a.json - - json error: the file is not UTF-8 text\n"
            "b.json - - json error: the file is not valid JSON\n"
            "c.json - - json error: the JSON repeats a key in an object\n"
            + tail(read=0, unreadable=3, leaves=0, groups=0, hashes=0, implied=0, pairs=0, means=0,
                   untestable=0, errors=3)), ""))

    def test_directory_walk_ignores_other_files(self):
        files = {"d/a/results.json": dump(clean()), "d/b.json": dump({"x": 1}), "d/c.txt": b"hi",
                 "d/z.json": dump([1])}
        self.assertEqual(run(files, ["d"]), (0, tail(ignored=2), ""))


class ImpliedNTests(unittest.TestCase):
    def test_acc_plus_0_001(self):
        data = clean()
        data["results"]["alpha"]["acc,none"] += 0.001
        self.assertEqual(one(data), (1, (
            "r.json alpha acc,none implied-n error: accuracy 0.551 with stderr 0.05 implies 99.960 questions,"
            " not a whole number of at least 2\n"
            + tail(pairs=0, means=0, untestable=1, errors=1)), ""))

    def test_stderr_raised_2_percent(self):
        data = clean()
        data["results"]["gamma"]["acc_stderr,none"] *= 1.02
        self.assertEqual(one(data), (1, (
            "r.json gamma acc,none implied-n error: accuracy 0.737 with stderr 0.01420787232614497 implies"
            " 961.208 questions, not a whole number of at least 2\n"
            + tail(errors=1)), ""))

    def test_whole_n_with_fractional_correct_count(self):
        data = clean()
        data["results"]["gamma"]["acc,none"] = 0.5
        data["results"]["gamma"]["acc_stderr,none"] = 0.05
        self.assertEqual(one(data), (1, (
            "r.json gamma acc,none implied-n error: accuracy 0.5 over 101 questions gives 50.500 correct"
            " answers, not a whole number\n"
            + tail(errors=1)), ""))

    def test_impossible_stderr(self):
        data = clean()
        gamma = data["results"]["gamma"]
        gamma["acc_stderr,none"] = 0.0
        gamma["acc_norm,none"] = 1.0
        gamma["acc_norm_stderr,none"] = 0.01
        data["results"]["iota"] = {"alias": "iota", "acc,none": 0.5, "acc_stderr,none": 1e-300}
        data["results"]["kappa"] = {"alias": "kappa", "acc,none": 0.5, "acc_stderr,none": 1000.0}
        for task in ("iota", "kappa"):
            data["configs"][task] = {"task": task}
            data["versions"][task] = 1.0
        self.assertEqual(one(data), (1, (
            "r.json gamma acc,none implied-n error: accuracy 0.737 with stderr 0 is impossible;"
            " only accuracy 0 or 1 has stderr 0\n"
            "r.json gamma acc_norm,none implied-n error: accuracy 1.0 with stderr 0.01 is impossible;"
            " accuracy 0 or 1 has stderr 0\n"
            "r.json iota acc,none implied-n error: accuracy 0.5 with stderr 1e-300 implies more than"
            " 1e15 questions\n"
            "r.json kappa acc,none implied-n error: accuracy 0.5 with stderr 1000.0 implies 1.000 questions,"
            " not a whole number of at least 2\n"
            + tail(leaves=5, implied=7, errors=4)), ""))

    def test_skips_are_counted_not_errors(self):
        data = clean()
        results, configs, versions = data["results"], data["configs"], data["versions"]
        results["alpha"]["acc_stderr,none"] = "N/A"
        results["omega"] = entry("omega", 0.3, 40)
        configs["omega"] = {"task": "omega", "process_results": "def process_results(doc, results): ..."}
        results["zero"] = {"alias": "zero", "acc,none": 0.0, "acc_stderr,none": 0.0}
        results["one"] = {"alias": "one", "acc,none": 1.0, "acc_stderr,none": 0.0}
        results["inf"] = {"alias": "inf", "acc,none": 0.5, "acc_stderr,none": float("inf")}
        for task in ("omega", "zero", "one", "inf"):
            versions[task] = 1.0
            configs.setdefault(task, {"task": task})
        self.assertEqual(one(data), (0, tail(
            leaves=7, implied=3, pairs=0, means=0, not_number=2, zero=2, process=1, untestable=1), ""))


class PairAndFilesTests(unittest.TestCase):
    def test_acc_norm_implies_other_n(self):
        data = clean()
        data["results"]["alpha"] = entry(" - alpha", 0.55, 100, 0.6, 105)
        self.assertEqual(one(data), (1, (
            "r.json alpha acc_norm,none n-mismatch error: acc_norm implies 105 questions but acc implies 100\n"
            + tail(errors=1)), ""))

    def test_same_task_other_n_in_second_file(self):
        second = clean()
        second["results"]["gamma"] = entry("gamma", 0.737, 2000)
        limited = clean()
        limited["results"]["gamma"] = entry("gamma", 0.737, 3000)
        limited["config"]["limit"] = 10
        other_version = clean()
        other_version["results"]["gamma"] = entry("gamma", 0.737, 4000)
        other_version["versions"]["gamma"] = 3.0
        no_config = clean()
        no_config["results"]["gamma"] = entry("gamma", 0.737, 5000)
        no_config["config"] = "made-up"
        files = {"1.json": dump(clean()), "2.json": dump(second), "3.json": dump(limited),
                 "4.json": dump(other_version), "5.json": dump(no_config)}
        self.assertEqual(run(files, ["1.json", "2.json", "3.json", "4.json", "5.json"]), (1, (
            "2.json gamma acc,none n-files error: implies 2000 questions but 1.json implies 1000"
            " for the same task version\n"
            + tail(read=5, leaves=15, groups=5, limited=2, implied=20, pairs=5, files=7, means=0,
                   untestable=5, errors=1)), ""))


class GroupTests(unittest.TestCase):
    def test_unequal_subtask_sizes_skip_group_mean(self):
        weighted = clean()
        self.assertEqual(one(weighted), (0, tail(means=0, untestable=1), ""))
        unweighted = clean()
        unweighted["results"]["suite"]["acc,none"] = (0.55 + 0.42) / 2
        self.assertEqual(one(unweighted), (0, tail(means=0, untestable=1), ""))

    def test_equal_sized_group_checked_and_off_by_0_002(self):
        self.assertEqual(one(equal_sized()), (0, tail(means=1, untestable=0), ""))
        data = equal_sized()
        data["results"]["suite"]["acc,none"] += 0.002
        self.assertEqual(one(data), (1, (
            "r.json suite acc,none group-mean error: 0.487 but the mean of"
            " 2 equal-sized subtasks (100 questions each) is 0.485\n"
            + tail(means=1, untestable=0, errors=1)), ""))

    def test_sample_file_and_unweighted_group_score(self):
        sample_path = pathlib.Path(__file__).resolve().parent.parent / "samples" / "valid-results.json"
        raw = sample_path.read_bytes()
        self.assertEqual(run({"samples/valid-results.json": raw}, ["samples/valid-results.json"]),
                         (0, tail(means=0, untestable=1), ""))
        obj = json.loads(raw.decode("utf-8"))
        obj["results"]["suite"]["acc,none"] = (0.55 + 0.42) / 2
        self.assertEqual(one(obj), (0, tail(means=0, untestable=1), ""))

    def test_nested_and_childless_groups(self):
        data = clean()
        old = data["results"]
        data["results"] = {
            "outer": {"alias": "outer", "acc,none": 0.5, "acc_stderr,none": 0.01},
            "suite": dict(old["suite"], alias=" - suite"),
            "alpha": dict(old["alpha"], alias="  - alpha"),
            "beta": dict(old["beta"], alias="  - beta"),
            "suite2": {"alias": " - suite2", "acc,none": 0.737, "acc_stderr,none": 0.01},
            "gamma": dict(old["gamma"], alias="  - gamma"),
            "deep": entry("   - deep", 0.25, 40),
            "lonely": {"alias": "lonely", "acc,none": 0.5},
            "noalias": {"acc,none": 0.5},
        }
        data["configs"]["deep"] = {"task": "deep"}
        data["versions"]["deep"] = 1.0
        self.assertEqual(one(data), (0, tail(leaves=4, groups=5, implied=5, means=1, childless=1,
                                             untestable=3), ""))

    def test_incomplete_child_discovery_skips_group_mean(self):
        missing_alias = clean()
        del missing_alias["results"]["beta"]["alias"]
        self.assertEqual(one(missing_alias), (0, tail(means=0, untestable=1), ""))
        first_missing_alias = clean()
        del first_missing_alias["results"]["alpha"]["alias"]
        self.assertEqual(one(first_missing_alias), (0, tail(means=0, untestable=1), ""))
        non_object = clean()
        non_object["results"]["beta"] = 5
        self.assertEqual(one(non_object), (1, (
            "r.json beta - layout error: the task entry is not a JSON object\n"
            + tail(implied=3, means=0, untestable=1, errors=1)), ""))
        first_non_object = clean()
        first_non_object["results"]["alpha"] = 5
        self.assertEqual(one(first_non_object), (1, (
            "r.json alpha - layout error: the task entry is not a JSON object\n"
            + tail(implied=2, pairs=0, means=0, untestable=1, errors=1)), ""))


class CliTests(unittest.TestCase):
    def test_usage_errors(self):
        for argv, problem in (([], "at least one PATH is required"),
                              (["--json", "--json", "x"], "--json given twice"),
                              (["-v", "x"], 'unexpected option "-v"')):
            self.assertEqual(run({}, argv), (2, "", "error: %s\n%s\n" % (problem, USAGE)))

    def test_input_errors(self):
        files = {"d/a.json": dump(clean())}
        self.assertEqual(run(files, ["missing.json", "bad", "d"], broken=("bad",)), (2, (
            "missing.json - - input error: cannot read the file\n"
            "bad - - input error: cannot read the directory\n"
            + tail(unreadable=2, errors=2)), ""))

    def test_json_output(self):
        data = equal_sized()
        data["results"]["suite"]["acc,none"] += 0.002
        code, out, err = run({"r.json": dump(data)}, ["--json", "r.json"])
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("}\n"))
        self.assertEqual(json.loads(out), {
            "errors": 1, "files_read": 1, "git_hashes": 1, "groups": 1, "ignored": 0, "leaf_tasks": 3,
            "limited": 0, "not_checked": FOOTER, "stopped": 0, "unreadable": 0,
            "findings": [{
                "check": "group-mean", "file": "r.json", "metric": "acc,none", "severity": "error",
                "task": "suite",
                "message": "0.487 but the mean of 2 equal-sized subtasks (100 questions each)"
                           " is 0.485"}],
            "skipped": {"group-no-children": 0, "group-untestable": 0, "process-results": 0,
                        "stderr-not-number": 0, "stderr-zero": 0},
            "tested": {"group-mean": 1, "implied-n": 4, "n-files": 0, "n-mismatch": 1},
        })
        self.assertEqual(out, json.dumps(json.loads(out), indent=2, sort_keys=True) + "\n")

    def test_display_is_sanitized(self):
        data = clean()
        data["results"]["bad\nname"] = entry("bad", 0.5, 3)
        data["configs"]["bad\nname"] = {"task": "x"}
        data["versions"]["bad\nname"] = 1.0
        data["results"]["gamma"]["acc,x y"] = 0.5
        self.assertEqual(one(data, "we\x1bird.json"), (1, (
            "we\\x1bird.json gamma ? layout error: a metric key has an unexpected filter\n"
            "we\\x1bird.json ? acc,none implied-n error: accuracy 0.5 over 3 questions gives 1.500 correct"
            " answers, not a whole number\n"
            + tail(leaves=4, implied=5, errors=2)), ""))
        self.assertEqual(run({}, ["caf\xe9.json", "\udcff.json"]), (2, (
            "caf\\xe9.json - - input error: cannot read the file\n"
            "\\udcff.json - - input error: cannot read the file\n"
            + tail(read=0, unreadable=2, leaves=0, groups=0, hashes=0, implied=0, pairs=0, means=0,
                   untestable=0, errors=2)), ""))


if __name__ == "__main__":
    unittest.main()
