"""Service registry and the order services run in.

Order matters: CloudFormation stacks are torn down first since deleting
them cascades to everything they manage (fewer conflicts downstream).
Compute/data services that hold onto networking run before the `vpc`
module, which deletes the networking itself last.

Adding a service = write cloudburst/services/<name>.py implementing
list_resources/delete_resource, then add one line below.
"""

from cloudburst.services import (
    cloudformation,
    dynamodb,
    ec2,
    ecs,
    elb,
    lambda_service,
    rds,
    s3,
    vpc,
)

SERVICE_REGISTRY = {
    "cloudformation": cloudformation,
    "ecs": ecs,
    "lambda": lambda_service,
    "elb": elb,
    "rds": rds,
    "dynamodb": dynamodb,
    "ec2": ec2,
    "s3": s3,
    "vpc": vpc,
}

# Execution order. Anything not listed falls back to registry iteration order.
ORDER = [
    "cloudformation",
    "ecs",
    "lambda",
    "elb",
    "rds",
    "dynamodb",
    "ec2",
    "s3",
    "vpc",
]

# S3 is billed/named globally; it doesn't need per-region iteration.
GLOBAL_SERVICES = {"s3"}

MAX_DELETE_RETRIES = 3
