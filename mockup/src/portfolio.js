import {
  competitorCatalogue,
  components,
  historicalProjects,
  stages,
  suppliers
} from "./data.js";

const autonomousCandidates = [
  {
    title: "European Counter-UAS Sensor Network",
    framework: "EU EDIP",
    region: "EU",
    publishedDate: "2026-10-06",
    deadline: "2028-03-31",
    valueSek: 1_650_000_000,
    componentKey: "sensor-suite",
    supplierKey: "nordic-cleared",
    discoveredBy: "EU TED monitor"
  },
  {
    title: "Nordic Resilient Tactical Communications",
    framework: "NATO",
    region: "Nordics",
    publishedDate: "2026-10-06",
    deadline: "2028-01-15",
    valueSek: 980_000_000,
    componentKey: "secure-radio",
    supplierKey: "ownership-review",
    discoveredBy: "NATO portal monitor"
  }
];

function copyTender(tender) {
  return {
    ...tender,
    history: (tender.history ?? []).map((item) => ({ ...item }))
  };
}

export function calculateFitScore(tender) {
  const frameworkScore = tender.framework.includes("EU") || tender.framework.includes("NATO") ? 25 : 18;
  const regionScore = ["EU", "NATO", "Sweden", "Nordics"].includes(tender.region) ? 20 : 14;
  const valueScore = tender.valueSek >= 1_000_000_000 ? 20 : 14;
  const days = Math.ceil((new Date(tender.deadline) - new Date("2026-10-06")) / 86_400_000);
  const timingScore = days >= 240 ? 25 : days >= 150 ? 18 : 9;
  return Math.min(96, frameworkScore + regionScore + valueScore + timingScore + 8);
}

