# Real Paper — certificates nobody can fake

**AWS CodeQuest 2026 · Track 4: Real Paper**

- **Problem:** event certificates and letters are easy to fake in any PDF editor, and checking one means emailing the club and waiting.
- **Idea:** every certificate is digitally signed with AWS KMS and carries a QR code. Anyone can scan it and see **Genuine**, **Tampered** or **Withdrawn** in a second, with no sign-in.
- **Who it helps:** clubs and college offices (issue fast), students (proof that's trusted), recruiters (instant check).
- **Main features**
  - Issue one certificate, or a whole name list from a CSV (run by AWS Step Functions)
  - KMS-signed records: editing anything in the database shows **Tampered**
  - Public QR verify page that shows only what the check needs (no email or phone)
  - Drop a PDF on the verify page: it's hashed in the browser to prove the file wasn't edited
  - Withdraw a certificate with a reason; the verify page shows it right away
  - Only signed-in issuers (Cognito) can create or withdraw

## Architecture

```mermaid
flowchart LR
  I[Issuer browser] -- sign in --> COG[Cognito]
  I -- JWT --> API[API Gateway HTTP API]
  P[Anyone scanning QR] --> CF[CloudFront]
  CF --> S3[(S3: website + PDFs)]
  P -- GET /verify/id --> API
  API --> L1[Lambda issue]
  API --> L2[Lambda verify]
  API --> L3[Lambda list / withdraw]
  API --> L4[Lambda bulk start] --> SF[Step Functions Map] --> L5[Lambda per row]
  L1 & L5 -- Sign --> KMS[KMS ECC P-256 key]
  L2 -- Verify --> KMS
  L1 & L5 --> DDB[(DynamoDB)]
  L1 & L5 --> S3
  L1 & L5 --> SES[SES email]
  L2 & L3 --> DDB
```

**Issue flow:** form → API Gateway (Cognito JWT checked) → Lambda builds the PDF with a QR code → SHA-256 of the PDF → KMS signs `{id, name, event, issuer, date, pdf_sha256}` → PDF to S3, record + signature to DynamoDB → optional SES email.
**Verify flow:** QR → CloudFront page → `GET /verify/{id}` → Lambda reads DynamoDB → KMS `Verify` → Genuine / Tampered / Withdrawn.

## AWS services

| Service | Job |
|---|---|
| API Gateway (HTTP API) | REST endpoints, JWT authorizer, throttling |
| Lambda (Python 3.14, arm64) | Issue, verify, list, withdraw, bulk |
| DynamoDB | Certificate records (on-demand) |
| KMS | Asymmetric signing key; private key never leaves KMS |
| S3 | Private bucket for the website and certificate PDFs |
| CloudFront | HTTPS website + PDF delivery (Origin Access Control) |
| Cognito | Issuer accounts; only admins can create them |
| Step Functions | Bulk issue: one Lambda call per CSV row, with retries |
| SES | Emails the certificate link to the recipient |

Security: least-privilege IAM role per function, private S3 bucket, no secrets in code, recipient emails never stored, only made-up sample data.
Cost: fully serverless and pay-per-use; the KMS key is about US$1/month.

## Setup

Needs: AWS account, [AWS CLI](https://aws.amazon.com/cli/), [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html), Python 3.14.

```powershell
aws configure                 # IAM user keys, region ap-south-1
./deploy.ps1                  # builds, deploys, uploads the website, prints the URL
./create-user.ps1 -Username judge -Password "Judge2026demo"
```

Optional email: verify a sender with `aws ses verify-email-identity --email-address you@example.com`, then `./deploy.ps1 -Sender you@example.com`. In the SES sandbox, recipients must be verified too.

## Demo

1. Sign in, issue a certificate, open the PDF and scan its QR code with a phone → **Genuine**.
2. Edit the PDF and drop it on the verify page → **This file has been changed**.
3. Change the name in the DynamoDB console → verify again → **Tampered**.
4. Withdraw it from the dashboard → **Withdrawn** with the reason.
5. Bulk issue `sample/students.csv` → watch the Step Functions run.

## Testing

Manually tested the deployed website on a mobile phone using mobile data.

- Confirmed the site loads over HTTPS and issuer sign-in works.
- Issued a certificate and checked that the PDF opens.
- Scanned the certificate QR code and checked the verification details.
- Checked the original PDF and an edited copy on the verify page.
- Withdrew a certificate and checked its status and reason.
- Tested bulk certificate creation, an unknown certificate ID, and sign-out.

Issue found: The certificate text appears tilted to the left, making the certificate look misaligned.

## Cleanup (after 16 December)

```powershell
aws s3 rm s3://<BucketName> --recursive
sam delete --stack-name real-paper
```

## Credits

- Open-source: [`qrcode`](https://pypi.org/project/qrcode/) (Python)
- AI tools used: Claude Code
