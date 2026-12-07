"""Validate result tables and compare implied question counts."""

import json
import math
import re
from typing import Any, Optional

from . import reader
from .model import Report

TASK_RE = r'[A-Za-z0-9_.:+\-]{1,200}'
METRIC_RE = r'(acc|acc_norm),([A-Za-z0-9_.:+\-]{1,50})'
DASH_RE = r'( *)- .*'
N_TOLERANCE = 1e-5
COUNT_TOLERANCE = 1e-6
MEAN_TOLERANCE = 1e-9
MAX_N = 1e15


def is_number(value: Any) -> bool:
    return type(value) is float and math.isfinite(value)


def is_metric_key(key: str) -> bool:
    return key.startswith('acc,') or key.startswith('acc_norm,')


def show_task(name: str) -> str:
    return name if re.fullmatch(TASK_RE, name) else '?'


def depth(alias: Any) -> Optional[int]:
    if not isinstance(alias, str):
        return None
    match = re.fullmatch(DASH_RE, alias, re.S)
    return len(match.group(1)) if match else 0


class Checker:
    def __init__(self, report: Report) -> None:
        self.report = report
        self.seen = {}

    def implied(self, display: str, task: str, key: str, p: float, s: Any) -> Optional[int]:
        report = self.report
        if not is_number(s):
            report.skipped['stderr-not-number'] += 1
            return None
        if s == 0.0 and (p == 0.0 or p == 1.0):
            report.skipped['stderr-zero'] += 1
            return None
        report.tested['implied-n'] += 1
        message = None
        if s == 0.0:
            message = 'accuracy %r with stderr 0 is impossible; only accuracy 0 or 1 has stderr 0' % p
        elif p == 0.0 or p == 1.0:
            message = 'accuracy %r with stderr %r is impossible; accuracy 0 or 1 has stderr 0' % (p, s)
        else:
            square = s * s
            n = p * (1.0 - p) / square + 1.0 if square else math.inf
            if not n <= MAX_N:
                message = 'accuracy %r with stderr %r implies more than 1e15 questions' % (p, s)
            else:
                count = round(n)
                if count < 2 or abs(n - count) > N_TOLERANCE * count:
                    message = 'accuracy %r with stderr %r implies %.3f questions, not a whole number of at least 2' % (p, s, n)
                else:
                    correct = p * count
                    if abs(correct - round(correct)) > COUNT_TOLERANCE * count:
                        message = 'accuracy %r over %d questions gives %.3f correct answers, not a whole number' % (p, count, correct)
                    else:
                        return count
        report.add(display, task, key, 'implied-n', message)
        return None

    def check_bytes(self, display: str, data: bytes, named: bool) -> None:
        report = self.report
        try:
            obj = reader.parse(data)
        except reader.StopError as error:
            report.unreadable += 1
            report.add(display, '-', '-', 'json', str(error))
            return
        if not isinstance(obj, dict) or 'results' not in obj:
            if named:
                report.stopped += 1
                report.add(display, '-', '-', 'layout', 'the file has no top-level results object')
            else:
                report.ignored += 1
            return
        report.files_read += 1
        bad = [key for key in ('results', 'configs', 'versions') if not isinstance(obj.get(key), dict)]
        if bad:
            report.stopped += 1
            for key in bad:
                report.add(display, '-', '-', 'layout', key + ' is missing or not a JSON object')
            return
        git_hash = obj.get('git_hash')
        if isinstance(git_hash, str) and git_hash not in report.git_hashes:
            report.git_hashes.append(git_hash)
        config = obj.get('config')
        compare = isinstance(config, dict) and config.get('limit') is None
        if not compare:
            report.limited += 1
        results, configs, versions = obj['results'], obj['configs'], obj['versions']
        valid = {}
        counts = {}
        for name, entry in results.items():
            leaf = name in configs
            if leaf:
                report.leaf_tasks += 1
            else:
                report.groups += 1
            task = show_task(name)
            if not isinstance(entry, dict):
                report.add(display, task, '-', 'layout', 'the task entry is not a JSON object')
                continue
            if leaf and not isinstance(configs[name], dict):
                report.add(display, task, '-', 'layout', 'the task config is not a JSON object')
                continue
            if leaf and name not in versions:
                report.add(display, task, '-', 'layout', 'the task has no versions entry')
            valid[name] = []
            counts[name] = {}
            for key, value in entry.items():
                if not is_metric_key(key):
                    continue
                match = re.fullmatch(METRIC_RE, key)
                if not match:
                    report.add(display, task, '?', 'layout', 'a metric key has an unexpected filter')
                elif not is_number(value) or not 0.0 <= value <= 1.0:
                    report.add(display, task, key, 'layout', 'the value is not a number from 0 to 1')
                else:
                    stderr_key = match.group(1) + '_stderr,' + match.group(2)
                    if leaf and stderr_key not in entry:
                        report.add(display, task, key, 'layout', 'the value has no %s key' % stderr_key)
                    elif leaf and is_number(entry[stderr_key]) and entry[stderr_key] < 0.0:
                        report.add(display, task, key, 'layout', 'the stderr is negative')
                    else:
                        valid[name].append(key)
            if not leaf:
                continue
            for key in valid[name]:
                if 'process_results' in configs[name]:
                    report.skipped['process-results'] += 1
                    continue
                metric, filt = key.split(',', 1)
                count = self.implied(display, task, key, entry[key], entry[metric + '_stderr,' + filt])
                if count is not None:
                    counts[name][key] = count
            for key in valid[name]:
                if key.startswith('acc_norm,') and key in counts[name]:
                    other = 'acc,' + key.split(',', 1)[1]
                    if other in counts[name]:
                        report.tested['n-mismatch'] += 1
                        if counts[name][key] != counts[name][other]:
                            report.add(display, task, key, 'n-mismatch', 'acc_norm implies %d questions but acc implies %d' % (counts[name][key], counts[name][other]))
            if compare and name in versions:
                version = json.dumps(versions[name], sort_keys=True)
                for key in valid[name]:
                    if key not in counts[name]:
                        continue
                    identity = (name, version, key)
                    count = counts[name][key]
                    if identity not in self.seen:
                        self.seen[identity] = (count, display)
                    else:
                        report.tested['n-files'] += 1
                        first, first_display = self.seen[identity]
                        if count != first:
                            report.add(display, task, key, 'n-files', 'implies %d questions but %s implies %d for the same task version' % (count, first_display, first))
        items = list(results.items())
        for index, (name, entry) in enumerate(items):
            if name in configs or not isinstance(entry, dict):
                continue
            level = depth(entry.get('alias'))
            children = []
            incomplete = False
            if level is not None:
                for child, child_entry in items[index + 1:]:
                    if not isinstance(child_entry, dict):
                        incomplete = True
                        break
                    child_level = depth(child_entry.get('alias'))
                    if child_level is None:
                        incomplete = True
                        break
                    if child_level <= level:
                        break
                    if child_level == level + 1:
                        children.append(child)
            if incomplete:
                for _ in valid[name]:
                    report.skipped['group-untestable'] += 1
                continue
            if not children:
                report.skipped['group-no-children'] += 1
                continue
            for key in valid[name]:
                if any(key not in counts.get(child, {}) for child in children):
                    report.skipped['group-untestable'] += 1
                    continue
                child_counts = {counts[child][key] for child in children}
                if len(child_counts) != 1:
                    report.skipped['group-untestable'] += 1
                    continue
                report.tested['group-mean'] += 1
                per_task = next(iter(child_counts))
                mean = math.fsum(results[child][key] for child in children) / len(children)
                if abs(entry[key] - mean) > MEAN_TOLERANCE * abs(mean):
                    report.add(display, show_task(name), key, 'group-mean', '%r but the mean of %d equal-sized subtasks (%d questions each) is %r' % (entry[key], len(children), per_task, mean))
