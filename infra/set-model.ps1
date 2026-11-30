# Switch the AI model for the whole app with a config change (no code change, no rebuild).
#   .\infra\set-model.ps1 -Model gpt-5.4                 # a model that accepts temperature 0
#   .\infra\set-model.ps1 -Model gpt-5.5 -Temperature ''   # newer reasoning models: leave temperature out
# The model must already be deployed in the Foundry resource (az cognitiveservices account deployment create ...).
param(
    [Parameter(Mandatory)][string]$Model,
    [string]$Temperature = '0',
    [string]$Subscription = '',
    [string]$ResourceGroup = 'rg-agentic-bid'
)
$ErrorActionPreference = 'Stop'
if (-not $Subscription) { $Subscription = az account show --query id -o tsv }
$settings = @{
    'ca-agentic-bid-ingestion'        = "FOUNDRY_DEPLOYMENT=$Model"
    'ca-agent-backtest'               = "AZURE_AI_MODEL_DEPLOYMENT_NAME=$Model"
    'ca-agent-export-classification'  = "AZURE_AI_MODEL_DEPLOYMENT_NAME=$Model"
    'ca-agent-licence-planning'       = "AZURE_AI_MODEL_DEPLOYMENT_NAME=$Model"
    'ca-agent-proposal-compliance'    = "AZURE_AI_MODEL_DEPLOYMENT_NAME=$Model"
    'ca-agent-supplier-screening'     = "AZURE_AI_MODEL_DEPLOYMENT_NAME=$Model"
}
foreach ($app in $settings.Keys) {
    az containerapp show --subscription $Subscription -g $ResourceGroup -n $app --query name -o tsv 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { continue }  # the default deployment has only the portal app
    Write-Host "Updating $app"
    az containerapp update --subscription $Subscription -g $ResourceGroup -n $app `
        --set-env-vars $settings[$app] "MODEL_TEMPERATURE=$Temperature" --query properties.provisioningState -o tsv
}