function addMonths(dateValue, months) {
  const date = new Date(`${dateValue}T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + months);
  return date.toISOString().slice(0, 10);
}

function deriveTimeline(tender) {
  const component = components[tender.componentKey];
  const deliveryStartDate =
    tender.deliveryStartDate ?? addMonths(tender.deadline, component.leadDays >= 120 ? 14 : 10);
  const projectDurationMonths =
    tender.projectDurationMonths ??
    (tender.framework.includes("NATO") ? 48 : tender.valueSek >= 1_500_000_000 ? 60 : 36);

  return {
    publishedDate: tender.publishedDate ?? addMonths(tender.deadline, -12),
    bidDeliveryDate: tender.deadline,
    deliveryStartDate,
    deliveryStartConfidence: tender.deliveryStartDate ? tender.scheduleSource ?? "Tender notice" : "Indicative",
    projectDurationMonths,
    projectEndDate: addMonths(deliveryStartDate, projectDurationMonths),
    durationConfidence: tender.projectDurationMonths ? tender.scheduleSource ?? "Tender notice" : "Indicative"
  };
}

function competitiveLandscape(tender) {
  const candidates = competitorCatalogue
    .map((competitor) => {
      let likelihood = 0;
      if (competitor.domains.includes(tender.componentKey)) likelihood += 3;
      if (competitor.regions.some((region) => tender.region.includes(region) || tender.framework.includes(region))) {
        likelihood += 2;
      }
      return { ...competitor, likelihood };
    })
    .filter((competitor) => competitor.likelihood >= 3)
    .sort((left, right) => right.likelihood - left.likelihood)
    .slice(0, 4)
    .map((competitor) => ({
      ...competitor,
      rationale: `${competitor.domains.includes(tender.componentKey) ? "Relevant product capability" : "Adjacent capability"} and ${competitor.likelihood >= 5 ? "strong" : "possible"} access to the ${tender.framework} market.`
    }));

  return {
    assumption: "Potential competitors inferred from public market positioning; none are confirmed bidders.",
    ourPosition: {
      strengths: [
        "Swedish and Nordic sovereign-defence credibility",
        `Relevant ${components[tender.componentKey].name} capability and systems-integration experience`,
        "Operating footprint across Sweden, Finland, Germany, Poland, and the Baltic states"
      ],
      watchouts: [
        "Scale advantages of larger multinational primes",
        "Local industrial-participation and partner commitments",
        "Licence timing and origin evidence can erode schedule advantage"
      ]
    },
    candidates
  };
}

function applicableRegulations(tender, component) {
  const regulations = [
    {
      name: "EU Dual-Use Regulation 2021/821",
      reason: component.classification,
      area: "Export control"
    },
    {
      name: "Swedish national export-control rules",
      reason: "National determination, licence, and recordkeeping may apply.",
      area: "Export control"
    },
    {
      name: "NIS2",
      reason: "Essential-entity security and supply-chain obligations.",
      area: "Cyber and resilience"
    },
    {
      name: "GDPR",
      reason: "Personnel clearance and supplier due-diligence data must be controlled.",
      area: "Data protection"
    }
  ];

  if (tender.framework.includes("EU")) {
    regulations.unshift({
      name: "EU Defence Procurement Directive 2009/81/EC",
      reason: "Defence procurement, security-of-supply, and subcontracting obligations.",
      area: "Procurement"
    });
  }

  if (tender.framework.includes("EDIP")) {
    regulations.push({
      name: "European Defence Industry Programme (EDIP)",
      reason: "EU-origin, industrial participation, and security-of-supply evidence.",
      area: "Industrial policy"
    });
  }

  if (tender.framework.includes("NATO")) {
    regulations.unshift({
      name: "NATO procurement and security requirements",
      reason: "Supplier eligibility, security assurance, and member-state origin evidence.",
      area: "Procurement"
    });
  }

  return regulations;
}

function fitRationale(tender) {
  const positives = [];
  const concerns = [];
  if (tender.framework.includes("EU") || tender.framework.includes("NATO")) {
    positives.push("Aligned to core EU/NATO defence markets");
  }
  if (tender.valueSek >= 1_000_000_000) positives.push("Strategic contract value");
  if (["EU", "NATO", "Sweden", "Nordics"].includes(tender.region)) {
    positives.push("Strong regional operating footprint");
  } else {
    concerns.push("Local delivery and regulatory capacity needs confirmation");
  }
  if (calculateFitScore(tender) < 80) concerns.push("Timing or market alignment reduces fit");
  return { positives, concerns };
}

function matchHistoricalProjects(tender) {
  return historicalProjects
    .map((project) => {
      let relevance = 0;
      if (project.componentKey === tender.componentKey) relevance += 3;
      if (project.framework === tender.framework) relevance += 2;
      if (project.region === tender.region) relevance += 1;
      return { ...project, relevance };
    })
    .filter((project) => project.relevance > 0)
    .sort((left, right) => right.relevance - left.relevance)
    .slice(0, 3);
}

function deriveRisks(tender, component, supplier, precedents) {
  const risks = [];
  const delayedMatches = precedents.filter((project) => project.delayWeeks > 0);
  const lostMatches = precedents.filter((project) => project.outcome === "Lost");

  if (delayedMatches.length) {
    const maxDelay = Math.max(...delayedMatches.map((project) => project.delayWeeks));
    const penalties = delayedMatches.reduce((sum, project) => sum + project.penaltySek, 0);
    risks.push({
      level: "high",
      area: "Schedule",
      title: "Licence timing can hit the delivery critical path",
      evidence: `${delayedMatches.length} similar project(s) were delayed up to ${maxDelay} weeks with SEK ${Math.round(penalties / 1_000_000)}m in penalties.`,
      mitigation: `Start the ${component.licence} route at least ${component.leadDays + 30} days before the delivery dependency.`
    });
  }

  if (supplier.status !== "clear" || lostMatches.some((project) => project.cause.toLowerCase().includes("supplier"))) {
    risks.push({
      level: supplier.status === "hold" ? "high" : "medium",
      area: "Supplier",
      title: "Supplier ownership or origin evidence may block qualification",
      evidence: supplier.finding,
      mitigation: "Use a pre-cleared EU/NATO supplier or complete beneficial-ownership evidence before the gate."
    });
  }

  if (lostMatches.some((project) => project.cause.toLowerCase().includes("security-of-supply"))) {
    risks.push({
      level: "medium",
      area: "Bid compliance",
      title: "Security-of-supply evidence is a disqualification risk",
      evidence: "A comparable tender was lost after an incomplete security-of-supply commitment.",
      mitigation: "Assign evidence owners during qualification and complete the matrix before proposal drafting."
    });
  }

  if (!risks.length) {
    risks.push({
      level: "low",
      area: "Delivery",
      title: "No material precedent risk identified",
      evidence: "Closest matched project completed without delay or penalty.",
      mitigation: "Retain the early classification and supplier-screening controls."
    });
  }

  return risks;
}

function suggestedSupplierOrigins(tender, component) {
  const origins = tender.framework.includes("NATO")
    ? ["Sweden", "Finland", "Germany", "Poland", "Other NATO member state"]
    : ["Sweden", "Finland", "Germany", "Poland", "Other EU/EEA member state"];
  return {
    preferred: origins,
    rationale: `Prioritise ${tender.framework.includes("NATO") ? "NATO-member" : "EU/EEA"} origin for ${component.name} to reduce origin, security-of-supply, and licensing friction.`,
    avoid: ["Unverified beneficial ownership", "Restricted or opaque third-country origin"]
  };
}

export function buildDecisionBrief(tender) {
  const component = components[tender.componentKey];
  const supplier = suppliers[tender.supplierKey];
  const precedents = matchHistoricalProjects(tender);
  const effectiveFitScore = tender.fitScore ?? calculateFitScore(tender);

  return {
    regulations: applicableRegulations(tender, component),
    fit: {
      score: effectiveFitScore,
      ...fitRationale(tender)
    },
    risks: deriveRisks(tender, component, supplier, precedents),
    precedents,
    supplierOrigins: suggestedSupplierOrigins(tender, component),
    licence: {
      route: component.licence,
      classification: component.classification,
      leadDays: component.leadDays,
      submitBy: new Date(
        new Date(tender.deadline).getTime() - (component.leadDays + 30) * 86_400_000
      )
        .toISOString()
        .slice(0, 10),
      evidence: component.evidence
    },
    timeline: deriveTimeline(tender),
    competition: competitiveLandscape(tender),
    lastUpdate: {
      at: tender.lastUpdatedAt ?? "2026-10-06T12:00:00+02:00",
      by: tender.lastUpdatedBy ?? tender.discoveredBy,
      type: tender.lastUpdatedType ?? (tender.source === "Autonomous" ? "Agent" : "Person"),
      area: tender.updateArea ?? "Tender intake",
      message: tender.updated
    }
  };
}

export class TenderPortfolio {
  constructor(seed) {
    this.tenders = seed.map(copyTender);
    this.sequence = 1;
  }

  all() {
    return this.tenders.map(copyTender);
  }

  find(id) {
    const tender = this.tenders.find((item) => item.id === id);
    return tender ? copyTender(tender) : null;
  }

  addManual(input) {
    return this.add({
      ...input,
      source: "Manual",
      discoveredBy: "Portal user"
    });
  }

  ingestAutonomous() {
    const candidate = autonomousCandidates[(this.sequence - 1) % autonomousCandidates.length];
    return this.add({
      ...candidate,
      source: "Autonomous"
    });
  }

  add(input) {
    const id = `NEW-${String(this.sequence++).padStart(3, "0")}`;
    const tender = {
      ...input,
      id,
      stage: "intake",
      fitScore: null,
      publishedDate: input.publishedDate ?? new Date().toISOString().slice(0, 10),
      updated: input.source === "Autonomous" ? "Agent discovered a new tender" : "Manual upload received",
      lastUpdatedAt: new Date().toISOString(),
      lastUpdatedBy: input.source === "Autonomous" ? "Ingestion Agent" : "Portal user",
      lastUpdatedType: input.source === "Autonomous" ? "Agent" : "Person",
      updateArea: "Tender intake",
      history: [
        {
          stage: "intake",
          actor: input.source === "Autonomous" ? "Ingestion Agent" : "Portal user",
          message: input.source === "Autonomous" ? "Tender metadata ingested" : "Tender uploaded manually"
        }
      ]
    };
    this.tenders.unshift(tender);
    return copyTender(tender);
  }

  runNext(id) {
    const tender = this.tenders.find((item) => item.id === id);
    if (!tender) throw new Error(`Unknown tender: ${id}`);

    const currentIndex = stages.findIndex((stage) => stage.id === tender.stage);
    if (currentIndex < 0 || currentIndex === stages.length - 1) return copyTender(tender);

    const transition = this.transitionFor(tender);
    tender.stage = stages[currentIndex + 1].id;
    tender.updated = transition.message;
    tender.lastUpdatedAt = new Date().toISOString();
    tender.lastUpdatedBy = transition.actor;
    tender.lastUpdatedType = transition.actor.includes("Agent") ? "Agent" : "Person";
    tender.updateArea = transition.area;
    tender.history = [
      ...(tender.history ?? []),
      {
        stage: tender.stage,
        actor: transition.actor,
        message: transition.message,
        area: transition.area,
        at: tender.lastUpdatedAt
      }
    ];

    if (transition.fitScore) tender.fitScore = transition.fitScore;
    if (transition.flags) tender.flags = transition.flags;
    if (transition.licencePlan) tender.licencePlan = transition.licencePlan;
    return copyTender(tender);
  }

  transitionFor(tender) {
    switch (tender.stage) {
      case "intake":
        return {
          actor: "Tender Screening Agent",
          message: "Fit and eligibility score completed",
          area: "Fit and eligibility",
          fitScore: calculateFitScore(tender)
        };
      case "qualification":
        return {
          actor: "Tender Screening Agent",
          message: "Qualified for compliance review",
          area: "Fit and eligibility"
        };
      case "compliance": {
        const flags = tender.supplierKey === "nordic-cleared" ? 1 : 3;
        return {
          actor: "Export + Supplier Agents",
          message: `${flags} compliance item${flags === 1 ? "" : "s"} routed to officer review`,
          area: "Export control and supplier assurance",
          flags
        };
      }
      case "licensing":
        return {
          actor: "Licence Planning Agent",
          message: "Licence timeline added to delivery plan",
          area: "Licensing",
          licencePlan: "Application submission date and 30-day contingency reserved"
        };
      case "proposal":
        return {
          actor: "Proposal Compliance Agent",
          message: "Compliance matrix and evidence pack completed",
          area: "Proposal compliance"
        };
      case "approval":
        return {
          actor: "Bid Director",
          message: "Submission approved and audit record sealed",
          area: "Bid approval"
        };
      default:
        return { actor: "Bid team", message: "Stage completed", area: "Bid operations" };
    }
  }
}
