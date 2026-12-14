// Enforce monetary ceiling: agents cannot auto-approve disbursements exceeding $5,000.
forbid (
    principal is PaymentsGov::Agent,
    action == PaymentsGov::Action::"AuthorizeDisbursement",
    resource is PaymentsGov::Disbursement
)
when {
    resource.amount > 5000
};

permit (
    principal is PaymentsGov::User,
    action == PaymentsGov::Action::"AuthorizeDisbursement",
    resource is PaymentsGov::Disbursement
)
when {
    resource.amount > 5000 &&
    principal.signoffLevel >= 2
};

permit (
    principal is PaymentsGov::Agent,
    action == PaymentsGov::Action::"AuthorizeDisbursement",
    resource is PaymentsGov::Disbursement
)
when {
    resource.amount <= 5000
};
