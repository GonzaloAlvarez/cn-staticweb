# cn-staticweb

AWS CDK app that publishes a local folder as an HTTPS static website. Each invocation creates an S3 bucket (private), a CloudFront distribution with Origin Access Control, and uploads the folder contents. The CloudFront URL is printed at the end.

Multi-site: each source folder becomes its own CloudFormation stack, so multiple sites coexist independently.

## Usage

```
./deploy  <aws-profile> <source-folder>
./destroy <aws-profile> <source-folder>
```

Example:

```
./deploy wanfe ../web-jorge
./destroy wanfe ../web-jorge
```

The first deploy prints a `Site URL: https://dXXXXXXXX.cloudfront.net`. Re-deploys are idempotent (same bucket name, contents replaced, CloudFront invalidated).

## How it works

- **Stack name** is derived from the folder basename: `web-jorge` → `WebJorgeStaticWebStack`. Names must start with a lowercase letter and use `[a-z0-9-]` only.
- **Bucket name** is `<site>-<6-char-hex>`. The hash is generated on first deploy and stored in `state/<site>.json` (committed). Same folder → same bucket forever, unless you delete the state file.
- **Cache policy** is `CACHING_DISABLED` so edits show up immediately. CloudFront still invalidates `/*` on every re-deploy.
- **Region**: `us-east-2` (CloudFront itself is global). When custom domains are configured, a second stack ships the ACM cert in `us-east-1` (CloudFront requirement).

## Custom domains

Drop a `.env.<site>` file beside the script (e.g. `.env.web-jorge`) with:

```
CUSTOM_DOMAINS=jorgeminguez.es,www.jorgeminguez.es,jorgeminguez.com,www.jorgeminguez.com
USE_CLOUDFRONT_DOMAIN=true
```

- `CUSTOM_DOMAINS` — comma-separated FQDNs. Each becomes a CloudFront alias, a SAN on a single ACM cert, and an A + AAAA alias record in the matching Route 53 hosted zone. Zones are **auto-discovered** in the deploy account via `route53:ListHostedZones`; longest-suffix wins per FQDN. Missing zone → synth fails with the available-zone list. Unset / empty → falls back to the default `*.cloudfront.net` URL only.
- `USE_CLOUDFRONT_DOMAIN` — print-only flag. The `*.cloudfront.net` URL is reachable regardless of this flag; `true` makes the deploy script print both URLs at the end (useful while DNS propagates), `false` prints only the custom URL.

A deploy with custom domains creates two stacks: `<Prefix>CertStack` in `us-east-1` (ACM cert with DNS validation via `from_dns_multi_zone`) and `<Prefix>StaticWebStack` in `us-east-2` (S3 bucket + CloudFront + Route 53 records). They link via CDK's `cross_region_references`; `cdk deploy` orders them automatically.

The deploy script pre-flight-checks NS resolution on `8.8.8.8` and warns/prompts if any apex zone hasn't propagated yet — relevant for freshly registered domains, where ACM validation can otherwise hang for hours.

`./destroy` tears down the site stack first, then the cert stack, sequentially. The hosted zones themselves are **not** managed by CDK and are preserved.

## First-time setup per AWS account

The deploy script automatically runs `cdk bootstrap aws://<account>/us-east-2` — idempotent, no-op if already done.

## State files (`state/`)

`state/<site>.json` is **load-bearing** and committed:

```json
{"bucket_hash": "a3f9c1"}
```

Deleting a state file forces a new bucket name on the next deploy (useful if you destroyed a stack and S3 still has the old bucket-name reservation).

## Bucket-name eventual-consistency caveat

S3 holds a deleted bucket's name for ~1 hour. If you `./destroy` and immediately `./deploy`, the second may fail with `BucketAlreadyExists`. Either wait, or delete `state/<site>.json` to roll a new hash.

## Requirements

- `asdf` (Node version is read from `.tool-versions`)
- Python 3, `openssl`, AWS CLI v2
- AWS profile with permissions to create S3, CloudFront, IAM, Lambda (for `BucketDeployment`), and CloudFormation stacks
