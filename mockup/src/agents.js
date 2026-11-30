function result(agent, status, summary, details, gate = null) {
  return { agent, status, summary, details, gate, timestamp: new Date().toISOString() };
}

export class TenderScreeningAgent {
  static definition = {
    name: "Tender Screening Agent",
    autonomy: "L4 · autonomous",
    owns: "Tender fit and eligibility only"
  };

  run({ tender, deadline }) {
    const daysAvailable = Math.ceil((new Date(deadline) - new Date()) / 86_400_000);
    const eligible = daysAvailable > 120;
    return result(
      TenderScreeningAgent.definition.name,
      eligible ? "complete" : "blocked",
      eligible ? `${tender.framework} tender is eligible to pursue.` : "Delivery window is too short.",
      {
        score: eligible ? 86 : 42,
        daysAvailable,
        requirements: tender.requirements
      }
    );
  }
}

export class ExportClassificationAgent {
  static definition = {
    name: "Export Classification Agent",
    autonomy: "L2 · recommends",
    owns: "Component classification recommendation only"
  };

  run({ component }) {
    return result(
      ExportClassificationAgent.definition.name,
      "complete",
      `${component.name}: ${component.classification}.`,
      {
        recommendation: component.classification,
        proposedLicence: component.licence,
        evidence: component.evidence
      },
      {
        id: "export-officer",
        role: "Export-Control Officer",
        reason: "Approve classification and licence route"
      }
    );
  }
}

export class SupplierScreeningAgent {
  static definition = {
    name: "Supplier Screening Agent",
    autonomy: "L3 · acts with hold",
    owns: "Sanctions, ownership, and origin screening only"
  };

  run({ supplier }) {
    const isClear = supplier.status === "clear";
    return result(
      SupplierScreeningAgent.definition.name,
      isClear ? "complete" : "blocked",
      supplier.finding,
      {
        supplier: supplier.name,
        country: supplier.country,
        screeningStatus: supplier.status
      },
      isClear
        ? null
        : {
            id: "supplier-release",
            role: "Export-Control Officer",
            reason: "Release or reject supplier hold"
          }
    );
  }
}

export class LicencePlanningAgent {
  static definition = {
    name: "Licence Planning Agent",
    autonomy: "L3 · drafts",
    owns: "Licence timeline and application checklist only"
  };

  run({ component, deadline, classificationApproved }) {
    if (!classificationApproved) {
      return result(
        LicencePlanningAgent.definition.name,
        "blocked",
        "Waiting for export-control classification approval.",
        { leadDays: component.leadDays, deadline }
      );
    }

    const delivery = new Date(deadline);
    const submitBy = new Date(delivery);
    submitBy.setDate(submitBy.getDate() - component.leadDays - 30);

    return result(
      LicencePlanningAgent.definition.name,
      "complete",
      `Submit the ${component.licence} application by ${submitBy.toLocaleDateString("en-GB")}.`,
      {
        licence: component.licence,
        leadDays: component.leadDays,
        submitBy: submitBy.toISOString().slice(0, 10),
        contingencyDays: 30
      }
    );
  }
}

export class ProposalComplianceAgent {
  static definition = {
    name: "Proposal Compliance Agent",
    autonomy: "L3 · drafts",
    owns: "Compliance matrix and proposal evidence pack only"
  };

  run({ tender, priorResults, mandatoryGatesApproved }) {
    const blockedAgents = priorResults.filter((item) => item.status === "blocked");
    const ready = blockedAgents.length === 0 && mandatoryGatesApproved;

    return result(
      ProposalComplianceAgent.definition.name,
      ready ? "complete" : "blocked",
      ready
        ? "Compliance matrix assembled and ready for bid-director approval."
        : "Draft assembled with unresolved decisions clearly marked.",
      {
        matrix: tender.requirements.map((requirement) => ({
          requirement,
          status: ready ? "evidence attached" : "pending gate"
        })),
        unresolvedItems: blockedAgents.map((item) => item.agent)
      },
      {
        id: "bid-director",
        role: "Bid Director",
        reason: "Approve final proposal submission"
      }
    );
  }
}

export const agentDefinitions = [
  TenderScreeningAgent.definition,
  ExportClassificationAgent.definition,
  SupplierScreeningAgent.definition,
  LicencePlanningAgent.definition,
  ProposalComplianceAgent.definition
];
