variable "project_name" {
  description = "Project identifier used in resource naming and tags."
  type        = string
  default     = "cicd-rollout-pipeline"
}

variable "environment" {
  description = "Target deployment environment (stage or prod)."
  type        = string

  validation {
    condition     = contains(["stage", "prod"], var.environment)
    error_message = "Environment must be either 'stage' or 'prod'."
  }
}

variable "vpc_cidr" {
  description = "CIDR block for the environment VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "public_subnet_cidrs" {
  description = "List of public subnet CIDRs across availability zones."
  type        = list(string)
  default     = ["10.20.1.0/24", "10.20.2.0/24"]
}

variable "availability_zones" {
  description = "Availability zones corresponding to public_subnet_cidrs."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "instance_type" {
  description = "EC2 instance type for application nodes."
  type        = string
  default     = "t3.small"
}

variable "instance_count" {
  description = "Number of EC2 application server instances to provision."
  type        = number
  default     = 1

  validation {
    condition     = var.instance_count >= 1 && var.instance_count <= 10
    error_message = "instance_count must be between 1 and 10."
  }
}

variable "app_port" {
  description = "Host port exposed by the containerized REST API."
  type        = number
  default     = 8080
}

variable "allowed_http_cidrs" {
  description = "CIDR blocks permitted to access the application HTTP port."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "allowed_ssh_cidrs" {
  description = "CIDR blocks permitted to SSH into application nodes (restrict to VPN/bastion/Jenkins CIDRs)."
  type        = list(string)
  default     = ["10.0.0.0/8"]
}

variable "ssh_key_name" {
  description = "Optional EC2 key pair name for Ansible SSH access (null uses SSM Session Manager or pre-baked keys)."
  type        = string
  default     = null
}

variable "root_volume_size_gb" {
  description = "Root EBS volume size in GiB."
  type        = number
  default     = 20
}
