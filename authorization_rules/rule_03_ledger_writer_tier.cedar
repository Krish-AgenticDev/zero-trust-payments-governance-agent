// Restrict double-entry ledger writes exclusively to write-ledger trust tier workloads.
forbid (
    principal is PaymentsGov::Agent,
    action == PaymentsGov::Action::"PostLedgerJournal",
    resource
)
unless {
    principal.trustTier == "write-ledger"
};

permit (
    principal is PaymentsGov::Agent,
    action == PaymentsGov::Action::"PostLedgerJournal",
    resource
)
when {
    principal.trustTier == "write-ledger"
};
