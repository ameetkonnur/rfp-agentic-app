import { agentDefinitions } from "./agents.js";
import { components, portfolioSeed, stages, suppliers } from "./data.js";
import { buildDecisionBrief, TenderPortfolio } from "./portfolio.js";

const portfolio = new TenderPortfolio(portfolioSeed);
let selectedId = portfolioSeed[0].id;

const elements = {
  metrics: document.querySelector("#metrics"),
  funnel: document.querySelector("#funnel"),
  table: document.querySelector("#tenderTable"),
  detail: document.querySelector("#detailPanel"),
  boundaries: document.querySelector("#agentBoundaries"),
  agentStatus: document.querySelector("#agentStatus"),
  ingestionButton: document.querySelector("#runIngestionButton"),
  ingestionStatus: document.querySelector("#ingestionStatus"),
  ingestedOpportunities: document.querySelector("#ingestedOpportunities"),
  stageFilter: document.querySelector("#stageFilter"),
  autonomousButton: document.querySelector("#autonomousIngestButton"),
  showManualButton: document.querySelector("#showManualButton"),
  closeManualButton: document.querySelector("#closeManualButton"),
  manualIntake: document.querySelector("#manualIntake"),
  manualForm: document.querySelector("#manualForm")
};

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatValue(value) {
  return new Intl.NumberFormat("en-SE", {
    style: "currency",
    currency: "SEK",
    notation: "compact",
    maximumFractionDigits: 1
  }).format(value);
}

function daysUntil(date) {
  return Math.ceil((new Date(date) - new Date("2026-10-06")) / 86_400_000);
}

function formatDateTime(value) {
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short"
  }).format(new Date(value));
}

function currentStage(tender) {
  return stages.find((stage) => stage.id === tender.stage);
}

function stageIndex(tender) {
  return stages.findIndex((stage) => stage.id === tender.stage);
}

function nextAction(tender) {
  const actions = {
    intake: "Run fit & eligibility score",
    qualification: "Qualify for compliance review",
    compliance: "Complete export and supplier review",
    licensing: "Build licence timeline",
    proposal: "Assemble compliance proposal",
    approval: "Record final approval",
    submitted: "Submission complete"
  };
  return actions[tender.stage];
}

function renderMetrics(tenders) {
  const active = tenders.filter((tender) => tender.stage !== "submitted");
  const totalValue = active.reduce((sum, tender) => sum + tender.valueSek, 0);
  const scored = tenders.filter((tender) => tender.fitScore !== null);
  const averageFit = Math.round(scored.reduce((sum, tender) => sum + tender.fitScore, 0) / scored.length);
  const gates = tenders.filter((tender) => ["compliance", "approval"].includes(tender.stage)).length;

  elements.metrics.innerHTML = `
    <article><strong>${active.length}</strong><span>active tenders</span></article>
    <article><strong>${formatValue(totalValue)}</strong><span>active pipeline value</span></article>
    <article><strong>${averageFit}</strong><span>average fit score</span></article>
    <article><strong>${gates}</strong><span>human decisions pending</span></article>
  `;
}

function renderFunnel(tenders) {
  const maxCount = Math.max(...stages.map((stage) => tenders.filter((tender) => tender.stage === stage.id).length));
  elements.funnel.innerHTML = stages
    .map((stage, index) => {
      const stageTenders = tenders.filter((tender) => tender.stage === stage.id);
      const width = maxCount ? Math.max(44, (stageTenders.length / maxCount) * 100) : 44;
      const value = stageTenders.reduce((sum, tender) => sum + tender.valueSek, 0);
      return `
        <button class="funnel-stage" data-filter-stage="${stage.id}" style="--funnel-width:${width}%">
          <span class="funnel-step">${index + 1}</span>
          <span>
            <strong>${escapeHtml(stage.label)}</strong>
            <small>${stageTenders.length} tenders · ${formatValue(value)}</small>
          </span>
        </button>
      `;
    })
    .join("");
}

