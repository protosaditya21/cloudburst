"""Lambda functions."""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "lambda"


def list_resources(session, region) -> List[Resource]:
    client = session.client("lambda", region_name=region)
    resources: List[Resource] = []
    paginator = client.get_paginator("list_functions")
    for page in paginator.paginate():
        for fn in page["Functions"]:
            try:
                tags = client.list_tags(Resource=fn["FunctionArn"]).get("Tags", {})
            except Exception:
                tags = {}
            resources.append(Resource(
                service=SERVICE_NAME, resource_type="lambda-function",
                resource_id=fn["FunctionArn"], name=fn["FunctionName"],
                region=region, tags=tags, raw=fn,
            ))
    return resources


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    client = session.client("lambda", region_name=region)
    try:
        client.delete_function(FunctionName=resource.name)
        return DeleteResult(resource, "deleted")
    except Exception as e:  # noqa: BLE001
        return DeleteResult(resource, "failed", detail=str(e))
