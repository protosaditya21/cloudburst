"""Non-default VPCs and the networking objects that must go before them:
NAT gateways, internet gateways (detach+delete), non-main route tables,
and subnets. Runs late in ORDER so instances/ENIs/load balancers using
this networking are already gone.
"""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "vpc"


def _tags_to_dict(tag_list):
    return {t["Key"]: t["Value"] for t in (tag_list or [])}


def list_resources(session, region) -> List[Resource]:
    ec2 = session.client("ec2", region_name=region)
    resources: List[Resource] = []

    non_default_vpc_ids = set()
    for vpc in ec2.describe_vpcs()["Vpcs"]:
        if vpc.get("IsDefault"):
            continue
        non_default_vpc_ids.add(vpc["VpcId"])
        tags = _tags_to_dict(vpc.get("Tags"))
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="vpc",
            resource_id=vpc["VpcId"], name=tags.get("Name"),
            region=region, tags=tags, raw=vpc,
        ))

    if not non_default_vpc_ids:
        return resources

    for nat in ec2.describe_nat_gateways(
        Filter=[{"Name": "vpc-id", "Values": list(non_default_vpc_ids)},
                {"Name": "state", "Values": ["available", "pending"]}]
    )["NatGateways"]:
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="nat-gateway",
            resource_id=nat["NatGatewayId"], name=None,
            region=region, tags=_tags_to_dict(nat.get("Tags")), raw=nat,
        ))

    for igw in ec2.describe_internet_gateways()["InternetGateways"]:
        for att in igw.get("Attachments", []):
            if att["VpcId"] in non_default_vpc_ids:
                resources.append(Resource(
                    service=SERVICE_NAME, resource_type="internet-gateway",
                    resource_id=igw["InternetGatewayId"], name=None,
                    region=region, tags=_tags_to_dict(igw.get("Tags")),
                    raw={"VpcId": att["VpcId"]},
                ))

    for rt in ec2.describe_route_tables(
        Filters=[{"Name": "vpc-id", "Values": list(non_default_vpc_ids)}]
    )["RouteTables"]:
        is_main = any(a.get("Main") for a in rt.get("Associations", []))
        if is_main:
            continue  # main route table is deleted implicitly with the VPC
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="route-table",
            resource_id=rt["RouteTableId"], name=None,
            region=region, tags=_tags_to_dict(rt.get("Tags")), raw=rt,
        ))

    for subnet in ec2.describe_subnets(
        Filters=[{"Name": "vpc-id", "Values": list(non_default_vpc_ids)}]
    )["Subnets"]:
        tags = _tags_to_dict(subnet.get("Tags"))
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="subnet",
            resource_id=subnet["SubnetId"], name=tags.get("Name"),
            region=region, tags=tags, raw=subnet,
        ))

    return resources


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    ec2 = session.client("ec2", region_name=region)
    try:
        if resource.resource_type == "nat-gateway":
            ec2.delete_nat_gateway(NatGatewayId=resource.resource_id)
        elif resource.resource_type == "internet-gateway":
            ec2.detach_internet_gateway(
                InternetGatewayId=resource.resource_id,
                VpcId=resource.raw["VpcId"],
            )
            ec2.delete_internet_gateway(InternetGatewayId=resource.resource_id)
        elif resource.resource_type == "route-table":
            ec2.delete_route_table(RouteTableId=resource.resource_id)
        elif resource.resource_type == "subnet":
            ec2.delete_subnet(SubnetId=resource.resource_id)
        elif resource.resource_type == "vpc":
            ec2.delete_vpc(VpcId=resource.resource_id)
        else:
            return DeleteResult(resource, "skipped", detail="unknown resource_type")
        return DeleteResult(resource, "deleted")
    except Exception as e:  # noqa: BLE001
        return DeleteResult(resource, "failed", detail=str(e))