function renderTable(tenders) {
  const filter = elements.stageFilter.value;
  const visible = filter === "all" ? tenders : tenders.filter((tender) => tender.stage === filter);

  elements.table.innerHTML = visible
    .map(
      (tender) => `
        <tr data-tender-id="${escapeHtml(tender.id)}" class="${tender.id === selectedId ? "selected" : ""}">
          <td>
            <strong>${escapeHtml(tender.title)}</strong>
            <small>${escapeHtml(tender.framework)} · ${escapeHtml(tender.region)}</small>
          </td>
          <td><span class="source-badge ${tender.source.toLowerCase()}">${escapeHtml(tender.source)}</span></td>
          <td>
            ${
              tender.fitScore === null
                ? '<span class="score pending">Pending</span>'
                : `<span class="score ${tender.fitScore >= 85 ? "high" : ""}">${tender.fitScore}</span>`
            }
          </td>
          <td><span class="stage-badge">${escapeHtml(currentStage(tender).label)}</span></td>
          <td>${daysUntil(tender.deadline)} days</td>
          <td>${formatValue(tender.valueSek)}</td>
        </tr>
      `
    )
    .join("");
}

function renderDetail(tender) {
  const activeStageIndex = stageIndex(tender);
  const component = components[tender.componentKey];
  const supplier = suppliers[tender.supplierKey];
  const isComplete = tender.stage === "submitted";
  const brief = buildDecisionBrief(tender);

  elements.detail.innerHTML = `
    <div class="detail-header">
      <div>
        <p class="eyebrow">Selected tender</p>
        <h2>${escapeHtml(tender.title)}</h2>
      </div>
      <span class="source-badge ${tender.source.toLowerCase()}">${escapeHtml(tender.source)}</span>
    </div>
    <p class="detail-summary">${escapeHtml(tender.updated)}</p>
    <div class="detail-facts">
      <span><small>Fit score</small><strong>${brief.fit.score}</strong></span>
      <span><small>Value</small><strong>${formatValue(tender.valueSek)}</strong></span>
      <span><small>Deadline</small><strong>${escapeHtml(tender.deadline)}</strong><small>${daysUntil(tender.deadline)} days remaining</small></span>
    </div>
    <section class="brief-section">
      <p class="eyebrow">Procurement and delivery timeline</p>
      <div class="timeline-grid">
        <article><small>Published</small><strong>${escapeHtml(brief.timeline.publishedDate)}</strong><span>Source date</span></article>
        <article><small>Bid delivery</small><strong>${escapeHtml(brief.timeline.bidDeliveryDate)}</strong><span>Submission deadline</span></article>
        <article><small>Product / service start</small><strong>${escapeHtml(brief.timeline.deliveryStartDate)}</strong><span>${escapeHtml(brief.timeline.deliveryStartConfidence)}</span></article>
        <article><small>Overall project</small><strong>${brief.timeline.projectDurationMonths} months</strong><span>to ${escapeHtml(brief.timeline.projectEndDate)} · ${escapeHtml(brief.timeline.durationConfidence)}</span></article>
      </div>
    </section>
    <section class="brief-section update-strip">
      <div>
        <p class="eyebrow">Last updated</p>
        <strong>${formatDateTime(brief.lastUpdate.at)}</strong>
      </div>
      <div><small>By</small><strong>${escapeHtml(brief.lastUpdate.by)}</strong><span class="actor-badge">${escapeHtml(brief.lastUpdate.type)}</span></div>
      <div><small>Area</small><strong>${escapeHtml(brief.lastUpdate.area)}</strong></div>
    </section>
    <div class="current-owner">
      <p class="eyebrow">Current owner</p>
      <strong>${escapeHtml(currentStage(tender).owner)}</strong>
      <p>${escapeHtml(currentStage(tender).description)}</p>
    </div>
    <section class="brief-section">
      <div class="brief-heading">
        <div><p class="eyebrow">Fit assessment</p><h3>Why this fits</h3></div>
        <span class="score ${brief.fit.score >= 85 ? "high" : ""}">${brief.fit.score}/100</span>
      </div>
      <ul class="compact-list">
        ${brief.fit.positives.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}
        ${brief.fit.concerns.map((item) => `<li class="warning-text">${escapeHtml(item)}</li>`).join("")}
      </ul>
    </section>
    <section class="brief-section">
      <p class="eyebrow">Applicable regulations</p>
      <div class="regulation-list">
        ${brief.regulations
          .map(
            (regulation) => `
              <article>
                <div><strong>${escapeHtml(regulation.name)}</strong><span>${escapeHtml(regulation.area)}</span></div>
                <p>${escapeHtml(regulation.reason)}</p>
              </article>
            `
          )
          .join("")}
      </div>
    </section>
    <section class="brief-section">
      <p class="eyebrow">Risks from previous projects</p>
      <div class="risk-list">
        ${brief.risks
          .map(
            (risk) => `
              <article class="risk-card ${risk.level}">
                <div><span>${escapeHtml(risk.level)}</span><strong>${escapeHtml(risk.area)}</strong></div>
                <h3>${escapeHtml(risk.title)}</h3>
                <p>${escapeHtml(risk.evidence)}</p>
                <small><strong>Mitigation:</strong> ${escapeHtml(risk.mitigation)}</small>
              </article>
            `
          )
          .join("")}
      </div>
    </section>
    <section class="brief-section">
      <p class="eyebrow">Relevant precedent</p>
      <div class="precedent-list">
        ${brief.precedents
          .map(
            (project) => `
              <article>
                <div>
                  <strong>${escapeHtml(project.title)}</strong>
                  <span class="outcome-badge ${project.outcome.toLowerCase()}">${escapeHtml(project.outcome)}</span>
                </div>
                <p>${escapeHtml(project.cause)}</p>
                <small>${project.delayWeeks} week delay · ${project.penaltySek ? formatValue(project.penaltySek) : "No penalty"} · ${escapeHtml(project.lesson)}</small>
              </article>
            `
          )
          .join("")}
      </div>
    </section>
    <section class="brief-section two-column-brief">
      <div>
        <p class="eyebrow">Suggested supplier origins</p>
        <p>${escapeHtml(brief.supplierOrigins.rationale)}</p>
        <div class="tag-list">${brief.supplierOrigins.preferred.map((origin) => `<span>${escapeHtml(origin)}</span>`).join("")}</div>
        <small>Avoid: ${escapeHtml(brief.supplierOrigins.avoid.join("; "))}</small>
      </div>
      <div>
        <p class="eyebrow">Licence requirements</p>
        <p><strong>${escapeHtml(brief.licence.route)}</strong></p>
        <p>${escapeHtml(brief.licence.classification)}</p>
        <p><strong>Submit by:</strong> ${escapeHtml(brief.licence.submitBy)} · ${brief.licence.leadDays}-day lead time + 30-day contingency</p>
        <small>Evidence: ${escapeHtml(brief.licence.evidence.join(", "))}</small>
      </div>
    </section>
    <section class="brief-section">
      <p class="eyebrow">Potential competitors · Our view</p>
      <p class="assumption-note">${escapeHtml(brief.competition.assumption)}</p>
      <div class="our-position">
        <div>
          <h3>Our advantages</h3>
          <ul class="compact-list">${brief.competition.ourPosition.strengths.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
        </div>
        <div>
          <h3>Watchouts</h3>
          <ul class="compact-list">${brief.competition.ourPosition.watchouts.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
        </div>
      </div>
      <div class="competitor-grid">
        ${brief.competition.candidates
          .map(
            (competitor) => `
              <article>
                <div><strong>${escapeHtml(competitor.name)}</strong><span>${competitor.likelihood >= 5 ? "Higher potential" : "Potential"}</span></div>
                <p>${escapeHtml(competitor.strengths)}</p>
                <small>${escapeHtml(competitor.rationale)}</small>
              </article>
            `
          )
          .join("")}
      </div>
    </section>
    <ol class="mini-pipeline">
      ${stages
        .map((stage, index) => {
          const state = index < activeStageIndex ? "done" : index === activeStageIndex ? "current" : "waiting";
          return `
            <li class="${state}">
              <span>${index + 1}</span>
              <div><strong>${escapeHtml(stage.label)}</strong><small>${escapeHtml(stage.owner)}</small></div>
            </li>
          `;
        })
        .join("")}
    </ol>
    <div class="agent-context">
      <p><strong>Component:</strong> ${escapeHtml(component.name)}</p>
      <p><strong>Supplier:</strong> ${escapeHtml(supplier.name)} · ${escapeHtml(supplier.finding)}</p>
      ${tender.flags ? `<p><strong>Open flags:</strong> ${tender.flags}</p>` : ""}
      ${tender.licencePlan ? `<p><strong>Licence plan:</strong> ${escapeHtml(tender.licencePlan)}</p>` : ""}
    </div>
    <button id="advanceButton" class="primary-button full-width" ${isComplete ? "disabled" : ""}>
      ${escapeHtml(nextAction(tender))}
    </button>
  `;
}

