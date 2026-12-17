# CI/CD Validation & Automated Rollout Pipeline for Containerized Workloads

A production-structured DevOps reference repository demonstrating strict **CI/CD separation** (**GitHub Actions** for Continuous Integration, **Jenkins** for Continuous Deployment), **folder-based modular Terraform**, **Ansible `aws_ec2` dynamic inventory** with pre-deployment checks, and **automated health-check verification with zero-downtime rollback**.

---

## Architecture Overview

GitHub Actions is strictly responsible for **Continuous Integration** (linting, unit testing, image build checks, IaC validation, and merge gating). **Jenkins** owns **Continuous Deployment** across Staging and Production with a manual approval gate and automated rollback on health-check failure.

```mermaid
flowchart LR
    Dev["Developer Push / PR"] --> GHA["GitHub Actions (CI Only)"]

    subgraph CI["GitHub Actions CI Gates"]
        LintTest["Ruff + Pytest + py_compile"]
        DockerCI["Hadolint + Multi-Stage Build + Smoke Test"]
        TfVal["Terraform fmt & validate (stage + prod)"]
        AnsVal["ansible-lint + playbook syntax-check"]
        Gate["Dry-Run Validation Summary Gate"]
        LintTest --> Gate
        DockerCI --> Gate
        TfVal --> Gate
        AnsVal --> Gate
    end

    GHA --> CI
    Gate -->|"Merge to main"| Jenkins["Jenkins Pipeline (CD Only)"]

    subgraph CD["Jenkins CD Rollout"]
        BuildPush["1. Build & Push Versioned Image"]
        PreVal["2. Terraform Plan + Ansible --check"]
        StageDep["3. Deploy Staging (aws_ec2) + Verify"]
        Approve["4. Manual Approval Gate"]
        ProdDep["5. Deploy Production (serial: 1) + Verify/Rollback"]
        BuildPush --> PreVal --> StageDep --> Approve --> ProdDep
    end

    Jenkins --> CD
```

---

## Repository Structure

```text
cicd-validation-rollout-pipeline/
├── .github/
│   └── workflows/
│       └── ci.yml                       # GitHub Actions CI-only validation gates
├── app/
│   ├── Dockerfile                       # Multi-stage build (builder + non-root runtime + HEALTHCHECK)
│   ├── .dockerignore
│   ├── main.py                          # Flask REST API (/api/v1/health, /api/v1/info)
│   ├── requirements.txt                 # Production runtime dependencies
│   ├── requirements-dev.txt             # Test and lint dependencies
│   └── tests/
│       └── test_app.py                  # Pytest suite (health, failure simulation, metadata, 404)
├── jenkins/
│   └── Jenkinsfile                      # Declarative CD pipeline (Staging -> Gate -> Production)
├── infra/
│   ├── terraform/
│   │   ├── modules/
│   │   │   └── app_stack/               # Reusable VPC, subnets, SG, IAM role, and tagged EC2 module
│   │   ├── stage/                       # Staging environment root + S3/DynamoDB backend template
│   │   └── prod/                        # Production environment root + S3/DynamoDB backend template
│   └── ansible/
│       ├── ansible.cfg
│       ├── requirements.yml             # amazon.aws + community.docker Galaxy collections
│       ├── group_vars/
│       │   └── all.yml
│       ├── inventory/
│       │   ├── stage_aws_ec2.yml        # Dynamic inventory for tag:Environment=stage
│       │   ├── prod_aws_ec2.yml         # Dynamic inventory for tag:Environment=prod
│       │   └── local.ini                # Localhost fallback for syntax checks & local runs
│       └── playbooks/
│           ├── precheck.yml             # Disk, Docker daemon, port, and config pre-flight checks
│           ├── deploy.yml               # Rolling container swap + health verifier handoff
│           └── rollback.yml             # Restores previous known-good container tag
├── scripts/
│   ├── verify_and_rollback.py           # HTTP /api/v1/health poller + automated rollback controller
│   └── demo-rollback-local.sh           # End-to-end local Docker rollback simulation
├── docker-compose.local.yml             # Local Compose stack for running the API container
└── README.md
```

---

## Folder-Based Terraform Environment Design

Instead of sharing a single mutable state file with workspaces, environments are isolated into independent directories (`infra/terraform/stage` and `infra/terraform/prod`) backed by a shared reusable module (`infra/terraform/modules/app_stack`):

| Component | Purpose | Isolation Benefit |
| :--- | :--- | :--- |
| `modules/app_stack/` | Defines VPC, public subnets, IGW, Security Group, IAM instance profile, and EC2 nodes | Enforces identical baseline architecture across environments |
| `stage/` | `t3.small`, `1` EC2 node, `stage/terraform.tfstate` S3 key | Blast radius limited to staging; safe for automated CD tests |
| `prod/` | `t3.medium`, `2` EC2 nodes, `prod/terraform.tfstate` S3 key | Independent state lock (DynamoDB) and multi-node rolling deployments |

Every EC2 instance is tagged with `Environment` (`stage` or `prod`) and `Role=app-server` so Ansible's `amazon.aws.aws_ec2` dynamic inventory plugin discovers target nodes automatically without hardcoded IP lists.

