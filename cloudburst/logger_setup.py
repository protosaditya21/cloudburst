"""Writes a timestamped JSON audit log of every resource seen/deleted/skipped."""

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List


class RunLog:
    def __init__(self, log_dir: str, account_id: str, dry_run: bool):
        os.makedirs(log_dir, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        mode = "dryrun" if dry_run else "delete"
        self.path = os.path.join(log_dir, f"cloudburst-{account_id}-{mode}-{ts}.json")
        self.account_id = account_id
        self.dry_run = dry_run
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.entries: List[Dict[str, Any]] = []

    def add(self, entry: Dict[str, Any]) -> None:
        self.entries.append(entry)

    def write(self) -> str:
        payload = {
            "account_id": self.account_id,
            "dry_run": self.dry_run,
            "started_at": self.started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "resource_count": len(self.entries),
            "resources": self.entries,
        }
        with open(self.path, "w") as f:
            json.dump(payload, f, indent=2, default=str)
        return self.path
