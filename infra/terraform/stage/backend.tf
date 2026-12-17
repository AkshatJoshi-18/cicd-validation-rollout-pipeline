# Remote state backend template for the STAGING environment.
# Override bucket/table via `-backend-config` in CI/CD or a local backend.hcl file.
terraform {
  backend "s3" {
    bucket         = "your-org-terraform-state-bucket"
    key            = "cicd-validation-rollout-pipeline/stage/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "your-org-terraform-state-locks"
    encrypt        = true
  }
}