---

## Pre-Deployment Validation Checklist

Before any container replacement occurs, `infra/ansible/playbooks/precheck.yml` enforces four runtime gates on every target host:

- [x] **Configuration Integrity:** Verifies `target_image`, `app_environment` (`local`/`stage`/`prod`), `host_port`, `app_port`, and `container_name` are defined and valid.
- [x] **Disk Capacity:** Checks `df -Pm /` has at least `min_free_disk_mb` (default `512` MB) free before pulling new image layers.
- [x] **Docker Daemon Health:** Verifies `docker info` responds cleanly and the container engine is active.
- [x] **Port Ownership:** Confirms `host_port` (`8080`) is either unbound or owned exclusively by the managed `container_name` (preventing port collisions with stray processes).

In addition, Jenkins runs `terraform plan` and `ansible-playbook playbooks/deploy.yml --check --diff` prior to the Staging deployment.

---

## Automated Health-Check & Zero-Downtime Rollback Flow

`scripts/verify_and_rollback.py` polls `/api/v1/health` and requires **both** HTTP `200` and `"status": "healthy"` in the JSON body. Setting `SIMULATE_FAILURE=true` on a release causes `/api/v1/health` to return HTTP `503` (`"status": "unhealthy"`), triggering an automatic rollback to the prior image tag recorded by `deploy.yml`.

```mermaid
flowchart TD
    Start["Deploy New Container Tag (target_image)"] --> Record["Previous Tag Saved (previous_image)"]
    Record --> Poll["Poll /api/v1/health (retries + timeout)"]
    Poll --> Check{"HTTP 200 and status == healthy?"}
    Check -->|"Yes"| Success["Mark Rollout SUCCESS (exit 0)"]
    Check -->|"No (503 / timeout)"| Rollback["Stop Failed Container & Restore previous_image"]
    Rollback --> Reverify["Re-poll /api/v1/health"]
    Reverify --> Recheck{"Recovered Container Healthy?"}
    Recheck -->|"Yes"| RolledBack["Report ROLLED_BACK (exit 1)"]
    Recheck -->|"No"| Critical["Report ROLLBACK_FAILED (exit 2)"]
```

---

## Step-by-Step Local Testing & Rollback Demo

### 1. Run Python Unit Tests

```bash
pytest -v app/tests/
```

### 2. Run the Full Local Automated Rollback Demo

This builds two local images (`v1.0.0` healthy baseline and `v1.1.0-faulty` with `SIMULATE_FAILURE=true`), launches the baseline via `docker-compose.local.yml`, simulates a broken rollout, detects the HTTP `503` failure via `scripts/verify_and_rollback.py`, automatically rolls back to `v1.0.0`, and verifies recovery:

```bash
chmod +x scripts/demo-rollback-local.sh scripts/verify_and_rollback.py
./scripts/demo-rollback-local.sh
```

> **Tip:** Pass `--keep` (`./scripts/demo-rollback-local.sh --keep`) to leave the recovered `v1.0.0` container running on port `8080`, or set `APP_PORT=18080 ./scripts/demo-rollback-local.sh` if port `8080` is already in use.

### 3. Run Standalone with Docker Compose

```bash
docker compose -f docker-compose.local.yml up -d --build
curl -s http://127.0.0.1:8080/api/v1/health | python3 -m json.tool
curl -s http://127.0.0.1:8080/api/v1/info | python3 -m json.tool
docker compose -f docker-compose.local.yml down
```

### 4. Validate Terraform & Ansible Locally

```bash
# Terraform format & offline validation
terraform fmt -check -recursive infra/terraform
terraform -chdir=infra/terraform/stage init -backend=false
terraform -chdir=infra/terraform/stage validate
terraform -chdir=infra/terraform/prod init -backend=false
terraform -chdir=infra/terraform/prod validate

# Ansible syntax & local precheck dry-run
ansible-playbook -i infra/ansible/inventory/local.ini --syntax-check \
  infra/ansible/playbooks/precheck.yml \
  infra/ansible/playbooks/deploy.yml \
  infra/ansible/playbooks/rollback.yml

ansible-playbook -i infra/ansible/inventory/local.ini \
  infra/ansible/playbooks/precheck.yml --check
```

---

## Production AWS Setup Notes

1. **Terraform State Backend:** Create an S3 bucket and DynamoDB lock table, then update `infra/terraform/{stage,prod}/backend.tf` (or pass `-backend-config` flags in Jenkins).
2. **Jenkins Credentials & Plugins:** Configure `docker-registry-credentials` (username/token) in Jenkins, ensure AWS IAM permissions allow `ec2:DescribeInstances` for Ansible `aws_ec2` dynamic inventory, and install Ansible Galaxy collections (`ansible-galaxy collection install -r infra/ansible/requirements.yml`).
3. **Production Approval Gate:** The `Manual Approval Gate (Production)` stage in `jenkins/Jenkinsfile` pauses up to 15 minutes for release-manager sign-off before rolling out to Production.
