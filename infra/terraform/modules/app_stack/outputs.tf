output "vpc_id" {
  description = "ID of the provisioned VPC."
  value       = aws_vpc.this.id
}

output "public_subnet_ids" {
  description = "List of public subnet IDs."
  value       = aws_subnet.public[*].id
}

output "security_group_id" {
  description = "Security group ID attached to application instances."
  value       = aws_security_group.app.id
}

output "instance_ids" {
  description = "EC2 instance IDs tagged for Ansible dynamic inventory."
  value       = aws_instance.app[*].id
}

output "instance_public_ips" {
  description = "Public IP addresses of provisioned application servers."
  value       = aws_instance.app[*].public_ip
}

output "instance_private_ips" {
  description = "Private IP addresses of provisioned application servers."
  value       = aws_instance.app[*].private_ip
}

output "health_endpoints" {
  description = "Health check URLs for deployed application servers."
  value       = [for ip in aws_instance.app[*].public_ip : "http://${ip}:${var.app_port}/api/v1/health"]
}
