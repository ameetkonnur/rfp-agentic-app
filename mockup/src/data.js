export const tenders = {
  "EDIP-ISR-2027": {
    title: "EDIP ISR Framework 2027",
    framework: "EU EDIP",
    region: "EU",
    valueSek: 4_800_000_000,
    requirements: [
      "Security-of-supply commitment",
      "EU origin evidence",
      "Export-control classification",
      "Staff clearance evidence"
    ]
  },
  "NATO-SAFE-2027": {
    title: "NATO SAFE Communications 2027",
    framework: "NATO",
    region: "NATO",
    valueSek: 3_200_000_000,
    requirements: [
      "NATO supplier eligibility",
      "Secure communications assurance",
      "Export-control classification",
      "Staff clearance evidence"
    ]
  },
  "SE-UAS-2028": {
    title: "Swedish UAS Programme 2028",
    framework: "Swedish national",
    region: "Sweden",
    valueSek: 2_100_000_000,
    requirements: [
      "National security-of-supply plan",
      "Dual-use screening",
      "Supplier ownership evidence",
      "Delivery assurance"
    ]
  }
};

export const components = {
  "sensor-suite": {
    name: "EO/IR sensor suite",
    classification: "EU Dual-Use Annex I candidate",
    licence: "EU001 / national review",
    leadDays: 75,
    evidence: ["Technical datasheet", "End-use statement"]
  },
  "secure-radio": {
    name: "Secure tactical radio",
    classification: "Military-list and cryptography review",
    licence: "Individual export licence",
    leadDays: 120,
    evidence: ["Cryptography declaration", "End-user certificate"]
  },
  "uas-controller": {
    name: "Unmanned-system controller",
    classification: "Dual-use navigation/control candidate",
    licence: "National export-control determination",
    leadDays: 90,
    evidence: ["Control specification", "Destination statement"]
  }
};

export const suppliers = {
  "nordic-cleared": {
    name: "Nordic Optics AB",
    country: "Sweden",
    status: "clear",
    finding: "No sanctions, ownership, or origin exceptions found."
  },
  "ownership-review": {
    name: "Baltic Circuits OÜ",
    country: "Estonia",
    status: "review",
    finding: "Beneficial ownership evidence is incomplete; officer release required."
  },
  "restricted-origin": {
    name: "AeroParts Global",
    country: "Third country",
    status: "hold",
    finding: "Origin rule conflicts with the tender's EU security-of-supply requirement."
  }
};

export const stages = [
  {
    id: "intake",
    label: "Intake",
    owner: "Ingestion Agent",
    description: "Monitors EU, NATO, and national portals or accepts a manual upload."
  },
  {
    id: "qualification",
    label: "Fit & eligibility",
    owner: "Tender Screening Agent",
    description: "Scores strategic fit, eligibility, timing, and mandatory requirements."
  },
  {
    id: "compliance",
    label: "Compliance review",
    owner: "Export + Supplier Agents",
    description: "Classifies components and checks sanctions, ownership, and origin."
  },
  {
    id: "licensing",
    label: "Licence plan",
    owner: "Licence Planning Agent",
    description: "Builds licence lead times and evidence into the delivery schedule."
  },
  {
    id: "proposal",
    label: "Proposal",
    owner: "Proposal Compliance Agent",
    description: "Assembles the compliance matrix and security-of-supply evidence."
  },
  {
    id: "approval",
    label: "Approval",
    owner: "Human decision gates",
    description: "Export-Control Officer and Bid Director approve regulated decisions."
  },
  {
    id: "submitted",
    label: "Submitted",
    owner: "Bid team",
    description: "Auditable proposal pack submitted and monitored."
  }
];

