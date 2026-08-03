"""Load balancers: Classic ELB and ELBv2 (ALB/NLB)."""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "elb"


def list_resources(session, region) -> List[Resource]:
    resources: List[Resource] = []

    classic = session.client("elb", region_name=region)
    for lb in classic.describe_load_balancers()["LoadBalancerDescriptions"]:
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="classic-elb",
            resource_id=lb["LoadBalancerName"], name=lb["LoadBalancerName"],
            region=region, tags={}, raw=lb,
        ))

    v2 = session.client("elbv2", region_name=region)
    for lb in v2.describe_load_balancers()["LoadBalancers"]:
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="elbv2",
            resource_id=lb["LoadBalancerArn"], name=lb["LoadBalancerName"],
            region=region, tags={}, raw=lb,
        ))

    return resources


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    try:
        if resource.resource_type == "classic-elb":
            session.client("elb", region_name=region).delete_load_balancer(
                LoadBalancerName=resource.resource_id
            )
        elif resource.resource_type == "elbv2":
            session.client("elbv2", region_name=region).delete_load_balancer(
                LoadBalancerArn=resource.resource_id
            )
        else:
            return DeleteResult(resource, "skipped", detail="unknown resource_type")
        return DeleteResult(resource, "deleted")
    except Exception as e:  # noqa: BLE001
        return DeleteResult(resource, "failed", detail=str(e))
