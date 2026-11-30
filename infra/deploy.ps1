# One-command deployment of the whole demo to your own Azure subscription, with defaults.
#   az login
#   .\infra\deploy.ps1                                  # all defaults
#   .\infra\deploy.ps1 -Location northeurope -NameSuffix mybid1
# Defaults and rules are listed in infra/README.md. Remove everything again with infra\remove.ps1.
param(
  [string]$SubscriptionId = "",                # empty = the subscription `az` is currently using
  [string]$Location = "swedencentral",
  [string]$DatabaseLocation = "westeurope",    # where the database worked in testing; PostgreSQL capacity differs by subscription, region and zone
  [string]$DatabaseZone = "1",
  [string]$ResourceGroup = "rg-agentic-bid",
  [string]$NameSuffix = "",                    # empty = 6 characters derived from the subscription id (keeps names unique)
  [string]$Model = "gpt-5.4",
  [string]$ModelVersion = "2026-03-05",
  [string]$ModelSku = "DataZoneStandard",      # EU data zone processing
  [int]$ModelCapacity = 50,                    # thousand tokens per minute
  [string]$FoundryAccount = "",                # empty = create a new one; or name an existing Foundry/AI Services account
  [string]$FoundryResourceGroup = ""           # resource group of that existing account
)

$ErrorActionPreference = "Stop"
$azExe = (Get-Command az -CommandType Application, ExternalScript | Select-Object -First 1).Source
function Az { & $azExe @args; if ($LASTEXITCODE -ne 0) { throw "az $($args[0..2] -join ' ') failed" } }

if ($SubscriptionId) { Az account set --subscription $SubscriptionId }
$account = Az account show -o json | ConvertFrom-Json
$SubscriptionId = $account.id
if (-not $NameSuffix) { $NameSuffix = $SubscriptionId.Replace("-", "").Substring(0, 6) }

$acrName = "acragenticbid$NameSuffix"
$pgName = "pg-agentic-bid-$NameSuffix"
$workspaceName = "log-agentic-bid"
$environmentName = "cae-agentic-bid"
$appName = "ca-agentic-bid-ingestion"
$database = "portal"
$createFoundry = -not $FoundryAccount
if ($createFoundry) { $FoundryAccount = "aif-agentic-bid-$NameSuffix"; $FoundryResourceGroup = $ResourceGroup }
elseif (-not $FoundryResourceGroup) { throw "Give -FoundryResourceGroup together with -FoundryAccount." }

Write-Output "Deploying to subscription '$($account.name)' ($SubscriptionId), resource group $ResourceGroup, $Location"

Az provider register --namespace Microsoft.App --wait
Az provider register --namespace Microsoft.OperationalInsights --wait
Az group create --name $ResourceGroup --location $Location --output none

