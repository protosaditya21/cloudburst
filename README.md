# cloudburst

A command-line tool to **permanently delete resources from an AWS account** —
built for tearing down sandbox, sandbox-CI, or throwaway dev/test accounts.
The name is the warning label: it clears everything in its path.

> ⚠️ **THIS TOOL IS DESTRUCTIVE AND IRREVERSIBLE.**
> It deletes real infrastructure and real data. There is no undo, no recycle
> bin, and no confirmation dialog once you pass `--yes`. **Do not point this
> at a production account.** Read this entire README before running it.

---

## Table of contents

- [What it does](#what-it-does)
- [Safety model](#safety-model)
- [Supported services](#supported-services)
- [Installation](#installation)
- [Required IAM permissions](#required-iam-permissions)
- [Usage](#usage)
- [Examples](#examples)
- [Excluding resources](#excluding-resources)
- [How it works](#how-it-works)
- [Extending it](#extending-it)
- [Limitations](#limitations)
- [License](#license)

---

## What it does

`cloudburst` connects to an AWS account with credentials you provide, enumerates
resources across one or more regions and services, and deletes them in a
dependency-aware order (e.g. it detaches/deregisters before it deletes,
and empties S3 buckets before removing them).

It is conceptually similar to tools like `aws-nuke` — this is a smaller,
more readable/hackable implementation you can audit line-by-line before
trusting it with an account.

## Safety model

Several layers exist specifically to stop you from nuking the wrong thing:

1. **Dry-run by default.** Without `--yes`, the tool only *lists* what it
   would delete. Nothing is ever deleted unless you pass `--yes` explicitly.
2. **Account-ID confirmation.** With `--yes`, the tool prints the target
   account ID and alias and requires you to retype the account ID exactly
   before continuing.
3. **Explicit region scope.** You must pass `--region` or `--all-regions`.
   There is no silent "current region" fallback.
4. **Tag-based exclusion.** Any resource tagged `cloudburst-exclude=true` (or
   matching `--exclude` filters) is skipped and reported, never deleted.
5. **Service allow-list.** By default *no* service is targeted — you must
   pass `--services` (or `--services all`) so you consciously choose scope.
6. **Structured audit log.** Every run writes a timestamped JSON log of
   every resource that was seen, skipped, or deleted to `./cloudburst-logs/`.

None of this makes the tool "safe" in an absolute sense — it makes
irreversible AWS API calls. Treat every flag above as a seatbelt, not
an airbag.

## Supported services

| Service | Resources handled |
|---|---|
| EC2 | Instances, EBS volumes, EBS snapshots, Elastic IPs, Security Groups (non-default), Key Pairs |
| VPC | Non-default VPCs and their subnets/route tables/IGWs/NAT gateways |
| S3 | Buckets (including versioned objects and delete markers) |
| RDS | DB instances, DB clusters, manual snapshots |
| Lambda | Functions |
| ELB/ELBv2 | Classic, Application, and Network Load Balancers |
| DynamoDB | Tables |
| ECS | Clusters, services, task definitions (deregistered) |
| CloudFormation | Stacks (deleted, which cascades to their managed resources) |

Anything not listed above is **not touched**. See
[Extending it](#extending-it) to add more.

## Installation

```bash
git clone https://github.com/<you>/cloudburst.git
cd cloudburst
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Requires Python 3.9+ and valid AWS credentials available via the normal
boto3 credential chain (environment variables, `~/.aws/credentials`
profile, SSO, or an instance/role profile).

## Required IAM permissions

The tool needs read (`Describe*`/`List*`/`Get*`) and delete
(`Delete*`/`Terminate*`/`Deregister*`) permissions for every service you
target. The AWS managed policy `PowerUserAccess` covers all of the above.
For tighter scoping, see `docs/iam-policy.json` for a minimal per-service
policy you can attach to a dedicated "cloudburst" IAM role — using a
short-lived assumed role rather than long-lived credentials is strongly
recommended.

## Usage

```
python -m cloudburst.cli \
  --profile <aws-profile> \
  (--region us-east-1 [--region us-west-2 ...] | --all-regions) \
  --services <svc1,svc2,...|all> \
  [--exclude tag:key=value] \
  [--yes]
```

| Flag | Description |
|---|---|
| `--profile` | AWS named profile to use (falls back to default credential chain if omitted) |
| `--region` | Region to target; repeatable |
| `--all-regions` | Target every enabled region on the account |
| `--services` | Comma-separated list from the support table above, or `all` |
| `--exclude` | Repeatable filter, e.g. `--exclude tag:Environment=prod` or `--exclude id:i-0123456789abcdef0` |
| `--yes` | Actually delete. Omit this to run a dry-run. |
| `--log-dir` | Where to write the JSON audit log (default `./cloudburst-logs`) |

## Examples

Dry run, single region, everything:

```bash
python -m cloudburst.cli --profile sandbox --region us-east-1 --services all
```

Actually delete EC2 and RDS resources across all regions, excluding
anything tagged `keep=true`:

```bash
python -m cloudburst.cli --profile sandbox --all-regions \
  --services ec2,rds --exclude tag:keep=true --yes
```

## Excluding resources

Tag anything you want preserved with `cloudburst-exclude=true` before running,
or pass ad-hoc filters at the command line:

```bash
--exclude tag:Team=platform
--exclude id:vpc-0abc123
--exclude name:^prod-.*
```

## How it works

`cloudburst/cli.py` parses arguments, resolves the region list, and for each
requested service imports its module from `cloudburst/services/`. Each module
implements a common two-step interface (`cloudburst/services/base.py`):

1. `list_resources(session, region)` — returns every matching resource,
   annotated with tags/name/id.
2. `delete_resource(session, region, resource, dry_run)` — deletes one
   resource, or no-ops and logs if `dry_run=True`.

The orchestrator in `cli.py` runs services in a fixed order so that
resources with dependents (e.g. VPCs) are attempted after resources that
depend on them (e.g. EC2 instances, NAT gateways), retrying failed
deletes a few times before giving up, since AWS deletion order
constraints are common (e.g. you can't delete a security group still
attached to a running instance).

## Extending it

To add a new service:

1. Create `cloudburst/services/<service>.py` implementing `list_resources` and
   `delete_resource` per `base.py`.
2. Register it in `SERVICE_REGISTRY` in `cloudburst/config.py`.
3. Add it to the table in this README.

## Limitations

- Not exhaustive — IAM users/roles, Route53 zones, ACM certs, KMS keys,
  CloudWatch log groups, and many other services are intentionally
  **not** included by default because deleting them is often higher-risk
  or has account-wide side effects. Add modules for these deliberately
  and with extra care if you need them.
- Cross-account resources, resources with deletion protection enabled,
  and resources requiring MFA-delete (e.g. versioned+MFA S3 buckets)
  will fail to delete and are reported, not force-overridden.
- This tool does not disable AWS Organizations, close the account, or
  touch billing/Support plans.

## License

MIT — see `LICENSE`. Use at your own risk; the authors are not liable
for accidental deletion of anything, anywhere, ever. Test in a
throwaway account first.