function renderBoundaries() {
  const definitions = [
    {
      name: "Ingestion Agent",
      owns: "Portal monitoring, deduplication, and metadata intake",
      notOwns: "Fit decisions or regulated classifications"
    },
    ...agentDefinitions.map((agent) => ({
      name: agent.name,
      owns: agent.owns,
      notOwns:
        agent.name === "Export Classification Agent"
          ? "Final export-control decision"
          : agent.name === "Proposal Compliance Agent"
            ? "Final bid submission"
            : "Work assigned to other pipeline stages"
    }))
  ];

  elements.boundaries.innerHTML = definitions
    .map(
      (agent) => `
        <article>
          <h3>${escapeHtml(agent.name)}</h3>
          <p><strong>Owns:</strong> ${escapeHtml(agent.owns)}</p>
          <p><strong>Stops at:</strong> ${escapeHtml(agent.notOwns)}</p>
        </article>
      `
    )
    .join("");
}

function renderAgentStatus(tenders) {
  const definitions = [
    {
      name: "Ingestion Agent",
      autonomy: "L4 · autonomous",
      owns: "Portal monitoring and normalized tender intake",
      stages: ["intake"]
    },
    {
      ...agentDefinitions[0],
      stages: ["qualification"]
    },
    {
      ...agentDefinitions[1],
      stages: ["compliance"]
    },
    {
      ...agentDefinitions[2],
      stages: ["compliance"]
    },
    {
      ...agentDefinitions[3],
      stages: ["licensing"]
    },
    {
      ...agentDefinitions[4],
      stages: ["proposal"]
    }
  ];

  elements.agentStatus.innerHTML = definitions
    .map((agent) => {
      const queue = tenders.filter((tender) => agent.stages.includes(tender.stage)).length;
      const state = queue ? "Active" : "Ready";
      return `
        <article>
          <div class="agent-status-heading">
            <span class="agent-icon" aria-hidden="true">${escapeHtml(agent.name.slice(0, 2).toUpperCase())}</span>
            <div>
              <h3>${escapeHtml(agent.name)}</h3>
              <span class="agent-state ${state.toLowerCase()}">${state}</span>
            </div>
          </div>
          <p>${escapeHtml(agent.owns)}</p>
          <div class="agent-metadata">
            <span><strong>${queue}</strong> in queue</span>
            <span>${escapeHtml(agent.autonomy)}</span>
          </div>
        </article>
      `;
    })
    .join("");
}

