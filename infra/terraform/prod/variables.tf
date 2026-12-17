variable "aws_region" {
  description = "AWS region for the production environment."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name prefix."
  type        = string
  default     = "cicd-rollout-pipeline"
}

variable "vpc_cidr" {
  description = "Production VPC CIDR block."
  type        = string
  default     = "10.30.0.0/16"
}

variable "public_subnet_cidrs" {
  description = "Production public subnet CIDRs."
  type        = list(string)
  default     = ["10.30.1.0/24", "10.30.2.0/24"]
}

variable "availability_zones" {
  description = "Production availability zones."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "instance_type" {
  description = "EC2 instance type for production."
  type        = string
  default     = "t3.medium"
}

variable "instance_count" {
  description = "Number of production EC2 nodes for rolling zero-downtime deployment."
  type        = number
  default     = 2
}

variable "allowed_http_cidrs" {
  description = "CIDRs allowed to reach the production API port."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "allowed_ssh_cidrs" {
  description = "CIDRs allowed to SSH into production EC2 nodes (restrict to Jenkins/bastion)."
  type        = list(string)
  default     = ["10.0.0.0/8"]
}

variable "ssh_key_name" {
  description = "EC2 key pair name for Ansible SSH."
  type        = string
  default     = null
}
