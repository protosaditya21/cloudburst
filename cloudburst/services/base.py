"""Common interface every service module implements.

Each service module (cloudburst/services/<name>.py) must expose:

    SERVICE_NAME: str

    def list_resources(session, region) -> list[Resource]
    def delete_resource(session, region, resource, dry_run: bool) -> DeleteResult

This keeps the orchestrator in cli.py generic across services.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class Resource:
    """A single deletable AWS resource discovered by a service module."""

    service: str
    resource_type: str  # e.g. "ec2-instance", "s3-bucket"
    resource_id: str  # ARN or unique ID, used for --exclude id: matches
    name: Optional[str] = None  # Name tag or friendly name, for --exclude name:
    region: Optional[str] = None
    tags: Dict[str, str] = field(default_factory=dict)
    raw: Any = None  # original API response item, for delete_resource to use

    def to_log_dict(self) -> Dict[str, Any]:
        return {
            "service": self.service,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "name": self.name,
            "region": self.region,
            "tags": self.tags,
        }


@dataclass
class DeleteResult:
    resource: Resource
    status: str  # "deleted" | "dry-run" | "skipped" | "failed"
    detail: Optional[str] = None

    def to_log_dict(self) -> Dict[str, Any]:
        d = self.resource.to_log_dict()
        d["status"] = self.status
        d["detail"] = self.detail
        return d
