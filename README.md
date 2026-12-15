# AWS Serverless Notes API with Terraform

A small serverless REST API on AWS, defined entirely with Terraform:
API Gateway (HTTP API) → Lambda (Python 3.12) → DynamoDB, with IAM-authenticated routes, CloudWatch logs and alarms.

**Status: Not deployed.** CI validates Terraform, tests the handler and enforces Checkov without AWS credentials or deploying the stack.

## Architecture

```mermaid
flowchart LR
  C[Client] -->|HTTPS| API[API Gateway HTTP API]
  API -->|AWS_PROXY, payload 2.0| L[Lambda: notes CRUD<br/>Python 3.12]
  L -->|Get/Put/Delete/Scan| D[(DynamoDB<br/>pay-per-request, PITR)]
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

Callers need AWS credentials and an IAM policy granting `execute-api:Invoke` on the intended routes. With temporary AWS credentials exported locally, sign the request with SigV4:

```bash
API_URL=$(terraform -chdir=terraform output -raw api_url)
curl --aws-sigv4 "aws:amz:${AWS_REGION:-eu-central-1}:execute-api" --user "$AWS_ACCESS_KEY_ID:$AWS_SECRET_ACCESS_KEY" -H "x-amz-security-token: $AWS_SESSION_TOKEN" "$API_URL/notes"
```

## What this project shows

- **Infrastructure as Code** — all resources in Terraform (`terraform/`),
  variables with validation, outputs, provider/version pinning, default tags.
- **Scoped IAM** — the Lambda role accesses its own DynamoDB table and log group. X-Ray telemetry actions require wildcard resource scope.
- **Security defaults** — IAM authorization on all routes, a rotating customer-managed KMS key, one-year log retention and reserved Lambda concurrency.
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

> **Cost note:** KMS, CloudWatch, X-Ray, API Gateway, Lambda, and DynamoDB can incur charges. Set a budget and destroy the stack after the demo.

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

Previously deployed copies: review the plan before applying this patch. It removes the formerly unused attachments bucket; preserve existing objects before applying.

## Security decisions and trade-offs

- API Gateway uses AWS IAM authorization on every route; callers sign with SigV4. This demo does not implement per-user notes or browser CORS.
- Checkov remains enforced. Scoped Lambda exceptions cover VPC placement (no private dependencies), DLQ (synchronous invocation), and signing (locally packaged demo; use a signed release pipeline in production). The KMS scanner exceptions are limited to this one key policy: its resource wildcard refers to the key it is attached to, not all keys.
- DynamoDB listing uses a table `Scan`; redesign the keys around `Query` for larger workloads.
