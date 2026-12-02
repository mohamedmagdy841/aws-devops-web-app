# FastAPI AWS Cloud Deployment Showcase

A high-performance asynchronous web application built with **FastAPI**, **SQLAlchemy (Async)**, **Alembic**, and **asyncpg**, designed as an end-to-end production architecture showcase for AWS Cloud services with **100% Free-Tier compliant CI/CD**:

- **GitHub Actions**: Fully automated CI/CD pipeline triggered on push to `main` (builds Docker, pushes to ECR, and deploys to EC2).
- **Amazon ECR**: Elastic Container Registry hosting versioned application Docker images.
- **Amazon EC2 Auto Scaling Group**: FastAPI instances run in public subnets behind the public Application Load Balancer. The app security group accepts application traffic only from the ALB; instances have no SSH ingress and are managed through SSM.
- **Application Load Balancer**: Public HTTP/HTTPS entry point that forwards requests to the EC2 Auto Scaling Group.
- **AWS Secrets Manager**: Secure storage for sensitive production credentials (`DATABASE_URL`, `SECRET_KEY`).
- **AWS Systems Manager (SSM) Parameter Store**: Non-sensitive application configuration parameters.
- **AWS RDS (PostgreSQL)**: Managed database in private subnets, connected to the application instances via `asyncpg` and SQLAlchemy async sessions.
- **Amazon S3 (Presigned URLs)**: Private object storage for media assets with AWS SigV4 presigned URLs for secure viewing and direct uploading.
- **Amazon CloudFront (CDN)**: Global low-latency CDN caching and delivering images stored in S3.

---

## Architecture Flow

```
                        ┌────────────────────────────────────────────────────────┐
                        ┌───────────────────────────────────────────────┐
                        │            GitHub Actions CI/CD               │
                        │ Push main ─► Build ─► ECR ─► SSM Run Command  │
                        └──────────────────────┬────────────────────────┘
                                               │ OIDC / SSM
                                               ▼
      [ User Browser ] ──► [ Public ALB ] ──► [ EC2 ASG in public subnets ]
                                  │                     │
                                  │                     ├──► [ Secrets Manager ]
                                  │                     ├──► [ SSM Parameter Store ]
                                  │                     ├──► [ Private RDS PostgreSQL ]
                                  │                     └──► [ Private S3 media bucket ]
                                  └──► [ CloudFront CDN ]
```

---

## Configuration Reference: Secrets Manager & Parameter Store

### 1. AWS Secrets Manager (Sensitive Configuration)
**Secret Name**: `fastapi-app/secrets` (Key/Value pairs)

| Key | Description | Example Value |
|---|---|---|
| `DATABASE_URL` | RDS PostgreSQL connection string | `postgresql+asyncpg://postgres:YourPassword@mydb.xxx.eu-north-1.rds.amazonaws.com:5432/app_db` |
| `SECRET_KEY` | JWT signing secret key (32+ chars) | `e4b3c8f92a104f7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b` |

#### Create with AWS CLI:
```bash
aws secretsmanager create-secret \
  --name "fastapi-app/secrets" \
  --description "Sensitive credentials for FastAPI web app" \
  --secret-string '{"DATABASE_URL":"postgresql+asyncpg://postgres:<PASSWORD>@<RDS_ENDPOINT>:5432/app_db","SECRET_KEY":"<GENERATE_SECRET_KEY>"}'
```

---

### 2. AWS Systems Manager Parameter Store (Non-Sensitive Configuration)
**Hierarchy Prefix**: `/fastapi-app/` (Type: `String`)

