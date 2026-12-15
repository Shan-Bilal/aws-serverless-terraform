output "api_url" {
  description = "Base URL of the HTTP API. Append /notes to call the API."
  value       = aws_apigatewayv2_stage.default.invoke_url
}

output "lambda_function_name" {
  description = "Name of the Lambda function."
  value       = aws_lambda_function.notes.function_name
}

output "dynamodb_table_name" {
  description = "Name of the DynamoDB table."
  value       = aws_dynamodb_table.notes.name
}

output "attachments_bucket_name" {
  description = "Name of the private S3 bucket for note attachments."
  value       = aws_s3_bucket.attachments.bucket
}
