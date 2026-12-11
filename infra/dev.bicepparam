using './main.bicep'

param location = 'francecentral'
param projectName = 'fraud-detection'
param environmentName = 'dev'

param deployApp = true
param imageName = 'fraud-api:v1'
