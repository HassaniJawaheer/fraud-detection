targetScope = 'resourceGroup'

param location string
param acrLoginServer string
param identityId string
param environmentId string
param imageName string
param tags object

param appName string = 'fraud-api'

param minReplicas int = 0
param maxReplicas int = 3

var targetPort = 8000
var healthPath = '/health'

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: appName
  location: location
  tags: tags

  identity: {
    type: 'UserAssigned'

    userAssignedIdentities: {
      '${identityId}': {}
    }
  }

  properties: {
    managedEnvironmentId: environmentId
    workloadProfileName: 'Consumption'

    configuration: {
      activeRevisionsMode: 'Single'

      ingress: {
        external: true
        targetPort: targetPort
        transport: 'auto'
        allowInsecure: false
      }

      registries: [
        {
          server: acrLoginServer
          identity: identityId
        }
      ]
    }

    template: {
      containers: [
        {
          name: appName
          image: '${acrLoginServer}/${imageName}'

          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }

          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: healthPath
                port: targetPort
              }
              initialDelaySeconds: 10
              periodSeconds: 10
              timeoutSeconds: 3
              successThreshold: 1
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: {
                path: healthPath
                port: targetPort
              }
              initialDelaySeconds: 5
              periodSeconds: 10
              timeoutSeconds: 3
              successThreshold: 1
              failureThreshold: 3
            }
            {
              type: 'Startup'
              httpGet: {
                path: healthPath
                port: targetPort
              }
              initialDelaySeconds: 5
              periodSeconds: 5
              timeoutSeconds: 3
              successThreshold: 1
              failureThreshold: 12
            }
          ]
        }
      ]

      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
      }
    }
  }
}

output appName string = app.name
output fqdn string = app.properties.configuration.ingress.fqdn
output apiUrl string = 'https://${app.properties.configuration.ingress.fqdn}'
