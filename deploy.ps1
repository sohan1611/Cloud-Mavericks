# Build + deploy the backend, then upload the website to S3 and refresh CloudFront.
# Usage:  ./deploy.ps1                 (no emails)
#         ./deploy.ps1 -Sender you@x   (SES-verified sender address)
param([string]$Sender = "")
$ErrorActionPreference = "Stop"
$stack = "real-paper"; $region = "ap-south-1"

sam build
if ($LASTEXITCODE) { exit 1 }
if ($Sender) { sam deploy --parameter-overrides "SenderEmail=$Sender" } else { sam deploy }
if ($LASTEXITCODE) { exit 1 }

$o = @{}
aws cloudformation describe-stacks --stack-name $stack --region $region --query "Stacks[0].Outputs" --output json |
  ConvertFrom-Json | ForEach-Object { $o[$_.OutputKey] = $_.OutputValue }

"window.RP_CONFIG = { apiUrl: '$($o.ApiUrl)', region: '$($o.Region)', clientId: '$($o.UserPoolClientId)' };" |
  Set-Content -Encoding utf8 web/config.js

aws s3 sync web "s3://$($o.BucketName)" --region $region --exclude "certs/*"
aws cloudfront create-invalidation --distribution-id $o.DistributionId --paths "/*" | Out-Null

Write-Host "`nDone. Website: $($o.SiteUrl)" -ForegroundColor Green