export const historicalProjects = [
  {
    id: "HIST-001",
    title: "Nordic ISR Sensor Renewal",
    outcome: "Won",
    framework: "EU EDIP",
    region: "Nordics",
    componentKey: "sensor-suite",
    delayWeeks: 11,
    penaltySek: 45_000_000,
    cause: "National export licence was started after technical design freeze.",
    lesson: "Start classification and licence planning before proposal sign-off."
  },
  {
    id: "HIST-002",
    title: "Alliance Secure Radio Lot 2",
    outcome: "Lost",
    framework: "NATO",
    region: "NATO",
    componentKey: "secure-radio",
    delayWeeks: 0,
    penaltySek: 0,
    cause: "Supplier beneficial-ownership evidence was incomplete at the compliance gate.",
    lesson: "Pre-clear ownership and origin evidence before qualification."
  },
  {
    id: "HIST-003",
    title: "Baltic Tactical Communications",
    outcome: "Won",
    framework: "NATO",
    region: "Baltic states",
    componentKey: "secure-radio",
    delayWeeks: 0,
    penaltySek: 0,
    cause: "No material delivery issue.",
    lesson: "A pre-approved Nordic supplier and early cryptography review protected the schedule."
  },
  {
    id: "HIST-004",
    title: "Central European UAS Controls",
    outcome: "Won",
    framework: "EU/National",
    region: "Poland",
    componentKey: "uas-controller",
    delayWeeks: 6,
    penaltySek: 18_000_000,
    cause: "End-user certificate changes triggered a licence resubmission.",
    lesson: "Lock the end-user and destination statement before filing."
  },
  {
    id: "HIST-005",
    title: "National Border Sensor Programme",
    outcome: "Lost",
    framework: "National",
    region: "Finland",
    componentKey: "sensor-suite",
    delayWeeks: 0,
    penaltySek: 0,
    cause: "Bid was disqualified for an incomplete security-of-supply commitment.",
    lesson: "Treat security-of-supply evidence as a qualification deliverable."
  }
];

export const competitorCatalogue = [
  {
    name: "Thales",
    domains: ["sensor-suite", "secure-radio"],
    regions: ["EU", "NATO", "France", "Nordics"],
    strengths: "Broad defence electronics portfolio, secure communications, and established European delivery footprint."
  },
  {
    name: "Leonardo",
    domains: ["sensor-suite", "uas-controller"],
    regions: ["EU", "NATO", "Italy", "Poland"],
    strengths: "Strong sensors, avionics, and unmanned-system integration capabilities."
  },
  {
    name: "HENSOLDT",
    domains: ["sensor-suite"],
    regions: ["EU", "Germany", "NATO"],
    strengths: "Specialist European sensor, radar, and optronics positioning."
  },
  {
    name: "Rheinmetall",
    domains: ["uas-controller", "secure-radio"],
    regions: ["EU", "Germany", "NATO"],
    strengths: "Large land-systems footprint and strong prime-contractor access."
  },
  {
    name: "Kongsberg",
    domains: ["sensor-suite", "uas-controller", "secure-radio"],
    regions: ["Nordics", "NATO", "EU"],
    strengths: "Nordic sovereign positioning and integrated defence-system capability."
  },
  {
    name: "Rohde & Schwarz",
    domains: ["secure-radio"],
    regions: ["EU", "Germany", "NATO"],
    strengths: "Secure communications, spectrum, and cryptography expertise."
  },
  {
    name: "Airbus Defence and Space",
    domains: ["uas-controller", "sensor-suite"],
    regions: ["EU", "Germany", "NATO"],
    strengths: "Major programme integration, aerospace scale, and multinational delivery capacity."
  }
];

