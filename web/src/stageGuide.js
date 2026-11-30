import { TENDER_PAGES, tenderPath } from "./routes.js";

export const STAGE_GUIDE = [
  {
    id: "intake", label: "Intake",
    action: "Add a tender or confirm a reviewed notice. Use the screening recommendation as advice, then choose Qualify or Withdraw.",
    gate: "Qualify with a written reason to move the tender forward."
  },
  {
    id: "qualification", label: "Fit & eligibility",
    action: "Review the tender’s fit and make a bid / no-bid decision.",
    gate: "The bid director approves Bid / no-bid, then chooses Advance."
  },
  {
    id: "compliance", label: "Compliance review",
    action: "Review the applicable compliance checks and resolve missing information.",
    gate: "The responsible reviewers approve all applicable decisions, then choose Advance."
  },
  {
    id: "licensing", label: "Licence plan",
    action: "Review the proposed licence route and check the timeline against first delivery.",
    gate: "The export control officer approves the route and plan, then chooses Advance."
  },
  {
    id: "proposal", label: "Proposal",
    action: "Check that the response covers the buyer’s requirements and includes any required licence conditions.",
    gate: "The bid director approves the proposal checks, then chooses Advance."
  },
  {
    id: "approval", label: "Approval",
    action: "Review the final submission decision.",
    gate: "The bid director approves Submission approval, then chooses Mark submitted. This records the status; it does not send the bid."
  },
  {
    id: "submitted", label: "Submitted",
    action: "Open the tender overview to review the record.",
    gate: "Final stage. No further workflow action is pending."
  }
].map((guide, index) => ({ ...guide, number: index + 1 }));

export const stageGuide = (id) => STAGE_GUIDE.find((guide) => guide.id === id);
export const nextStage = (id) => {
  const current = stageGuide(id);
  return current ? STAGE_GUIDE[current.number] : undefined;
};
export const stagePath = (id) => `/stage/${id}`;
export const tenderWorkPath = (id, stage) =>
  tenderPath(id, stageGuide(stage) && TENDER_PAGES.some((page) => page.path === stage) ? stage : "");
