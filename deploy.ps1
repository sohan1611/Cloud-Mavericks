# Build and deploy the backend, then upload the website to Amplify Hosting.
# Usage:  ./deploy.ps1                 (no emails)
#         ./deploy.ps1 -Sender you@x   (SES-verified sender address)
param([string]$Sender = "")
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false
$stack = "real-paper"; $region = "ap-southeast-2"

sam build
if ($LASTEXITCODE) { exit 1 }

$rollbackStack = aws cloudformation list-stacks --stack-status-filter ROLLBACK_COMPLETE --region $region `
  --query "StackSummaries[?StackName=='$stack'].StackId | [0]" --output json --no-cli-pager
if ($LASTEXITCODE) { throw "Could not check for a rolled-back stack." }
$rollbackStackId = $rollbackStack | ConvertFrom-Json
if ($rollbackStackId) {
  aws cloudformation delete-stack --stack-name $rollbackStackId --region $region --no-cli-pager
  if ($LASTEXITCODE) { throw "Could not delete the rolled-back stack." }
  aws cloudformation wait stack-delete-complete --stack-name $rollbackStackId --region $region --no-cli-pager
  if ($LASTEXITCODE) { throw "The rolled-back stack did not finish deleting." }
}

if ($Sender) { sam deploy --parameter-overrides "SenderEmail=$Sender" } else { sam deploy }
if ($LASTEXITCODE) { exit 1 }

$o = @{}
$outputs = aws cloudformation describe-stacks --stack-name $stack --region $region `
  --query "Stacks[0].Outputs" --output json --no-cli-pager
if ($LASTEXITCODE) { throw "Could not read the stack outputs." }
$outputs | ConvertFrom-Json | ForEach-Object { $o[$_.OutputKey] = $_.OutputValue }

"window.RP_CONFIG = { apiUrl: '$($o.ApiUrl)', region: '$($o.Region)', clientId: '$($o.UserPoolClientId)' };" |
  Set-Content -Encoding utf8 web/config.js

$zip = Join-Path ([IO.Path]::GetTempPath()) "real-paper-$([guid]::NewGuid()).zip"
try {
  [IO.Compression.ZipFile]::CreateFromDirectory((Resolve-Path web).Path, $zip)

  $deploymentJson = aws amplify create-deployment --app-id $o.AmplifyAppId --branch-name main `
    --region $region --output json --no-cli-pager
  if ($LASTEXITCODE) { throw "Could not create the Amplify deployment." }
  $deployment = $deploymentJson | ConvertFrom-Json
  $jobId = $deployment.jobId

  try {
    Invoke-WebRequest -Method Put -InFile $zip -Uri $deployment.zipUploadUrl -ContentType application/zip | Out-Null
  } catch {
    throw "Could not upload the website ZIP to Amplify."
  }

  aws amplify start-deployment --app-id $o.AmplifyAppId --branch-name main --job-id $jobId `
    --region $region --no-cli-pager | Out-Null
  if ($LASTEXITCODE) { throw "Could not start the Amplify deployment." }

  $timer = [Diagnostics.Stopwatch]::StartNew()
  do {
    Start-Sleep -Seconds 5
    $status = aws amplify get-job --app-id $o.AmplifyAppId --branch-name main --job-id $jobId `
      --region $region --query "job.summary.status" --output text --no-cli-pager
    if ($LASTEXITCODE) { throw "Could not read the Amplify deployment status." }
  } until ($status -in "SUCCEED", "FAILED", "CANCELLED" -or $timer.Elapsed.TotalMinutes -ge 3)

  Write-Host "Amplify deployment: $status"
  if ($status -ne "SUCCEED") { throw "Amplify deployment did not succeed within the polling window." }
} finally {
  Remove-Item -LiteralPath $zip -ErrorAction SilentlyContinue
}

Write-Host "`nDone. Website: $($o.SiteUrl)" -ForegroundColor Green
