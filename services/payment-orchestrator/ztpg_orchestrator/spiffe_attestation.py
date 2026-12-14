"""Fail-closed SPIFFE/SPIRE workload identity attestation at process boot."""

from typing import Optional
from spiffe.workloadapi.workload_api_client import WorkloadApiClient


class WorkloadIdentityAttestor:
    """Acquires and exposes the orchestrator's X.509 SVID from the local SPIRE agent."""

    _attested_spiffe_id: Optional[str] = None

    @classmethod
    def attest_at_startup(cls) -> str:
        with WorkloadApiClient() as workload_api:
            x509_svid = workload_api.fetch_x509_svid(timeout=10)
        cls._attested_spiffe_id = str(x509_svid.spiffe_id)
        return cls._attested_spiffe_id

    @classmethod
    def active_spiffe_id(cls) -> Optional[str]:
        return cls._attested_spiffe_id
