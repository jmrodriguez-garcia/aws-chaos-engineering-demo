# Backend of the "break it" button and the live panel:
# Lambda -> Auto Scaling / EC2 + DynamoDB. All pay per use (0 EUR when idle).

locals {
  asg_name = "${var.project_name}-asg"
}

data "aws_caller_identity" "me" {}

resource "aws_dynamodb_table" "stats" {
  name         = "${var.project_name}-stats"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"

  attribute {
    name = "pk"
    type = "S"
  }
}

# Lambdas

data "archive_file" "attack" {
  type        = "zip"
  source_file = "${path.module}/lambda/attack.py"
  output_path = "${path.module}/build/attack.zip"
}

data "archive_file" "status" {
  type        = "zip"
  source_file = "${path.module}/lambda/status.py"
  output_path = "${path.module}/build/status.zip"
}

resource "aws_iam_role" "lambda" {
  for_each = toset(["attack", "status"])
  name     = "${var.project_name}-${each.key}-lambda"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_logs" {
  for_each   = aws_iam_role.lambda
  role       = each.value.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# The attack Lambda can only terminate instances tagged with this project.
# Nothing else. (No AWS FIS: it is not available on the AWS Free plan.)
resource "aws_iam_role_policy" "attack" {
  name = "attack"
  role = aws_iam_role.lambda["attack"].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "autoscaling:DescribeAutoScalingGroups"
      Resource = "*"
      }, {
      Effect    = "Allow"
      Action    = "ec2:TerminateInstances"
      Resource  = "*"
      Condition = { StringEquals = { "aws:ResourceTag/Project" = var.project_name } }
      }, {
      Effect   = "Allow"
      Action   = ["dynamodb:GetItem", "dynamodb:UpdateItem"]
      Resource = aws_dynamodb_table.stats.arn
    }]
  })
}

resource "aws_iam_role_policy" "status" {
  name = "status"
  role = aws_iam_role.lambda["status"].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["autoscaling:DescribeAutoScalingGroups", "elasticloadbalancing:DescribeTargetHealth"]
      Resource = "*"
      }, {
      Effect   = "Allow"
      Action   = ["dynamodb:GetItem", "dynamodb:UpdateItem"]
      Resource = aws_dynamodb_table.stats.arn
    }]
  })
}

resource "aws_lambda_function" "attack" {
  function_name    = "${var.project_name}-attack"
  role             = aws_iam_role.lambda["attack"].arn
  runtime          = "python3.13"
  handler          = "attack.handler"
  filename         = data.archive_file.attack.output_path
  source_code_hash = data.archive_file.attack.output_base64sha256
  timeout          = 10

  environment {
    variables = {
      ASG_NAME        = local.asg_name
      TABLE_NAME      = aws_dynamodb_table.stats.name
      SERVER_COOLDOWN = var.server_attack_cooldown
      AZ_COOLDOWN     = var.az_attack_cooldown
      AZ_PER_DAY      = var.az_attacks_per_day
    }
  }
}

resource "aws_lambda_function" "status" {
  function_name    = "${var.project_name}-status"
  role             = aws_iam_role.lambda["status"].arn
  runtime          = "python3.13"
  handler          = "status.handler"
  filename         = data.archive_file.status.output_path
  source_code_hash = data.archive_file.status.output_base64sha256
  timeout          = 10

  environment {
    variables = {
      ASG_NAME        = local.asg_name
      TG_ARN          = aws_lb_target_group.app.arn
      AZ_PER_DAY      = var.az_attacks_per_day
      TABLE_NAME      = aws_dynamodb_table.stats.name
      SERVER_COOLDOWN = var.server_attack_cooldown
      AZ_COOLDOWN     = var.az_attack_cooldown
    }
  }
}

resource "aws_cloudwatch_log_group" "lambda" {
  for_each          = toset(["attack", "status"])
  name              = "/aws/lambda/${var.project_name}-${each.key}"
  retention_in_days = 7
}

