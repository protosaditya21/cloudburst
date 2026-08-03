"""CloudFormation stacks. Deleting a stack cascades to every resource it
manages, so this is usually the highest-leverage single deletion in an
account and should generally run before other services target the same
resources (see ORDER in cloudburst/config.py).
"""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "cloudformation"

_ACTIVE_STATUSES = {
    "CREATE_COMPLETE", "UPDATE_COMPLETE", "ROLLBACK_COMPLETE",
    "UPDATE_ROLLBACK_COMPLETE", "IMPORT_COMPLETE", "CREATE_FAILED", "UPDATE_FAILED",
}


def list_resources(session, region) -> List[Resource]:
    client = session.client("cloudformation", region_name=region)
    resources: List[Resource] = []
    paginator = client.get_paginator("list_stacks")
    for page in paginator.paginate(StackStatusFilter=list(_ACTIVE_STATUSES)):
        for stack in page["StackSummaries"]:
            # Nested stacks are deleted automatically by their parent.
            if stack.get("RootId"):
                continue
            resources.append(Resource(
                service=SERVICE_NAME, resource_type="cfn-stack",
                resource_id=stack["StackName"], name=stack["StackName"],
                region=region, tags={}, raw=stack,
            ))
    return resources


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    client = session.client("cloudformation", region_name=region)
    try:
        client.delete_stack(StackName=resource.resource_id)
        return DeleteResult(resource, "deleted", detail="delete initiated (async)")
    except Exception as e:  # noqa: BLE001
        return DeleteResult(resource, "failed", detail=str(e))
