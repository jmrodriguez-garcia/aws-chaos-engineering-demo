data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

resource "aws_launch_template" "app" {
  name_prefix            = "${var.project_name}-"
  image_id               = data.aws_ssm_parameter.al2023.value
  instance_type          = "t4g.micro"
  vpc_security_group_ids = [aws_security_group.app_sg.id]
  user_data              = filebase64("${path.module}/user_data.sh")

  lifecycle {
    create_before_destroy = true
  }
  metadata_options {
    http_tokens = "required"
  }
}

resource "aws_lb_target_group" "app" {
  name                 = "${var.project_name}-tg"
  port                 = 80
  protocol             = "HTTP"
  vpc_id               = aws_vpc.main.id
  deregistration_delay = 5

  health_check {
    path                = "/health"
    interval            = 5
    timeout             = 2
    healthy_threshold   = 2
    unhealthy_threshold = 2
    matcher             = "200-399"
  }
}
