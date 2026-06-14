from aws_cdk import (
    Stack,
    aws_certificatemanager as acm,
    aws_route53 as route53,
)
from constructs import Construct


class CertStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        custom_domains: list[str],
        zone_map: dict[str, str],
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, cross_region_references=True, **kwargs)

        if not custom_domains:
            raise ValueError("CertStack requires at least one custom domain")

        zones = {
            apex: route53.HostedZone.from_hosted_zone_attributes(
                self,
                f"Zone-{apex.replace('.', '-')}",
                zone_name=apex,
                hosted_zone_id=zone_id,
            )
            for apex, zone_id in zone_map.items()
        }

        validation_zones: dict[str, route53.IHostedZone] = {}
        for fqdn in custom_domains:
            apex = self._match_apex(fqdn, zone_map.keys())
            if apex is None:
                raise ValueError(f"No hosted zone in zone_map matches FQDN '{fqdn}'")
            validation_zones[fqdn] = zones[apex]

        self.certificate = acm.Certificate(
            self,
            "SiteCertificate",
            domain_name=custom_domains[0],
            subject_alternative_names=custom_domains[1:],
            validation=acm.CertificateValidation.from_dns_multi_zone(validation_zones),
        )

    @staticmethod
    def _match_apex(fqdn: str, apexes) -> str | None:
        best = None
        for apex in apexes:
            if fqdn == apex or fqdn.endswith("." + apex):
                if best is None or len(apex) > len(best):
                    best = apex
        return best