function renderIngestedOpportunities(items) {
  if (!items.length) {
    elements.ingestedOpportunities.innerHTML =
      '<p class="empty-state">No live candidates yet. Run the ingestion agent to process the configured source.</p>';
    return;
  }

  elements.ingestedOpportunities.innerHTML = items
    .map(
      (item) => `
        <article>
          <div class="brief-heading">
            <div>
              <p class="eyebrow">${escapeHtml(item.procurementType ?? "Tender candidate")}</p>
              <h3>${escapeHtml(item.title)}</h3>
            </div>
            <span class="score high">${Math.round(item.relevance.score * 100)}</span>
          </div>
          <p>${escapeHtml(item.summary)}</p>
          <div class="agent-metadata">
            <span><strong>${escapeHtml(item.externalReference)}</strong></span>
            <span>${escapeHtml(item.status)}</span>
          </div>
          <div class="tag-list">
            ${(item.capabilityTags ?? []).map((tag) => `<span>${escapeHtml(tag)}</span>`).join("")}
          </div>
          <small>
            ${item.evidence.length} cited fields · model ${escapeHtml(item.relevance.model)}
            · <a href="${escapeHtml(item.sourceUrl)}" target="_blank" rel="noreferrer">source</a>
          </small>
          ${item.sample ? `<p class="assumption-note">${escapeHtml(item.sampleNotice)}</p>` : ""}
        </article>
      `
    )
    .join("");
}