export const portfolioSeed = [
  {
    id: "EDIP-ISR-2027",
    title: "EDIP ISR Framework 2027",
    framework: "EU EDIP",
    region: "EU",
    source: "Autonomous",
    discoveredBy: "EU TED monitor",
    stage: "compliance",
    fitScore: 91,
    publishedDate: "2026-06-15",
    deadline: "2027-09-30",
    deliveryStartDate: "2028-07-01",
    projectDurationMonths: 60,
    scheduleSource: "Tender notice",
    valueSek: 4_800_000_000,
    componentKey: "sensor-suite",
    supplierKey: "nordic-cleared",
    updated: "Export classification started",
    lastUpdatedAt: "2026-10-06T10:42:00+02:00",
    lastUpdatedBy: "Export Classification Agent",
    lastUpdatedType: "Agent",
    updateArea: "Export control"
  },
  {
    id: "NATO-SAFE-2027",
    title: "NATO SAFE Communications 2027",
    framework: "NATO",
    region: "NATO",
    source: "Autonomous",
    discoveredBy: "NATO portal monitor",
    stage: "qualification",
    fitScore: 84,
    publishedDate: "2026-08-04",
    deadline: "2027-08-15",
    deliveryStartDate: "2028-10-01",
    projectDurationMonths: 48,
    scheduleSource: "Indicative",
    valueSek: 3_200_000_000,
    componentKey: "secure-radio",
    supplierKey: "ownership-review",
    updated: "Eligibility evidence under review",
    lastUpdatedAt: "2026-10-06T09:18:00+02:00",
    lastUpdatedBy: "Tender Screening Agent",
    lastUpdatedType: "Agent",
    updateArea: "Fit and eligibility"
  },
  {
    id: "SE-UAS-2028",
    title: "Swedish UAS Programme 2028",
    framework: "Swedish national",
    region: "Sweden",
    source: "Manual",
    discoveredBy: "Business development",
    stage: "licensing",
    fitScore: 88,
    publishedDate: "2026-05-20",
    deadline: "2028-02-28",
    deliveryStartDate: "2029-01-15",
    projectDurationMonths: 72,
    scheduleSource: "Tender notice",
    valueSek: 2_100_000_000,
    componentKey: "uas-controller",
    supplierKey: "nordic-cleared",
    updated: "Licence schedule drafted",
    lastUpdatedAt: "2026-10-05T16:35:00+02:00",
    lastUpdatedBy: "Karin Lindberg",
    lastUpdatedType: "Person",
    updateArea: "Licensing"
  },
  {
    id: "FI-BORDER-2027",
    title: "Finnish Border Surveillance Sensors",
    framework: "National",
    region: "Finland",
    source: "Autonomous",
    discoveredBy: "National portal monitor",
    stage: "intake",
    fitScore: null,
    publishedDate: "2026-10-05",
    deadline: "2027-12-12",
    deliveryStartDate: "2028-09-01",
    projectDurationMonths: 48,
    scheduleSource: "Indicative",
    valueSek: 760_000_000,
    componentKey: "sensor-suite",
    supplierKey: "nordic-cleared",
    updated: "New tender detected",
    lastUpdatedAt: "2026-10-06T11:58:00+02:00",
    lastUpdatedBy: "Ingestion Agent",
    lastUpdatedType: "Agent",
    updateArea: "Tender intake"
  },
  {
    id: "DE-C2-2027",
    title: "German Deployable C2 Upgrade",
    framework: "EU/National",
    region: "Germany",
    source: "Manual",
    discoveredBy: "Account team",
    stage: "proposal",
    fitScore: 79,
    publishedDate: "2026-04-11",
    deadline: "2027-07-20",
    deliveryStartDate: "2028-04-01",
    projectDurationMonths: 54,
    scheduleSource: "Indicative",
    valueSek: 1_350_000_000,
    componentKey: "secure-radio",
    supplierKey: "nordic-cleared",
    updated: "Compliance matrix 82% complete",
    lastUpdatedAt: "2026-10-06T08:47:00+02:00",
    lastUpdatedBy: "Erik Dahl",
    lastUpdatedType: "Person",
    updateArea: "Proposal compliance"
  },
  {
    id: "PL-UAS-2027",
    title: "Polish Tactical UAS Lot 3",
    framework: "EU/National",
    region: "Poland",
    source: "Autonomous",
    discoveredBy: "EU TED monitor",
    stage: "approval",
    fitScore: 87,
    publishedDate: "2026-03-22",
    deadline: "2027-06-30",
    deliveryStartDate: "2028-02-01",
    projectDurationMonths: 60,
    scheduleSource: "Tender notice",
    valueSek: 1_900_000_000,
    componentKey: "uas-controller",
    supplierKey: "ownership-review",
    updated: "Awaiting export-control approval",
    lastUpdatedAt: "2026-10-05T14:22:00+02:00",
    lastUpdatedBy: "Licence Planning Agent",
    lastUpdatedType: "Agent",
    updateArea: "Approval gate"
  },
  {
    id: "BALTIC-COMMS-2028",
    title: "Baltic Secure Communications Framework",
    framework: "NATO",
    region: "Baltic states",
    source: "Autonomous",
    discoveredBy: "NATO portal monitor",
    stage: "submitted",
    fitScore: 93,
    publishedDate: "2025-11-10",
    deadline: "2027-05-10",
    deliveryStartDate: "2028-01-10",
    projectDurationMonths: 48,
    scheduleSource: "Tender notice",
    valueSek: 2_600_000_000,
    componentKey: "secure-radio",
    supplierKey: "nordic-cleared",
    updated: "Submitted with complete audit pack",
    lastUpdatedAt: "2026-10-04T17:10:00+02:00",
    lastUpdatedBy: "Anna Sjöberg",
    lastUpdatedType: "Person",
    updateArea: "Bid submission"
  }
];
