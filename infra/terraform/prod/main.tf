module "app_stack" {
  source = "../modules/app_stack"

  project_name        = var.project_name
  environment         = "prod"
  vpc_cidr            = var.vpc_cidr
  public_subnet_cidrs = var.public_subnet_cidrs
  availability_zones  = var.availability_zones
  instance_type       = var.instance_type
  instance_count      = var.instance_count
  allowed_http_cidrs  = var.allowed_http_cidrs
  allowed_ssh_cidrs   = var.allowed_ssh_cidrs
  ssh_key_name        = var.ssh_key_name
  root_volume_size_gb = 30
}
