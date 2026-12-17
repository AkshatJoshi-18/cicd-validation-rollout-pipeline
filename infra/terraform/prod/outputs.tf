output "vpc_id" {
  description = "Production VPC ID."
  value       = module.app_stack.vpc_id
}

output "instance_ids" {
  description = "Production EC2 instance IDs."
  value       = module.app_stack.instance_ids
}

output "instance_public_ips" {
  description = "Production EC2 public IPs."
  value       = module.app_stack.instance_public_ips
}

output "health_endpoints" {
  description = "Production API health check URLs."
  value       = module.app_stack.health_endpoints
}