# 1. AI model (new Foundry account plus one model deployment, unless an existing account was named)
if ($createFoundry) {
  $null = & $azExe cognitiveservices account show -g $ResourceGroup -n $FoundryAccount -o none 2>$null
  if ($LASTEXITCODE -ne 0) {
    Az cognitiveservices account create -g $ResourceGroup -n $FoundryAccount -l $Location `
      --kind AIServices --sku S0 --custom-domain $FoundryAccount --yes --output none
  }
  $null = & $azExe cognitiveservices account deployment show -g $ResourceGroup -n $FoundryAccount --deployment-name $Model -o none 2>$null
  if ($LASTEXITCODE -ne 0) {
    Az cognitiveservices account deployment create -g $ResourceGroup -n $FoundryAccount `
      --deployment-name $Model --model-name $Model --model-version $ModelVersion --model-format OpenAI `
      --sku-name $ModelSku --sku-capacity $ModelCapacity --output none
  }
}
$foundry = Az cognitiveservices account show -g $FoundryResourceGroup -n $FoundryAccount -o json | ConvertFrom-Json

# 2. Registry, logs and Container Apps environment
Az acr create -g $ResourceGroup -n $acrName -l $Location --sku Basic --admin-enabled false --output none
$workspaceId = Az monitor log-analytics workspace create -g $ResourceGroup -n $workspaceName -l $Location --query customerId -o tsv
$workspaceKey = Az monitor log-analytics workspace get-shared-keys -g $ResourceGroup -n $workspaceName --query primarySharedKey -o tsv
Az containerapp env create -g $ResourceGroup -n $environmentName -l $Location `
  --logs-workspace-id $workspaceId --logs-workspace-key $workspaceKey --output none

# 3. Build the image in Azure (no local Docker needed)
$env:PYTHONIOENCODING = "utf-8"
Az acr build -r $acrName -t agentic-bid-ingestion:latest -f ingestion/Dockerfile . --no-logs

# 4. The app starts from a placeholder image so its managed identity exists before it needs any access
Az containerapp create -g $ResourceGroup -n $appName --environment $environmentName `
  --image mcr.microsoft.com/k8se/quickstart:latest --ingress external --target-port 80 --system-assigned `
  --min-replicas 1 --max-replicas 2 --cpu 0.5 --memory 1.0Gi --output none
$principalId = Az containerapp show -g $ResourceGroup -n $appName --query identity.principalId -o tsv

# 5. Access with no stored secrets: the app's identity may pull the image and call the model
$acrId = Az acr show -g $ResourceGroup -n $acrName --query id -o tsv
Az role assignment create --assignee-object-id $principalId --assignee-principal-type ServicePrincipal `
  --role AcrPull --scope $acrId --output none
Az role assignment create --assignee-object-id $principalId --assignee-principal-type ServicePrincipal `
  --role "Cognitive Services OpenAI User" --scope $foundry.id --output none

# 6. PostgreSQL: Microsoft Entra sign-in only (no password exists), the app's identity is its administrator
$pgExists = Az postgres flexible-server list -g $ResourceGroup --query "[?name=='$pgName' && state=='Ready'].name | [0]" -o tsv
if (-not $pgExists) {
  Az postgres flexible-server create -g $ResourceGroup -n $pgName -l $DatabaseLocation --zone $DatabaseZone `
    --tier Burstable --sku-name Standard_B1ms --storage-size 32 --version 16 `
    --microsoft-entra-auth Enabled --password-auth Disabled --public-access 0.0.0.0 --yes --output none
}
Az postgres flexible-server db create -g $ResourceGroup --server-name $pgName --name $database --output none
Az postgres flexible-server microsoft-entra-admin create -g $ResourceGroup -s $pgName `
  -u $appName -i $principalId -t ServicePrincipal --output none

# 7. Start the real app
Az containerapp registry set -g $ResourceGroup -n $appName --server "$acrName.azurecr.io" --identity system --output none
Az containerapp ingress update -g $ResourceGroup -n $appName --target-port 8000 --output none
$fqdn = Az containerapp show -g $ResourceGroup -n $appName --query properties.configuration.ingress.fqdn -o tsv
Az containerapp update -g $ResourceGroup -n $appName --image "$acrName.azurecr.io/agentic-bid-ingestion:latest" `
  --set-env-vars `
    "FOUNDRY_ENDPOINT=https://$FoundryAccount.cognitiveservices.azure.com/" `
    "FOUNDRY_DEPLOYMENT=$Model" `
    "MODEL_TEMPERATURE=0" `
    "DATABASE_URL=host=$pgName.postgres.database.azure.com dbname=$database user=$appName sslmode=require" `
    "SEED_DEMO_TENDERS=true" `
    "SOURCE_URL=https://$fqdn/sample-rfp.json" `
    "ALLOWED_HOSTS=$fqdn" `
  --output none

Write-Output ""
Write-Output "Portal: https://$fqdn/"
Write-Output "Health: https://$fqdn/healthz"
Write-Output "Remove everything: .\infra\remove.ps1 -ResourceGroup $ResourceGroup"
