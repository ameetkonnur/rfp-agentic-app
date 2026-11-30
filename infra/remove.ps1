# Delete everything that deploy.ps1 created (the whole resource group, including the database and the model).
param([string]$ResourceGroup = "rg-agentic-bid", [string]$SubscriptionId = "")
if ($SubscriptionId) { az account set --subscription $SubscriptionId }
az group delete --name $ResourceGroup --yes --no-wait
Write-Output "Deleting $ResourceGroup in the background."
