variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "eu-west-1"
}

variable "aws_profile" {
  description = "AWS CLI profile"
  type        = string
  default     = "antigua"
}

variable "project_name" {
  description = "Prefix for resource names"
  type        = string
  default     = "chaos-demo"
}

variable "vpc_cidr" {
  description = "VPC CIDR block"
  type        = string
  default     = "10.20.0.0/16"
}

variable "azs" {
  description = "Availability Zones"
  type        = list(string)
  default     = ["eu-west-1a", "eu-west-1b"]
}

variable "enable_paid_resources" {
  description = "Turn on resources billed per hour (ALB, EC2)"
  type        = bool
  default     = false
}
