terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }

  # Remote state (recommended for real use). Create the S3 bucket and
  # DynamoDB lock table first (outside this stack), then uncomment and
  # fill in your own values. CI runs `terraform init -backend=false`,
  # so no backend or AWS credentials are needed to validate this code.
  #
  # backend "s3" {
  #   bucket         = "your-terraform-state-bucket"
  #   key            = "aws-serverless-terraform/terraform.tfstate"
  #   region         = "eu-central-1"
  #   dynamodb_table = "your-terraform-lock-table"
  #   encrypt        = true
  # }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
