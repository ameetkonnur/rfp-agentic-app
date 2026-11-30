# Deploy your own copy to Azure

This is for people who have access to the repo and want their own copy. The maintainer's live
environment is managed with the existing scripts and is not deployed this way.

Two routes give the same defaults:

**A. Deploy to Azure button (portal)**

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2Fameetkonnur%2Frfp-agentic-app%2Fmain%2Finfra%2Fazuredeploy.json)

Sign in, pick a subscription and an empty resource group, review the defaults and create. Azure builds the
image from this repo's git source, so the repo (or your fork, set in the `repoUrl` parameter) must be readable
without sign-in. For a private repo, download `infra/azuredeploy.json`, choose **Deploy a custom template** in the
portal and upload it, or use route B. The template is `infra/main.bicep` (plus `pg-admin.bicep`); regenerate the
JSON after editing with `az bicep build -f infra/main.bicep --outfile infra/azuredeploy.json`.
Status: the template passes Azure validation; a full deployment from it has not been run yet.

**B. Script (Azure CLI)**

## Before you start

- An Azure subscription where you can create resources and role assignments (Owner, or Contributor plus User Access Administrator).
- [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) and PowerShell 7 (or Windows PowerShell).
- Quota for one model deployment (default: `gpt-5.4`, 50K tokens per minute, EU data zone). If your subscription has no quota for it, pick another model with `-Model`, `-ModelVersion` and `-ModelSku`.
- No local Docker is needed. The image is built inside Azure.

## Deploy

```powershell
az login
.\infra\deploy.ps1
```

It takes about 10 to 20 minutes and prints the portal address at the end. Open it: the app comes up
with one labelled demo tender per stage (all simulated, nothing real). To remove everything:

```powershell
.\infra\remove.ps1
```

Options (all optional): `-SubscriptionId`, `-Location`, `-DatabaseLocation`, `-ResourceGroup`,
`-NameSuffix`, `-Model`, `-ModelVersion`, `-ModelSku`, `-ModelCapacity`, `-DatabaseLocation`, `-DatabaseZone`, and
`-FoundryAccount` with `-FoundryResourceGroup` to reuse a model account you already have.

## Azure deployment architecture

![Default Azure demo deployment: resource group, Container Apps environment, model, database, registry, managed identity and logs](../docs/img/azure-deployment.svg)

The public Container App serves the web portal and API and runs the agents in the same process. Its managed identity pulls the image from Azure Container Registry, calls the Foundry model and signs in to PostgreSQL. The identity belongs to the app: users do not sign in through it. The Container Apps environment sends logs to the Log Analytics workspace.

The diagram follows [the Bicep template](main.bicep) and [the deployment script](deploy.ps1), rather than the maintainer's live environment. The template uses a user-assigned identity and ACR builds from Git. The script uses a system-assigned identity and ACR builds from the local checkout. The script can also reuse a Foundry account in another resource group. The resource group and Container Apps environment are deployment scopes, not private network boundaries. Private networking, separate agent hosts and enclave processing are outside the default deployment.

[Azure service icons](https://learn.microsoft.com/en-us/azure/architecture/icons/) are from the Microsoft Azure Architecture Center.

## What it creates (defaults)

| Resource | Default |
|---|---|
| Resource group | `rg-agentic-bid` in `swedencentral` |
| Names | A 6-character suffix from your subscription id keeps globally unique names unique (`-NameSuffix` to choose your own) |
| AI model | New Azure AI Foundry account `aif-agentic-bid-<suffix>` with one deployment: `gpt-5.4` (2026-03-05), `DataZoneStandard`, 50K tokens per minute |
| Container registry | `acragenticbid<suffix>`, Basic, admin user off |
| Logs | Log Analytics workspace `log-agentic-bid` |
| App | Container Apps environment `cae-agentic-bid`, one app `ca-agentic-bid-ingestion` (0.5 CPU, 1 GB, 1 to 2 copies) serving the web app and API, with a public HTTPS address |
| Database | PostgreSQL 16 `pg-agentic-bid-<suffix>`, Burstable B1ms, 32 GB, database `portal`, in `westeurope` zone 1 (the combination that worked in testing; use `-DatabaseLocation` and `-DatabaseZone` to change). Capacity for this size differs by subscription, region and zone: if Azure answers `SkuNotAvailable`, pick another region or zone and re-run |
| Agents | Run inside the one app (no separate agent containers) |
| App settings | `MODEL_TEMPERATURE=0`, `SEED_DEMO_TENDERS=true`, hosted sample tender as the source, live tender feeds and timers **off** |

## Standard rules the script follows

- **No secrets stored anywhere.** The app uses its managed identity to pull the image (`AcrPull`),
  to call the model (`Cognitive Services OpenAI User`) and to sign in to PostgreSQL (Microsoft Entra).
  The database has password sign-in switched off.
- **Least access.** Roles are given on the one registry and the one model account, not the subscription.
- **EU processing.** Model deployment type is `DataZoneStandard` (EU data zone) and everything defaults to Sweden Central.
- **One resource group.** Everything is in it, so removal is a single delete.
- **Safe to re-run?** The script is meant for a first deployment. To update the code later, rebuild the
  image (`az acr build ...`) and run `az containerapp update` with the new image.

## What these defaults are not (demo limits)

- The app is **public with no sign-in**. Anyone with the address can use it. Do not load real or classified tender data.
- PostgreSQL allows connections from Azure services over the public endpoint (firewall rule `0.0.0.0`), not a private network.
  Production should use a VNet, private endpoints and sign-in (see [ADR-0004](../docs/adr-0004-private-network-and-rbac.md)).
- Costs run while it exists. The database, the app (always one copy) and the model all bill. Delete it when you finish.
- The separate agent apps, the live tender feeds (`INGEST_INTERVAL_SECONDS`, `TED_ENABLED`, `OCDS_FEED_URL`) and a
  self-hosted model are optional and not part of the default deployment. All settings are in
  [`docs/end-to-end.md`](../docs/end-to-end.md#6-configuration).

## Switching the model later

`set-model.ps1` changes the model name by configuration (the model must be deployed in the Foundry account first).
