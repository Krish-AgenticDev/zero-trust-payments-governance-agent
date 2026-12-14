// Any first-time payee requires dual human sign-off regardless of invoice amount.
forbid (
    principal,
    action == PaymentsGov::Action::"AuthorizeDisbursement",
    resource is PaymentsGov::Disbursement
)
when {
    resource.isNewPayee == true &&
    resource.signoffCount < 2
};
