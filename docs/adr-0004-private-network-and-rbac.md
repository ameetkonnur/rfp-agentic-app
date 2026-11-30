# ADR-0004: End-to-end private networking and role-based access control

Status: accepted as a requirement, **not implemented** in the demo

## Context
Tender documents, export-control classifications, supplier checks and bid decisions are sensitive or confidential. A production system must keep that data off the public internet and limit who can see or change it.

## Required in production (not built)
- **Private end to end:** private endpoints and private DNS for PostgreSQL, Blob storage, Azure Container Registry and the Foundry account/project (public network access disabled); Container Apps environment in a VNet; portal reachable only through Front Door or Application Gateway with WAF, or internal only; outbound traffic through a firewall with an allow-list (tender sources, EU sanctions list). Foundry network isolation is a separate setup, and Foundry MCP tools cannot reach an isolated project.
- **Role-based access control:** Entra ID sign-in for the portal (replacing the demo role selector), app roles mapped to the bid roles already modelled in `bidflow.py` (`ROLES`), enforced on the API, not only in the UI; per-RFP access for confidential tenders; Azure RBAC with least privilege for agents (today each Container App identity holds "Foundry User" on the account); managed identity for the database instead of passwords; audit of who viewed or changed an RFP.

**Seam already in place:** each tender stage is its own page and route (web/src/routes.js maps page to deciding role). A sign-in guard goes there, and the same rule must be enforced on the API.

## Why it is out of scope now
The demo has to run and be shown in a short slot on public endpoints, with synthetic and public tender data only. Private networking adds cost (private endpoints, firewall, Front Door) and slows iteration; real authentication needs a tenant app registration.

## Current state and risk (A3)
Public ingress with no sign-in; roles are a UI selector; data in the demo is public tender notices and test data. Do not load real confidential material until this ADR is implemented.

## Linked
ADR-0003 (agent identity): agent identities and the registry already give the hook for per-agent least privilege.
