# AWS Serverless Notes API with Terraform

A small serverless REST API on AWS, defined entirely with Terraform:
API Gateway (HTTP API) → Lambda (Python 3.12) → DynamoDB, with a private
S3 bucket for attachments, least-privilege IAM, CloudWatch logs and alarms.

**Status: CI-validated, not currently deployed.** GitHub Actions checks
Terraform formatting/validation, runs a Checkov IaC scan and the Lambda unit
tests on every push — no AWS credentials are used in CI and nothing is
applied automatically. Deploying it yourself takes one `terraform apply`
(see below).

## Architecture

```mermaid
flowchart LR
  C[Client] -->|HTTPS| API[API Gateway HTTP API]
  API -->|AWS_PROXY, payload 2.0| L[Lambda: notes CRUD<br/>Python 3.12]
  L -->|Get/Put/Delete/Scan| D[(DynamoDB<br/>pay-per-request, PITR)]
  L -.->|object access, future uploads| S[(S3 attachments<br/>private, versioned)]
  API --> CW[CloudWatch logs<br/>+ access logs]
  L --> CW
  CW --> A[Alarms: Lambda errors,<br/>throttles, API 5xx]
  A -.->|optional| SNS[SNS email]
```

## API

| Method | Route         | Description      |
|--------|---------------|------------------|
| GET    | `/notes`      | List notes       |
| POST   | `/notes`      | Create a note    |
| GET    | `/notes/{id}` | Get one note     |
| DELETE | `/notes/{id}` | Delete a note    |

```bash
API_URL=$(terraform -chdir=terraform output -raw api_url)

curl -X POST "$API_URL/notes" \
  -H 'Content-Type: application/json' \
  -d '{"title":"First note","body":"Hello from Lambda"}'

curl "$API_URL/notes"
```

## What this project shows

- **Infrastructure as Code** — all resources in Terraform (`terraform/`),
  variables with validation, outputs, provider/version pinning, default tags.
- **Least-privilege IAM** — the Lambda role can only access its own
  DynamoDB table, objects in its own S3 bucket, and its own log group.
  No wildcard resources, no managed `*FullAccess` policies.
- **Security defaults** — S3 public access fully blocked, bucket versioning
  + encryption + lifecycle rules, DynamoDB point-in-time recovery and
  encryption, API throttling, structured access logs.
- **Observability** — CloudWatch log groups with retention, alarms for
  Lambda errors/throttles and API 5xx, optional SNS email notifications.
- **CI without cloud credentials** — `terraform fmt`/`validate`
  (`init -backend=false`), Checkov scan, and Python unit tests with a fake
  DynamoDB table. CI never runs `plan`/`apply`.
- **Tests** — handler unit tests cover create/list/get/delete, validation
  errors and 404s (`tests/test_handler.py`).

## Project structure

```
.
├── src/handler.py                  # Lambda function (notes CRUD)
├── tests/test_handler.py           # Unit tests (fake DynamoDB, no AWS needed)
├── terraform/
│   ├── main.tf                     # API, Lambda, DynamoDB, S3, IAM, alarms
│   ├── variables.tf                # Inputs (region default: eu-central-1)
│   ├── outputs.tf                  # API URL and resource names
│   ├── versions.tf                 # Provider pins + remote-state example
│   └── terraform.tfvars.example    # Copy to terraform.tfvars (gitignored)
└── .github/workflows/ci.yml        # fmt/validate, Checkov, unit tests
```

## Prerequisites

- Terraform >= 1.5
- An AWS account with credentials configured locally
  (`aws configure` or environment variables) — only for deploying;
  validation and tests need no credentials.
- Python 3.12 + `boto3`/`pytest` to run the tests locally.

## Validate without deploying

```bash
cd terraform
terraform fmt -check -recursive
terraform init -backend=false
terraform validate

cd ..
python -m pytest tests/ -q
```

## Deploy

> **Cost note:** this stack is designed to sit inside/near the AWS Free
> Tier for light demo traffic — Lambda, API Gateway HTTP APIs and DynamoDB
> on-demand all bill per request, and S3/CloudWatch usage here is minimal.
> It is not guaranteed free: requests, log storage and S3 objects beyond
> free-tier limits are billed, and charges depend on your account and
> usage. Check current AWS pricing, set a billing alarm, and destroy the
> stack when you are done (below).

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # adjust values first
terraform init
terraform plan
terraform apply
```

For team/real use, enable the S3 remote-state backend example in
`terraform/versions.tf` (create the state bucket and lock table first).

## Teardown

```bash
cd terraform
terraform destroy
```

Note: if the attachments bucket contains objects/versions, empty it first
or `destroy` will fail on the bucket.

## Security decisions and trade-offs

- **No authentication yet.** The API is public, which is fine for a demo
  but not for real data. Next step: a JWT authorizer (e.g. Amazon Cognito)
  on the routes.
- **CORS allows any origin** (`*`) for easy demo use; restrict it to your
  frontend's origin in production.
- **DynamoDB `Scan`** is used for listing notes — acceptable at demo scale,
  would become a `Query` with a proper key design / GSI at real scale.
- **Checkov runs in soft-fail mode** in CI so findings are visible without
  blocking the demo pipeline; set `soft_fail: false` to enforce.
- **S3 attachments** are provisioned and IAM-scoped, but the handler does
  not write to S3 yet — presigned upload URLs are the planned next feature.
