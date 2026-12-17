variable "aws_region" {
  description = "AWS region for the staging environment."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name prefix."
  type        = string
  default     = "cicd-rollout-pipeline"
}

variable "vpc_cidr" {
  description = "Staging VPC CIDR block."
  type        = string
  default     = "10.21.0.0/16"
}

variable "public_subnet_cidrs" {
  description = "Staging public subnet CIDRs."
  type        = list(string)
  default     = ["10.21.1.0/24", "10.21.2.0/24"]
}

variable "availability_zones" {
  description = "Staging availability zones."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "instance_type" {
  description = "EC2 instance type for staging."
  type        = string
  default     = "t3.small"
}

variable "instance_count" {
  description = "Number of staging EC2 nodes."
  type        = number
  default     = 1
}

variable "allowed_http_cidrs" {
  description = "CIDRs allowed to reach the staging API port."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "allowed_ssh_cidrs" {
  description = "CIDRs allowed to SSH into staging EC2 nodes."
  type        = list(string)
  default     = ["10.0.0.0/8"]
}

variable "ssh_key_name" {
  description = "EC2 key pair name for Ansible SSH."
  type        = string
  default     = null
}
