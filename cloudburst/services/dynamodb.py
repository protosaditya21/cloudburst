"""DynamoDB tables."""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "dynamodb"


def list_resources(session, region) -> List[Resource]:
    client = session.client("dynamodb", region_name=region)
    resources: List[Resource] = []
    paginator = client.get_paginator("list_tables")
    for page in paginator.paginate():
        for name in page["TableNames"]:
            try:
                arn = client.describe_table(TableName=name)["Table"]["TableArn"]
                tags = {
                    t["Key"]: t["Value"]
                    for t in client.list_tags_of_resource(ResourceArn=arn).get("Tags", [])
                }
            except Exception:
                tags = {}
            resources.append(Resource(
                service=SERVICE_NAME, resource_type="dynamodb-table",
                resource_id=name, name=name, region=region, tags=tags, raw=None,
            ))
    return resources


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    client = session.client("dynamodb", region_name=region)
    try:
        client.delete_table(TableName=resource.resource_id)
        return DeleteResult(resource, "deleted")
    except Exception as e:  # noqa: BLE001
        return DeleteResult(resource, "failed", detail=str(e))
