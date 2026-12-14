// Explicit permits for flagging, supporting documentation requests, and payee history updates.
permit (
    principal == PaymentsGov::Agent::"fraud-scoring",
    action == PaymentsGov::Action::"FlagTransaction",
    resource is PaymentsGov::Disbursement
);

permit (
    principal == PaymentsGov::Agent::"disbursement-approval",
    action == PaymentsGov::Action::"FlagTransaction",
    resource is PaymentsGov::Disbursement
);

permit (
    principal == PaymentsGov::Agent::"settlement-executor",
    action == PaymentsGov::Action::"FlagTransaction",
    resource is PaymentsGov::Disbursement
);

permit (
    principal == PaymentsGov::Agent::"intake-extraction",
    action == PaymentsGov::Action::"RequestSupportingDocs",
    resource is PaymentsGov::Disbursement
);

permit (
    principal == PaymentsGov::Agent::"fraud-scoring",
    action == PaymentsGov::Action::"RequestSupportingDocs",
    resource is PaymentsGov::Disbursement
);

permit (
    principal == PaymentsGov::Agent::"disbursement-approval",
    action == PaymentsGov::Action::"RequestSupportingDocs",
    resource is PaymentsGov::Disbursement
);

permit (
    principal == PaymentsGov::Agent::"disbursement-approval",
    action == PaymentsGov::Action::"AppendPayeeHistory",
    resource is PaymentsGov::Disbursement
);
