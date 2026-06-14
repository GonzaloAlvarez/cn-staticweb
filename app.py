#!/usr/bin/env python3
import os

import aws_cdk as cdk

from cn_staticweb.cert_stack import CertStack
from cn_staticweb.static_web_stack import StaticWebStack


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _build_zone_map(custom_domains: list[str], profile: str | None) -> dict[str, str]:
    import boto3

    session = boto3.Session(profile_name=profile) if profile else boto3.Session()
    client = session.client("route53")

    apexes: dict[str, str] = {}
    paginator = client.get_paginator("list_hosted_zones")
    for page in paginator.paginate():
        for zone in page["HostedZones"]:
            if zone["Config"].get("PrivateZone"):
                continue
            apex = zone["Name"].rstrip(".")
            zone_id = zone["Id"].split("/")[-1]
            apexes[apex] = zone_id

    needed: dict[str, str] = {}
    for fqdn in custom_domains:
        match = None
        for apex in apexes:
            if fqdn == apex or fqdn.endswith("." + apex):
                if match is None or len(apex) > len(match):
                    match = apex
        if match is None:
            raise ValueError(
                f"No Route53 hosted zone in this account matches FQDN '{fqdn}'. "
                f"Available zones: {sorted(apexes)}"
            )
        needed[match] = apexes[match]
    return needed


account_id = os.environ.get("AWS_ACCOUNT_ID")
if not account_id:
    raise ValueError("AWS_ACCOUNT_ID environment variable is required")

stack_name = os.environ.get("STACK_NAME")
if not stack_name:
    raise ValueError("STACK_NAME environment variable is required")

for var in ("SITE_NAME", "SITE_SOURCE", "SITE_BUCKET_HASH"):
    if not os.environ.get(var):
        raise ValueError(f"{var} environment variable is required")

custom_domains = _split_csv(os.environ.get("CUSTOM_DOMAINS", ""))

app = cdk.App()

if custom_domains:
    if not stack_name.endswith("StaticWebStack"):
        raise ValueError(f"STACK_NAME '{stack_name}' must end with 'StaticWebStack'")
    stack_prefix = stack_name[: -len("StaticWebStack")]
    cert_stack_name = f"{stack_prefix}CertStack"

    zone_map = _build_zone_map(custom_domains, os.environ.get("AWS_PROFILE"))

    cert_stack = CertStack(
        app,
        cert_stack_name,
        custom_domains=custom_domains,
        zone_map=zone_map,
        env=cdk.Environment(account=account_id, region="us-east-1"),
    )

    StaticWebStack(
        app,
        stack_name,
        custom_domains=custom_domains,
        certificate=cert_stack.certificate,
        zone_map=zone_map,
        env=cdk.Environment(account=account_id, region="us-east-2"),
    )
else:
    StaticWebStack(
        app,
        stack_name,
        env=cdk.Environment(account=account_id, region="us-east-2"),
    )

app.synth()
