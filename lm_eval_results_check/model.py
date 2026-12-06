"""Findings and the run report."""

from dataclasses import dataclass, field
from typing import Dict, List

SKIP_KEYS = (
    "stderr-not-number",
    "stderr-zero",
    "process-results",
    "group-no-children",
    "group-untestable",
)
TESTED_KEYS = ("implied-n", "n-mismatch", "n-files", "group-mean")


@dataclass(frozen=True)
class Finding:
    file: str
    task: str
    metric: str
    check_id: str
    severity: str
    message: str


@dataclass
class Report:
    findings: List[Finding] = field(default_factory=list)
    files_read: int = 0
    ignored: int = 0
    stopped: int = 0
    unreadable: int = 0
    leaf_tasks: int = 0
    groups: int = 0
    limited: int = 0
    git_hashes: List[str] = field(default_factory=list)
    tested: Dict[str, int] = field(default_factory=lambda: {k: 0 for k in TESTED_KEYS})
    skipped: Dict[str, int] = field(default_factory=lambda: {k: 0 for k in SKIP_KEYS})

    def add(self, file: str, task: str, metric: str, check_id: str, message: str) -> None:
        self.findings.append(Finding(file, task, metric, check_id, "error", message))

    def errors(self) -> int:
        return len(self.findings)
