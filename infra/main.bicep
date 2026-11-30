// Deploy-to-Azure template: the same default deployment as infra/deploy.ps1, as one resource group deployment.
// Build the JSON the portal button uses with:  az bicep build -f infra/main.bicep --outfile infra/azuredeploy.json
targetScope = 'resourceGroup'

@description('Region for the app, model, registry and logs.')
param location string = resourceGroup().location

@description('Region for PostgreSQL. Capacity for the small size differs by subscription, region and zone.')
param databaseLocation string = 'westeurope'

@description('Availability zone for PostgreSQL.')
param databaseZone string = '1'

@description('Model deployment name and model. Needs quota in your subscription.')
param model string = 'gpt-5.4'
param modelVersion string = '2026-03-05'
param modelSku string = 'DataZoneStandard'
@description('Thousand tokens per minute.')
param modelCapacity int = 50

@description('Git source the image is built from, inside Azure Container Registry. Must be reachable without sign-in (public repo or your public fork).')
param repoUrl string = 'https://github.com/ameetkonnur/rfp-agentic-app.git'
param repoBranch string = 'main'

var suffix = uniqueString(resourceGroup().id)
var acrName = 'acragenticbid${suffix}'
var foundryName = 'aif-agentic-bid-${suffix}'
var pgName = 'pg-agentic-bid-${suffix}'
var appName = 'ca-agentic-bid-ingestion'
var identityName = 'id-agentic-bid'
var database = 'portal'
var acrPullRole = '7f951dda-4ed3-4680-a7ca-43fe172d538d'
var openAiUserRole = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'

// One identity for the app: pulls the image, calls the model, signs in to PostgreSQL. No secrets stored.
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
}

resource foundry 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: foundryName
  location: location
  kind: 'AIServices'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: foundryName
    publicNetworkAccess: 'Enabled'
  }
}

resource modelDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: foundry
  name: model
  sku: { name: modelSku, capacity: modelCapacity }
  properties: {
    model: { format: 'OpenAI', name: model, version: modelVersion }
  }
}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: acrName
  location: location
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

// Builds the image inside Azure from the git source (no local Docker needed).
resource build 'Microsoft.ContainerRegistry/registries/taskRuns@2019-06-01-preview' = {
  parent: acr
  name: 'build-${uniqueString(repoUrl, repoBranch)}'
  location: location
  properties: {
    runRequest: {
      type: 'DockerBuildRequest'
      sourceLocation: '${repoUrl}#${repoBranch}'
      dockerFilePath: 'ingestion/Dockerfile'
      imageNames: [ 'agentic-bid-ingestion:latest' ]
      isPushEnabled: true
      platform: { os: 'Linux', architecture: 'amd64' }
      agentConfiguration: { cpu: 2 }
    }
  }
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: acr
  name: guid(acr.id, identity.id, acrPullRole)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRole)
  }
}

resource openAiUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: foundry
  name: guid(foundry.id, identity.id, openAiUserRole)
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', openAiUserRole)
  }
}

// PostgreSQL: Microsoft Entra sign-in only (no password exists); the app identity is its administrator.
resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: pgName
  location: databaseLocation
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    version: '16'
    availabilityZone: databaseZone
    storage: { storageSizeGB: 32 }
    authConfig: {
      activeDirectoryAuth: 'Enabled'
      passwordAuth: 'Disabled'
      tenantId: tenant().tenantId
    }
  }
}

resource pgAzureAccess 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2024-08-01' = {
  parent: pg
  name: 'azure-access'
  properties: { startIpAddress: '0.0.0.0', endIpAddress: '0.0.0.0' }
}

module pgAdmin 'pg-admin.bicep' = {
  name: 'pg-admin'
  dependsOn: [ pgAzureAccess ]
  params: {
    serverName: pg.name
    principalId: identity.properties.principalId
    principalName: identityName
  }
}

resource pgDatabase 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: pg
  name: database
  dependsOn: [ pgAdmin ]
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-agentic-bid'
  location: location
  properties: { sku: { name: 'PerGB2018' } }
}

resource appEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-agentic-bid'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

var fqdn = '${appName}.${appEnv.properties.defaultDomain}'

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: appName
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identity.id}': {} }
  }
  dependsOn: [ build, acrPull, openAiUser, pgDatabase, modelDeployment ]
  properties: {
    managedEnvironmentId: appEnv.id
    configuration: {
      ingress: { external: true, targetPort: 8000 }
      registries: [ { server: acr.properties.loginServer, identity: identity.id } ]
    }
    template: {
      containers: [
        {
          name: 'portal'
          image: '${acr.properties.loginServer}/agentic-bid-ingestion:latest'
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
            { name: 'FOUNDRY_ENDPOINT', value: 'https://${foundryName}.cognitiveservices.azure.com/' }
            { name: 'FOUNDRY_DEPLOYMENT', value: model }
            { name: 'MODEL_TEMPERATURE', value: '0' }
            { name: 'DATABASE_URL', value: 'host=${pg.properties.fullyQualifiedDomainName} dbname=${database} user=${identityName} sslmode=require' }
            { name: 'SEED_DEMO_TENDERS', value: 'true' }
            { name: 'SOURCE_URL', value: 'https://${fqdn}/sample-rfp.json' }
            { name: 'ALLOWED_HOSTS', value: fqdn }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

output portalUrl string = 'https://${fqdn}/'
