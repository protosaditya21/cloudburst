"""EC2 resources: instances, EBS volumes/snapshots, Elastic IPs,
non-default security groups, key pairs.
"""

from typing import List

from cloudburst.services.base import DeleteResult, Resource

SERVICE_NAME = "ec2"


def _tags_to_dict(tag_list):
    return {t["Key"]: t["Value"] for t in (tag_list or [])}


def list_resources(session, region) -> List[Resource]:
    ec2 = session.client("ec2", region_name=region)
    resources: List[Resource] = []

    # Instances (skip ones already terminated/terminating)
    paginator = ec2.get_paginator("describe_instances")
    for page in paginator.paginate():
        for res in page["Reservations"]:
            for inst in res["Instances"]:
                if inst["State"]["Name"] in ("terminated", "shutting-down"):
                    continue
                tags = _tags_to_dict(inst.get("Tags"))
                resources.append(Resource(
                    service=SERVICE_NAME, resource_type="ec2-instance",
                    resource_id=inst["InstanceId"], name=tags.get("Name"),
                    region=region, tags=tags, raw=inst,
                ))

    # EBS volumes (unattached only — attached ones die with their instance)
    for vol in ec2.describe_volumes(
        Filters=[{"Name": "status", "Values": ["available"]}]
    )["Volumes"]:
        tags = _tags_to_dict(vol.get("Tags"))
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="ebs-volume",
            resource_id=vol["VolumeId"], name=tags.get("Name"),
            region=region, tags=tags, raw=vol,
        ))

    # EBS snapshots owned by this account
    for snap in ec2.describe_snapshots(OwnerIds=["self"])["Snapshots"]:
        tags = _tags_to_dict(snap.get("Tags"))
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="ebs-snapshot",
            resource_id=snap["SnapshotId"], name=tags.get("Name"),
            region=region, tags=tags, raw=snap,
        ))

    # Elastic IPs
    for addr in ec2.describe_addresses()["Addresses"]:
        tags = _tags_to_dict(addr.get("Tags"))
        rid = addr.get("AllocationId", addr.get("PublicIp"))
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="elastic-ip",
            resource_id=rid, name=tags.get("Name"),
            region=region, tags=tags, raw=addr,
        ))

    # Security groups, excluding each VPC's default group
    for sg in ec2.describe_security_groups()["SecurityGroups"]:
        if sg["GroupName"] == "default":
            continue
        tags = _tags_to_dict(sg.get("Tags"))
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="security-group",
            resource_id=sg["GroupId"], name=sg.get("GroupName"),
            region=region, tags=tags, raw=sg,
        ))

    # Key pairs
    for kp in ec2.describe_key_pairs()["KeyPairs"]:
        resources.append(Resource(
            service=SERVICE_NAME, resource_type="key-pair",
            resource_id=kp["KeyPairId"], name=kp.get("KeyName"),
            region=region, tags=_tags_to_dict(kp.get("Tags")), raw=kp,
        ))

    return resources


def delete_resource(session, region, resource: Resource, dry_run: bool) -> DeleteResult:
    if dry_run:
        return DeleteResult(resource, "dry-run")

    ec2 = session.client("ec2", region_name=region)
    try:
        if resource.resource_type == "ec2-instance":
            ec2.terminate_instances(InstanceIds=[resource.resource_id])
        elif resource.resource_type == "ebs-volume":
            ec2.delete_volume(VolumeId=resource.resource_id)
        elif resource.resource_type == "ebs-snapshot":
            ec2.delete_snapshot(SnapshotId=resource.resource_id)
        elif resource.resource_type == "elastic-ip":
            if resource.raw.get("Domain") == "vpc":
                ec2.release_address(AllocationId=resource.resource_id)
            else:
                ec2.release_address(PublicIp=resource.resource_id)
        elif resource.resource_type == "security-group":
            ec2.delete_security_group(GroupId=resource.resource_id)
        elif resource.resource_type == "key-pair":
            ec2.delete_key_pair(KeyPairId=resource.resource_id)
        else:
            return DeleteResult(resource, "skipped", detail="unknown resource_type")
        return DeleteResult(resource, "deleted")
    except Exception as e:  # noqa: BLE001 - report all failures, keep going
        return DeleteResult(resource, "failed", detail=str(e))
