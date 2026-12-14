// Default-deny explicit tool allowlist per Zero-Trust agent principal.
permit (
    principal == PaymentsGov::Agent::"intake-extraction",
    action == PaymentsGov::Action::"InvokeTool",
    resource
)
when {
    ["request-supporting-docs", "sandbox-ocr"].contains(resource.name)
};

permit (
    principal == PaymentsGov::Agent::"fraud-scoring",
    action == PaymentsGov::Action::"InvokeTool",
    resource
)
when {
    ["flag-transaction", "request-supporting-docs"].contains(resource.name)
};

permit (
    principal == PaymentsGov::Agent::"disbursement-approval",
    action == PaymentsGov::Action::"InvokeTool",
    resource
)
when {
    ["flag-transaction", "request-supporting-docs", "append-payee-history"].contains(resource.name)
};

permit (
    principal == PaymentsGov::Agent::"settlement-executor",
    action == PaymentsGov::Action::"InvokeTool",
    resource
)
when {
    ["post-ledger-journal", "flag-transaction"].contains(resource.name)
};
