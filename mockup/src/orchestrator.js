import {
  ExportClassificationAgent,
  LicencePlanningAgent,
  ProposalComplianceAgent,
  SupplierScreeningAgent,
  TenderScreeningAgent
} from "./agents.js";

export class BidComplianceOrchestrator {
  constructor() {
    this.approvals = new Set();
    this.results = [];
    this.input = null;
  }

  start(input) {
    this.input = input;
    this.approvals.clear();

    const tenderResult = new TenderScreeningAgent().run(input);
    const classificationResult = new ExportClassificationAgent().run(input);
    const supplierResult = new SupplierScreeningAgent().run(input);

    this.results = [tenderResult, classificationResult, supplierResult];
    return this.snapshot();
  }

  approve(gateId) {
    this.approvals.add(gateId);
    return this.continue();
  }

  continue() {
    const classificationApproved = this.approvals.has("export-officer");
    const licenceResult = new LicencePlanningAgent().run({
      ...this.input,
      classificationApproved
    });

    const supplierNeedsRelease = this.results[2]?.gate?.id === "supplier-release";
    const supplierReleased = !supplierNeedsRelease || this.approvals.has("supplier-release");
    const normalizedSupplierResult =
      supplierNeedsRelease && supplierReleased
        ? {
            ...this.results[2],
            status: "complete",
            summary: `${this.results[2].summary} Human release recorded.`
          }
        : this.results[2];

    const priorResults = [this.results[0], this.results[1], normalizedSupplierResult, licenceResult];
    const proposalResult = new ProposalComplianceAgent().run({
      ...this.input,
      priorResults,
      mandatoryGatesApproved: classificationApproved && supplierReleased
    });

    this.results = [...priorResults, proposalResult];
    return this.snapshot();
  }

  getGates() {
    const gates = [];
    for (const item of this.results) {
      if (item.gate && !gates.some((gate) => gate.id === item.gate.id)) {
        gates.push({ ...item.gate, approved: this.approvals.has(item.gate.id) });
      }
    }
    return gates;
  }

  getPack() {
    const allOperationalStepsComplete = this.results.slice(0, 4).every((item) => item.status === "complete");
    const bidDirectorApproved = this.approvals.has("bid-director");
    const risk = allOperationalStepsComplete ? (bidDirectorApproved ? "low" : "medium") : "high";

    return {
      generatedAt: new Date().toISOString(),
      tender: this.input.tender.title,
      component: this.input.component.name,
      supplier: this.input.supplier.name,
      submissionStatus: bidDirectorApproved ? "approved for submission" : "draft only",
      risk,
      approvals: [...this.approvals],
      auditTrail: this.results,
      controls: [
        "Agents process unclassified metadata only",
        "Export-control decisions require officer approval",
        "Final submission requires bid-director approval",
        "Every decision is timestamped"
      ]
    };
  }

  snapshot() {
    return {
      results: this.results,
      gates: this.getGates(),
      pack: this.getPack()
    };
  }
}
