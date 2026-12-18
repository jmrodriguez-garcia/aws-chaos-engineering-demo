# Automatic shutdown: a safety net so the paid part never runs longer than planned.
#
# When the switch is turned on, a one-time EventBridge Scheduler schedule is
# created for "now + shutdown_after_hours". At that moment it invokes a small
# Lambda that scales the ASG to 0 and deletes the ALB, which are the only
# things billed by the hour. Everything here is created only with the switch
# on, and none of it costs anything by itself (free tier).

data "archive_file" "shutdown" {
  type        = "zip"
  source_file = "${path.module}/lambda/shutdown.py"
  output_path = "${path.module}/build/shutdown.zip"
}

resource "aws_iam_role" "shutdown" {
  count = var.enable_paid_resources ? 1 : 0
  name  = "${var.project_name}-shutdown-lambda"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "shutdown_logs" {
  count      = var.enable_paid_resources ? 1 : 0
  role       = aws_iam_role.shutdown[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Least privilege: it can only resize this ASG and delete this ALB.
resource "aws_iam_role_policy" "shutdown" {
  count = var.enable_paid_resources ? 1 : 0
  name  = "shutdown"
  role  = aws_iam_role.shutdown[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "autoscaling:UpdateAutoScalingGroup"
        Resource = aws_autoscaling_group.app[0].arn
      },
      {
        Effect   = "Allow"
        Action   = "elasticloadbalancing:DeleteLoadBalancer"
        Resource = aws_lb.app[0].arn
      }
    ]
  })
}

resource "aws_lambda_function" "shutdown" {
  count            = var.enable_paid_resources ? 1 : 0
  function_name    = "${var.project_name}-shutdown"
  role             = aws_iam_role.shutdown[0].arn
  runtime          = "python3.13"
  handler          = "shutdown.handler"
  filename         = data.archive_file.shutdown.output_path
  source_code_hash = data.archive_file.shutdown.output_base64sha256
  timeout          = 30

  environment {
    variables = {
      ASG_NAME = aws_autoscaling_group.app[0].name
      ALB_ARN  = aws_lb.app[0].arn
    }
  }
}

resource "aws_cloudwatch_log_group" "shutdown" {
  count             = var.enable_paid_resources ? 1 : 0
  name              = "/aws/lambda/${var.project_name}-shutdown"
  retention_in_days = 7
}

# The scheduler needs its own role to be allowed to call the Lambda.
resource "aws_iam_role" "scheduler" {
  count = var.enable_paid_resources ? 1 : 0
  name  = "${var.project_name}-scheduler"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "scheduler.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "scheduler" {
  count = var.enable_paid_resources ? 1 : 0
  name  = "invoke-shutdown"
  role  = aws_iam_role.scheduler[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "lambda:InvokeFunction"
      Resource = aws_lambda_function.shutdown[0].arn
    }]
  })
}

# One-time schedule: at(...) runs once. The time is fixed when the schedule is
# created; ignore_changes stops later applies from pushing it forward again.
resource "aws_scheduler_schedule" "shutdown" {
  count = var.enable_paid_resources ? 1 : 0
  name  = "${var.project_name}-shutdown"

  schedule_expression          = "at(${formatdate("YYYY-MM-DD'T'hh:mm:ss", timeadd(timestamp(), "${var.shutdown_after_hours}h"))})"
  schedule_expression_timezone = "UTC"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.shutdown[0].arn
    role_arn = aws_iam_role.scheduler[0].arn
  }

  lifecycle {
    ignore_changes = [schedule_expression]
  }
}
