targetScope = 'subscription'

@description('Azure Deployment Region')
param location string = 'francecentral'

@description('Project Name')
param projectName string = 'fraud-detection'

@description('Deploy Env')
@allowed([
  'dev'
  'test'
  'prod'
])
param environmentName string ='dev'

@description('Specifies whether the Container App should be deployed')
param deployApp bool = false

@description('Name and version of docker')
param imageName string = 'fraud-api:v1'

var resourceGroupName = 'rg-${projectName}-${environmentName}'

var tags = {
  project: projectName
  environment: environmentName
  managedBy: 'bicep'
}

resource rg 'Microsoft.Resources/resourceGroups@2022-09-01' = {
  name: resourceGroupName
  location: location
  tags: tags
}

module infra './modules/infrastructure.bicep' = {
  name: 'infrastructure-deployment'
  scope: rg
  params: {
    location: location
    environmentName: environmentName
    tags: tags
  }
}

module application './modules/container-app.bicep' = if (deployApp) {
  name: 'application-deployment'
  scope: rg
  params: {
    location: location
    acrLoginServer: infra.outputs.acrLoginServer
    identityId: infra.outputs.identityId
    environmentId: infra.outputs.environmentId
    imageName: imageName
    tags: tags
  }
}

output resourceGroupName string = rg.name
output acrName string = infra.outputs.acrName
output acrLoginServer string = infra.outputs.acrLoginServer
output identityId string = infra.outputs.identityId

