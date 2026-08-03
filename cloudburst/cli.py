"""cloudburst CLI.

Usage:
    python -m cloudburst.cli --profile <profile> (--region <r> [...] | --all-regions) \
        --services <svc1,svc2,...|all> [--exclude ...] [--yes]

Without --yes this only lists what WOULD be deleted (dry run). Nothing is
deleted unless you pass --yes and then retype the account ID when prompted.
"""

import argparse
import sys
import time

import boto3

from cloudburst.config import GLOBAL_SERVICES, MAX_DELETE_RETRIES, ORDER, SERVICE_REGISTRY
from cloudburst.filters import is_excluded, parse_exclude
from cloudburst.logger_setup import RunLog


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="cloudburst",
        description="Delete AWS resources across services/regions. DESTRUCTIVE.",
    )
    p.add_argument("--profile", default=None, help="AWS named profile")
    p.add_argument("--region", action="append", default=None,
                    help="Region to target; repeatable")
    p.add_argument("--all-regions", action="store_true",
                    help="Target every enabled region on the account")
    p.add_argument("--services", required=True,
                    help=f"Comma-separated from {list(SERVICE_REGISTRY)} or 'all'")
    p.add_argument("--exclude", action="append", default=[],
                    help="tag:Key=Value | id:<resource-id> | name:<regex>; repeatable")
    p.add_argument("--yes", action="store_true",
                    help="Actually delete. Omit for dry-run.")
    p.add_argument("--log-dir", default="./cloudburst-logs")
    args = p.parse_args(argv)

    if not args.region and not args.all_regions:
        p.error("must pass --region (repeatable) or --all-regions")

    return args


def resolve_services(spec: str):
    if spec == "all":
        return list(ORDER)
    requested = [s.strip() for s in spec.split(",") if s.strip()]
    unknown = [s for s in requested if s not in SERVICE_REGISTRY]
    if unknown:
        raise SystemExit(f"Unknown service(s): {unknown}. Available: {list(SERVICE_REGISTRY)}")
    # preserve safe ORDER for whatever subset was requested
    return [s for s in ORDER if s in requested]


def resolve_regions(session, args):
    if args.all_regions:
        ec2 = session.client("ec2", region_name="us-east-1")
        return sorted(r["RegionName"] for r in ec2.describe_regions(
            Filters=[{"Name": "opt-in-status", "Values": ["opt-in-not-required", "opted-in"]}]
        )["Regions"])
    return args.region


def confirm_account(session, account_id: str) -> None:
    sts_identity = session.client("sts").get_caller_identity()
    try:
        alias_resp = session.client("iam").list_account_aliases()
        alias = alias_resp["AccountAliases"][0] if alias_resp["AccountAliases"] else "(none)"
    except Exception:
        alias = "(unknown - insufficient IAM permission to check)"

    print("=" * 70)
    print("YOU ARE ABOUT TO PERMANENTLY DELETE RESOURCES IN A REAL AWS ACCOUNT")
    print(f"  Account ID : {account_id}")
    print(f"  Alias      : {alias}")
    print(f"  ARN used   : {sts_identity['Arn']}")
    print("=" * 70)
    typed = input(f"Type the account ID ({account_id}) to continue, anything else to abort: ")
    if typed.strip() != account_id:
        print("Confirmation did not match. Aborting, nothing was deleted.")
        sys.exit(1)


def run():
    args = parse_args()
    exclude_filters = [parse_exclude(e) for e in args.exclude]
    services = resolve_services(args.services)

    session = boto3.Session(profile_name=args.profile)
    account_id = session.client("sts").get_caller_identity()["Account"]

    if args.yes:
        confirm_account(session, account_id)
    else:
        print(f"[DRY RUN] account={account_id} — no resources will be deleted.")
        print("          Pass --yes (and confirm the account ID) to actually delete.\n")

    regions = resolve_regions(session, args)
    log = RunLog(args.log_dir, account_id, dry_run=not args.yes)

    for service_name in services:
        module = SERVICE_REGISTRY[service_name]
        service_regions = [None] if service_name in GLOBAL_SERVICES else regions

        for region in service_regions:
            label = region or "global"
            try:
                resources = module.list_resources(session, region)
            except Exception as e:  # noqa: BLE001
                print(f"[{service_name}/{label}] failed to list resources: {e}")
                continue

            if not resources:
                continue

            print(f"\n[{service_name}/{label}] found {len(resources)} resource(s)")

            for resource in resources:
                if is_excluded(resource, exclude_filters):
                    print(f"  SKIP (excluded)  {resource.resource_type:<18} {resource.resource_id}")
                    log.add({**resource.to_log_dict(), "status": "skipped-excluded"})
                    continue

                result = None
                for attempt in range(1, MAX_DELETE_RETRIES + 1):
                    result = module.delete_resource(session, region, resource, dry_run=not args.yes)
                    if result.status != "failed":
                        break
                    time.sleep(2 * attempt)  # dependency ordering issues often clear on retry

                tag = {
                    "dry-run": "WOULD DELETE",
                    "deleted": "DELETED",
                    "failed": "FAILED",
                    "skipped": "SKIPPED",
                }.get(result.status, result.status.upper())
                print(f"  {tag:<14} {resource.resource_type:<18} {resource.resource_id}"
                      + (f"  ({result.detail})" if result.detail else ""))
                log.add(result.to_log_dict())

    log_path = log.write()
    print(f"\nAudit log written to {log_path}")
    if not args.yes:
        print("This was a dry run. Re-run with --yes to actually delete.")


if __name__ == "__main__":
    run()
