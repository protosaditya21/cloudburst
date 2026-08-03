"""RDS: DB instances, DB clusters, and manual snapshots."""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "rds"


def list_resources(session, region) -> List[Resource]:
    rds = session.client("rds", region_name=region)
    resources: List[Resource] = []

    for db in rds.describe_db_instances()["DBInstances"]:
        tags = {t["Key"]: t["Value"] for t in db.get("TagList", [])}
        # Skip instances that are members of a cluster; the cluster delete handles them.
        if db.get("DBClusterIdentifier"):
            continue
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="rds-instance",
            resource_id=db["DBInstanceIdentifier"], name=db["DBInstanceIdentifier"],
            region=region, tags=tags, raw=db,
        ))

    for cluster in rds.describe_db_clusters()["DBClusters"]:
        tags = {t["Key"]: t["Value"] for t in cluster.get("TagList", [])}
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="rds-cluster",
            resource_id=cluster["DBClusterIdentifier"], name=cluster["DBClusterIdentifier"],
            region=region, tags=tags, raw=cluster,
        ))

    for snap in rds.describe_db_snapshots(SnapshotType="manual")["DBSnapshots"]:
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="rds-snapshot",
            resource_id=snap["DBSnapshotIdentifier"], name=snap["DBSnapshotIdentifier"],
            region=region, tags={}, raw=snap,
        ))

    return resources


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    rds = session.client("rds", region_name=region)
    try:
        if resource.resource_type == "rds-instance":
            rds.delete_db_instance(
                DBInstanceIdentifier=resource.resource_id,
                SkipFinalSnapshot=True,
                DeleteAutomatedBackups=True,
            )
        elif resource.resource_type == "rds-cluster":
            rds.delete_db_cluster(
                DBClusterIdentifier=resource.resource_id,
                SkipFinalSnapshot=True,
            )
        elif resource.resource_type == "rds-snapshot":
            rds.delete_db_snapshot(DBSnapshotIdentifier=resource.resource_id)
        else:
            return DeleteResult(resource, "skipped", detail="unknown resource_type")
        return DeleteResult(resource, "deleted")
    except Exception as e:  # noqa: BLE001
        return DeleteResult(resource, "failed", detail=str(e))
