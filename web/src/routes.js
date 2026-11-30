// One page per stage of a tender. `role` is who decides here; a future sign-in guard only needs this table.
export const TENDER_PAGES = [
  { path: "qualification", label: "Qualification", role: "bid_director" },
  { path: "compliance", label: "Compliance review", role: "export_control_officer" },
  { path: "licensing", label: "Licence plan", role: "export_control_officer" },
  { path: "proposal", label: "Proposal", role: "bid_director" },
  { path: "approval", label: "Approval", role: "bid_director" },
  { path: "pack", label: "Proof pack", role: "any" }
];

export const tenderPath = (id, page = "") => `/tender/${id}${page ? `/${page}` : ""}`;
