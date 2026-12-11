targetScope = 'resourceGroup'

param location string
param environmentName string
param tags object

var acrName = 'acrfraud${uniqueString(resourceGroup().id)}'
var identityName = 'id-fraud-api-${environmentName}'
var acaEnvironmentName = 'cae-fraud-${environmentName}'

var acrPullRoleGuid = '7f951dda-4ed3-4680-a7ca-43fe172d538d'

var acrPullRoleId = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  acrPullRoleGuid
)

// Azure Container Registry
resource acr 'Microsoft.ContainerRegistry/registries@2025-11-01' = {
  name: acrName
  location: location
  tags: tags

  sku: {
    name: 'Basic'
  }

  properties: {
    adminUserEnabled: false
    publicNetworkAccess: 'Enabled'
    roleAssignmentMode: 'LegacyRegistryPermissions'

    policies: {
      azureADAuthenticationAsArmPolicy: {
        status: 'enabled'
      }
    }
  }
}

// User-assigned Managed Identity
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: identityName
  location: location
  tags: tags
}

// Assigning the AcrPull Role
resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, identity.id, acrPullRoleId)

  scope: acr

  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: acrPullRoleId
  }
}

// 4. Container Apps Environment
resource acaEnvironment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: acaEnvironmentName
  location: location
  tags: tags

  properties: {
    appLogsConfiguration: {
      destination: 'none'
    }

    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
  }
}

// Valeurs retournées au fichier principal
output acrName string = acr.name
output acrLoginServer string = acr.properties.loginServer
output identityId string = identity.id
output environmentId string = acaEnvironment.id
