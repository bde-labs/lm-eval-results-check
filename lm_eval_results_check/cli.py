"""Command line interface for the offline checker."""

import json
import sys
from typing import List, Optional, TextIO, Tuple

from .checks import Checker
from .model import Report, SKIP_KEYS, TESTED_KEYS
from .reader import DiskFS

USAGE = 'usage: python3 -B -m lm_eval_results_check [--json] PATH...'
FOOTER = 'not checked: metrics other than acc and acc_norm, group standard errors, per-sample files, whether a score is correct, whether a file was rerun or copied, how good a model is'


def show(text: str) -> str:
    ascii_text = text.encode('ascii', 'backslashreplace').decode('ascii')
    return ''.join('\\x%02x' % ord(char) if ord(char) < 32 or ord(char) == 127 else char for char in ascii_text)


def parse_args(argv: List[str]) -> Tuple[bool, List[str], Optional[str]]:
    as_json = False
    paths = []
    for arg in argv:
        if arg == '--json':
            if as_json:
                return False, [], '--json given twice'
            as_json = True
        elif arg.startswith('-'):
            return False, [], 'unexpected option "%s"' % show(arg)
        else:
            paths.append(arg)
    if not paths:
        return False, [], 'at least one PATH is required'
    return as_json, paths, None


def run(paths: List[str], fs: DiskFS) -> Report:
    report = Report()
    checker = Checker(report)

    def read_file(name: str, named: bool) -> None:
        try:
            data = fs.read(name)
        except OSError:
            report.unreadable += 1
            report.add(show(name), '-', '-', 'input', 'cannot read the file')
        else:
            checker.check_bytes(show(name), data, named)

    for path in paths:
        if fs.is_dir(path):
            try:
                files = fs.walk(path)
            except OSError:
                report.unreadable += 1
                report.add(show(path), '-', '-', 'input', 'cannot read the directory')
                continue
            for name in files:
                read_file(name, False)
        else:
            read_file(path, True)
    return report


def main(argv: List[str], stdout: TextIO, stderr: TextIO, fs: Optional[DiskFS] = None) -> int:
    as_json, paths, problem = parse_args(argv)
    if problem is not None:
        stderr.write('error: %s\n%s\n' % (problem, USAGE))
        return 2
    report = run(paths, fs if fs is not None else DiskFS())
    if as_json:
        result = {key: getattr(report, key) for key in ('files_read', 'ignored', 'stopped', 'unreadable', 'leaf_tasks', 'groups', 'limited')}
        result.update(git_hashes=len(report.git_hashes), findings=[{'file': f.file, 'task': f.task, 'metric': f.metric, 'check': f.check_id, 'severity': f.severity, 'message': f.message} for f in report.findings], tested=report.tested, skipped=report.skipped, errors=report.errors(), not_checked=FOOTER)
        json.dump(result, stdout, indent=2, sort_keys=True)
        stdout.write('\n')
    else:
        for finding in report.findings:
            stdout.write('%s %s %s %s %s: %s\n' % (finding.file, finding.task, finding.metric, finding.check_id, finding.severity, finding.message))
        stdout.write('files read=%d ignored=%d stopped=%d unreadable=%d leaf-tasks=%d groups=%d git-hashes=%d limited=%d\n' % (report.files_read, report.ignored, report.stopped, report.unreadable, report.leaf_tasks, report.groups, len(report.git_hashes), report.limited))
        stdout.write('tested ' + ' '.join('%s=%d' % (key, report.tested[key]) for key in TESTED_KEYS) + '\n')
        stdout.write('skipped ' + ' '.join('%s=%d' % (key, report.skipped[key]) for key in SKIP_KEYS) + '\n')
        stdout.write('result errors=%d\n%s\n' % (report.errors(), FOOTER))
    return 2 if report.unreadable else 1 if report.errors() else 0


def main_cli() -> int:
    return main(sys.argv[1:], sys.stdout, sys.stderr)
