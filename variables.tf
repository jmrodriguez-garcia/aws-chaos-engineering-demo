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

variable "server_attack_cooldown" {
  description = "Seconds between any two attacks"
  type        = number
  default     = 120
}

variable "az_attack_cooldown" {
  description = "Seconds between two AZ attacks"
  type        = number
  default     = 600
}

variable "az_attacks_per_day" {
  description = "Max AZ attacks per day (each FIS run costs money)"
  type        = number
  default     = 20
}

variable "shutdown_after_hours" {
  description = "Hours after switching the paid part on before it is shut down automatically"
  type        = number
  default     = 72
}
