import os

from aws_cdk import (
    CfnOutput,
    RemovalPolicy,
    Stack,
    aws_certificatemanager as acm,
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    aws_route53 as route53,
    aws_route53_targets as route53_targets,
    aws_s3 as s3,
    aws_s3_deployment as s3_deployment,
)
from constructs import Construct


class StaticWebStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        custom_domains: list[str] | None = None,
        certificate: acm.ICertificate | None = None,
        zone_map: dict[str, str] | None = None,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, cross_region_references=True, **kwargs)

        site_name = os.environ["SITE_NAME"]
        site_source = os.environ["SITE_SOURCE"]
        bucket_hash = os.environ["SITE_BUCKET_HASH"]

        custom_domains = custom_domains or []
        zone_map = zone_map or {}

        if custom_domains and certificate is None:
            raise ValueError("custom_domains requires a certificate")

        bucket = s3.Bucket(
            self,
            "SiteBucket",
            bucket_name=f"{site_name}-{bucket_hash}",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
        )

        distribution_kwargs: dict = {
            "default_root_object": "index.html",
            "default_behavior": cloudfront.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(bucket),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                allowed_methods=cloudfront.AllowedMethods.ALLOW_GET_HEAD,
            ),
        }
        if custom_domains:
            distribution_kwargs["domain_names"] = custom_domains
            distribution_kwargs["certificate"] = certificate

        distribution = cloudfront.Distribution(self, "SiteDistribution", **distribution_kwargs)

        s3_deployment.BucketDeployment(
            self,
            "SiteDeployment",
            sources=[s3_deployment.Source.asset(site_source)],
            destination_bucket=bucket,
            distribution=distribution,
            distribution_paths=["/*"],
        )

        for fqdn in custom_domains:
            apex = self._match_apex(fqdn, zone_map.keys())
            if apex is None:
                raise ValueError(f"No hosted zone in zone_map matches FQDN '{fqdn}'")
            zone = route53.HostedZone.from_hosted_zone_attributes(
                self,
                f"Zone-{fqdn.replace('.', '-')}",
                zone_name=apex,
                hosted_zone_id=zone_map[apex],
            )
            record_name = "" if fqdn == apex else fqdn[: -(len(apex) + 1)]
            target = route53.RecordTarget.from_alias(route53_targets.CloudFrontTarget(distribution))
            route53.ARecord(
                self,
                f"A-{fqdn.replace('.', '-')}",
                zone=zone,
                record_name=record_name or None,
                target=target,
            )
            route53.AaaaRecord(
                self,
                f"AAAA-{fqdn.replace('.', '-')}",
                zone=zone,
                record_name=record_name or None,
                target=target,
            )

        CfnOutput(self, "Url", value=f"https://{distribution.distribution_domain_name}")
        CfnOutput(self, "BucketName", value=bucket.bucket_name)
        CfnOutput(self, "DistributionId", value=distribution.distribution_id)
        if custom_domains:
            CfnOutput(self, "PrimaryUrl", value=f"https://{custom_domains[0]}")

    @staticmethod
    def _match_apex(fqdn: str, apexes) -> str | None:
        best = None
        for apex in apexes:
            if fqdn == apex or fqdn.endswith("." + apex):
                if best is None or len(apex) > len(best):
                    best = apex
        return best
