"""Typed Pydantic and LangGraph state contracts for invoice-to-settlement workflows."""

from typing import Dict, List, Literal, Optional, TypedDict
from pydantic import BaseModel, Field


class ParsedInvoiceFields(BaseModel):
    """Schema-enforced output produced by the Intake Extraction stage."""

    payee_name: Optional[str] = Field(default=None, description="Merchant or vendor legal name")
    invoice_date: Optional[str] = Field(default=None, description="Document issue date string")
    payee_address: Optional[str] = Field(default=None, description="Physical or billing address")
    gross_amount: Optional[float] = Field(default=None, description="Numeric total without currency sign")
    extraction_confidence: float = Field(ge=0.0, le=1.0)


class FraudRiskAssessment(BaseModel):
    """Schema-enforced output produced by the Fraud & Anomaly Scoring stage."""

    severity_band: Literal["low", "medium", "high"]
    anomaly_score: float = Field(ge=0.0, le=1.0)
    rationale_points: List[str]
    assessment_confidence: float = Field(ge=0.0, le=1.0)
    is_new_payee: bool


class AuthorizationRecommendation(BaseModel):
    """Schema-enforced output produced by the Disbursement Approval stage."""

    verdict: Literal["auto_approve", "escalate_to_human", "reject"]
    justification: str
    decision_confidence: float = Field(ge=0.0, le=1.0)


class AdversarialCriticVerdict(BaseModel):
    """Cross-provider secondary verification prior to disbursement authorization."""

    concurs: bool
    flagged_issues: List[str]
    review_confidence: float = Field(ge=0.0, le=1.0)


class DisbursementOutcome(BaseModel):
    """Terminal result of treasury settlement or hold."""

    settlement_status: Literal["settled", "held", "blocked"]
    journal_entry_id: Optional[int] = None
    blocking_reason: Optional[str] = None


class PaymentWorkflowState(TypedDict, total=False):
    """Mutable checkpointed state propagated across LangGraph stages."""

    document_id: str
    artifact_path: str
    raw_ocr_text: str
    ingestion_channel: str
    extracted_fields: Dict
    fraud_assessment: Dict
    approval_record: Dict
    critic_record: Dict
    disbursement_record: Dict
    lifecycle_phase: str
    evidence_log: List[Dict]
    requires_operator_signoff: bool
    operator_verdict: Optional[str]
