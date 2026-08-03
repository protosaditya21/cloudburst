"""S3 buckets. S3 is global-per-account but buckets live in a home region;
list_resources is called once (region=None is fine) and returns all buckets.
"""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "s3"


def list_resources(session, region) -> List[Resource]:
    s3 = session.client("s3")
    resources: List[Resource] = []
    for bucket in s3.list_buckets()["Buckets"]:
        name = bucket["Name"]
        try:
            loc = s3.get_bucket_location(Bucket=name)["LocationConstraint"] or "us-east-1"
        except Exception:
            loc = None
        # Only claim buckets that belong to the region we were asked about,
        # unless region is None (S3 is invoked once globally by the CLI).
        if region is not None and loc is not None and loc != region:
            continue
        try:
            tags_resp = s3.get_bucket_tagging(Bucket=name)
            tags = {t["Key"]: t["Value"] for t in tags_resp.get("TagSet", [])}
        except Exception:
            tags = {}
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="s3-bucket",
            resource_id=name, name=name, region=loc, tags=tags, raw=bucket,
        ))
    return resources


def _empty_bucket(s3, name):
    """Delete all object versions + delete markers, then all objects
    (for buckets without versioning), so the bucket itself can be removed.
    """
    paginator = s3.get_paginator("list_object_versions")
    for page in paginator.paginate(Bucket=name):
        to_delete = []
        for v in page.get("Versions", []):
            to_delete.append({"Key": v["Key"], "VersionId": v["VersionId"]})
        for m in page.get("DeleteMarkers", []):
            to_delete.append({"Key": m["Key"], "VersionId": m["VersionId"]})
        if to_delete:
            s3.delete_objects(Bucket=name, Delete={"Objects": to_delete, "Quiet": True})

    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=name):
        to_delete = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if to_delete:
            s3.delete_objects(Bucket=name, Delete={"Objects": to_delete, "Quiet": True})


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    s3 = session.client("s3")
    try:
        _empty_bucket(s3, resource.resource_id)
        s3.delete_bucket(Bucket=resource.resource_id)
        return DeleteResult(resource, "deleted")
    except Exception as e:  # noqa: BLE001
        return DeleteResult(resource, "failed", detail=str(e))