async function loadIngestedOpportunities() {
  try {
    const response = await fetch("/api/opportunities");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    renderIngestedOpportunities(data.items);
    elements.ingestionStatus.textContent = `${data.count} live candidate${data.count === 1 ? "" : "s"} available for review.`;
    elements.ingestionButton.disabled = false;
  } catch {
    elements.ingestionStatus.textContent =
      "Live ingestion API is unavailable in static demo mode. Run the ingestion service to enable it.";
    elements.ingestionButton.disabled = true;
    renderIngestedOpportunities([]);
  }
}

elements.ingestionButton.addEventListener("click", async () => {
  elements.ingestionButton.disabled = true;
  elements.ingestionStatus.textContent = "Ingestion agent is fetching, classifying, and citing the source…";
  try {
    const response = await fetch("/api/ingest", { method: "POST" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail ?? `HTTP ${response.status}`);
    elements.ingestionStatus.textContent = `Run ${data.runId.slice(0, 8)} completed with ${data.metrics.created} candidate created.`;
    await loadIngestedOpportunities();
  } catch (error) {
    elements.ingestionStatus.textContent = `Ingestion failed: ${error.message}`;
  } finally {
    elements.ingestionButton.disabled = false;
  }
});

function render() {
  const tenders = portfolio.all();
  const selected = portfolio.find(selectedId) ?? tenders[0];
  selectedId = selected.id;
  renderMetrics(tenders);
  renderFunnel(tenders);
  renderTable(tenders);
  renderDetail(selected);
  renderAgentStatus(tenders);
}

function initialiseFilters() {
  elements.stageFilter.innerHTML += stages
    .map((stage) => `<option value="${stage.id}">${escapeHtml(stage.label)}</option>`)
    .join("");
}

elements.table.addEventListener("click", (event) => {
  const row = event.target.closest("[data-tender-id]");
  if (!row) return;
  selectedId = row.dataset.tenderId;
  render();
});

elements.detail.addEventListener("click", (event) => {
  if (!event.target.closest("#advanceButton")) return;
  portfolio.runNext(selectedId);
  render();
});

elements.stageFilter.addEventListener("change", render);

elements.funnel.addEventListener("click", (event) => {
  const stage = event.target.closest("[data-filter-stage]")?.dataset.filterStage;
  if (!stage) return;
  elements.stageFilter.value = stage;
  render();
});

elements.autonomousButton.addEventListener("click", () => {
  const tender = portfolio.ingestAutonomous();
  selectedId = tender.id;
  elements.stageFilter.value = "all";
  render();
});

elements.showManualButton.addEventListener("click", () => {
  elements.manualIntake.hidden = false;
});

elements.closeManualButton.addEventListener("click", () => {
  elements.manualIntake.hidden = true;
});

elements.manualForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const data = new FormData(elements.manualForm);
  const tender = portfolio.addManual({
    title: data.get("title"),
    framework: data.get("framework"),
    region: data.get("framework") === "Swedish national" ? "Sweden" : "EU",
    publishedDate: data.get("publishedDate"),
    deadline: data.get("deadline"),
    valueSek: Number(data.get("valueSekM")) * 1_000_000,
    componentKey: data.get("componentKey"),
    supplierKey: data.get("supplierKey")
  });
  selectedId = tender.id;
  elements.manualIntake.hidden = true;
  elements.stageFilter.value = "all";
  render();
});

initialiseFilters();
renderBoundaries();
render();
loadIngestedOpportunities();
