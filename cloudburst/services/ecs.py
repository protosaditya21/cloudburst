"""ECS: services (scaled to 0 and deleted), then clusters."""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "ecs"


def list_resources(session, region) -> List[Resource]:
    client = session.client("ecs", region_name=region)
    resources: List[Resource] = []

    for cluster_arn in client.list_clusters()["clusterArns"]:
        service_arns = client.list_services(cluster=cluster_arn)["serviceArns"]
        for svc_arn in service_arns:
            resources.append(Resource(
                service=SERVICE_NAME, resource_type="ecs-service",
                resource_id=svc_arn, name=svc_arn.split("/")[-1],
                region=region, tags={}, raw={"cluster": cluster_arn},
            ))
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="ecs-cluster",
            resource_id=cluster_arn, name=cluster_arn.split("/")[-1],
            region=region, tags={}, raw=None,
        ))

    return resources


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    client = session.client("ecs", region_name=region)
    try:
        if resource.resource_type == "ecs-service":
            cluster = resource.raw["cluster"]
            client.update_service(cluster=cluster, service=resource.resource_id, desiredCount=0)
            client.delete_service(cluster=cluster, service=resource.resource_id, force=True)
        elif resource.resource_type == "ecs-cluster":
            client.delete_cluster(cluster=resource.resource_id)
        else:
            return DeleteResult(resource, "skipped", detail="unknown resource_type")
        return DeleteResult(resource, "deleted")
    except Exception as e:  # noqa: BLE001
        return DeleteResult(resource, "failed", detail=str(e))
