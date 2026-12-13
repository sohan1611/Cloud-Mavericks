# Create an issuer account (e.g. one per teammate, plus one for the judges).
# Usage: ./create-user.ps1 -Username judge -Password "Judge2026demo"
param([Parameter(Mandatory)][string]$Username, [Parameter(Mandatory)][string]$Password)
$ErrorActionPreference = "Stop"
$region = "ap-southeast-2"
$pool = aws cloudformation describe-stacks --stack-name real-paper --region $region `
  --query "Stacks[0].Outputs[?OutputKey=='UserPoolId'].OutputValue" --output text
aws cognito-idp admin-create-user --user-pool-id $pool --username $Username --message-action SUPPRESS --region $region | Out-Null
aws cognito-idp admin-set-user-password --user-pool-id $pool --username $Username --password $Password --permanent --region $region
Write-Host "Created issuer '$Username'." -ForegroundColor Green