| Parameter Name | Description | Example Value |
|---|---|---|
| `/fastapi-app/APP_ENV` | Environment mode | `production` |
| `/fastapi-app/DEBUG` | FastAPI debug mode | `false` |
| `/fastapi-app/PORT` | Container internal port | `8000` |
| `/fastapi-app/AWS_REGION` | AWS Region | `eu-north-1` |
| `/fastapi-app/AWS_S3_BUCKET_NAME` | Media storage S3 bucket | `my-fastapi-media-bucket` |
| `/fastapi-app/CDN_DOMAIN` | CloudFront Distribution URL | `https://d111111abcdef8.cloudfront.net` |
| `/fastapi-app/ALGORITHM` | JWT token algorithm | `HS256` |
| `/fastapi-app/ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime in minutes | `1440` |

#### Create with AWS CLI:
```bash
aws ssm put-parameter --name "/fastapi-app/APP_ENV" --value "production" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/DEBUG" --value "false" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/PORT" --value "8000" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/AWS_REGION" --value "eu-north-1" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/AWS_S3_BUCKET_NAME" --value "<YOUR_BUCKET_NAME>" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/CDN_DOMAIN" --value "https://<YOUR_DISTRIBUTION_ID>.cloudfront.net" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/ALGORITHM" --value "HS256" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/ACCESS_TOKEN_EXPIRE_MINUTES" --value "1440" --type "String" --overwrite
```

---

## Automated CI/CD Workflow (GitHub Actions)

The deployment pipeline is fully automated in [deploy.yml](file:///.github/workflows/deploy.yml).

### Workflow Sequence:
1. **Trigger**: Developer pushes code to the `main` branch (or triggers `workflow_dispatch`).
2. **Build Job (`ubuntu-latest`)**:
   - Checks out the repository.
   - Logs into Amazon ECR via `aws-actions/amazon-ecr-login`.
   - Builds the multi-stage Docker container and tags it with both the commit SHA and `latest`.
   - Pushes both image tags to Amazon ECR.
3. **Deploy Job (SSM Run Command)**:
   - Assumes the AWS deployment role through GitHub OIDC.
   - Finds the in-service EC2 instances using the `ASG_NAME` repository variable.
   - Sends migration and deployment commands through SSM; no inbound SSH or EC2 SSH key is needed.
   - Each instance uses its IAM role to pull the image from ECR and read runtime settings from Parameter Store and Secrets Manager.

### Required GitHub Repository Variables:
Configure these under **Settings** ➔ **Secrets and variables** ➔ **Actions**:

| Variable | Description | Example Value |
|---|---|---|
| `AWS_ROLE_ARN` | Terraform-managed GitHub OIDC role ARN | `arn:aws:iam::123456789012:role/terraform-demo-dev-github-actions` |
| `AWS_REGION` | AWS Region of your ECR repository | `eu-north-1` |
| `ECR_REPOSITORY` | Amazon ECR repository name | `devops-web-app` |
| `ASG_NAME` | Terraform output naming the application Auto Scaling Group | `terraform-demo-dev-app-asg` |

For deployment details, see [docs/ec2-deployment-options.md](docs/ec2-deployment-options.md).

---

## Amazon S3 Presigned URLs (Security Best Practice)

To adhere to AWS cloud security standards:
- **Block All Public Access** is enabled on the Amazon S3 bucket. The bucket contains no public policies or ACLs.
- **Presigned GET URLs**: When images are fetched via `/api/media` or uploaded, the backend generates an AWS SigV4 signed URL with a default 1-hour expiration. Only authenticated requests can view or download private objects.
- **Presigned PUT URLs**: The backend provides `/api/media/presigned-upload-url` allowing frontend clients to upload directly to Amazon S3, eliminating file transfer bottlenecks through the EC2 FastAPI server.
- **CloudFront CDN Integration**: When `CDN_DOMAIN` is configured, client views route through edge cache; when CDN is disabled, media links dynamically fall back to the secure presigned S3 URL.

---

## EC2 IAM Instance Role Requirements

Your EC2 instance profile (`FastAPI-EC2-Role`) requires permissions to access:
- **Amazon ECR**: `ecr:GetAuthorizationToken`, `ecr:BatchCheckLayerAvailability`, `ecr:GetDownloadUrlForLayer`, `ecr:BatchGetImage`
- **Amazon S3**: `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject` for your media bucket
- **AWS SSM**: `ssm:GetParametersByPath`, `ssm:GetParameter`
- **AWS Secrets Manager**: `secretsmanager:GetSecretValue`

> [!NOTE]
> All authentication on EC2 is handled automatically via IAM Instance Roles. No hardcoded credentials or external agents are needed.
