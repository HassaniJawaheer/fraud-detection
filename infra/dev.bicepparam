using './main.bicep'

param location = 'francecentral'
param projectName = 'fraud-detection'
param environmentName = 'dev'

param deployApp = false
param imageName = 'fraud-api:v1'
