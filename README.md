# FastAPI AWS Cloud Deployment Showcase

A high-performance asynchronous web application built with **FastAPI**, **SQLAlchemy (Async)**, **Alembic**, and **asyncpg**, designed as an end-to-end production architecture showcase for AWS Cloud services with **100% Free-Tier compliant CI/CD**:

- **GitHub Actions**: Fully automated CI/CD pipeline triggered on push to `main` (builds Docker, pushes to ECR, and deploys to EC2).
- **Amazon ECR**: Elastic Container Registry hosting versioned application Docker images.
- **Amazon EC2**: Virtual server running Dockerized FastAPI behind an IAM Instance Role.
- **AWS Secrets Manager**: Secure storage for sensitive production credentials (`DATABASE_URL`, `SECRET_KEY`).
- **AWS Systems Manager (SSM) Parameter Store**: Non-sensitive application configuration parameters.
- **AWS RDS (PostgreSQL)**: Managed relational database connected via `asyncpg` and SQLAlchemy async sessions.
- **Amazon S3 (Presigned URLs)**: Private object storage for media assets with AWS SigV4 presigned URLs for secure viewing and direct uploading.
- **Amazon CloudFront (CDN)**: Global low-latency CDN caching and delivering images stored in S3.

---

## Architecture Flow

```
                        ┌────────────────────────────────────────────────────────┐
                        │                 GitHub Actions CI/CD                  │
                        │  Push main ──► Build Docker ──► ECR ──► SSH to EC2    │
                        └────────────────────────┬───────────────────────────────┘
                                                 ▼
      [ User Browser ]                   [ Amazon EC2 ]
      (HTML5/CSS3/JS)               FastAPI Backend (Docker)
             │                                   │
             │           IAM Role Fetch:         ├──► [ AWS Secrets Manager ] (DATABASE_URL, SECRET_KEY)
             │                                   ├──► [ AWS SSM Parameter Store ] (S3, CDN, Port, etc.)
             ├─────── Auth & API Calls ──────────┼──► [ AWS RDS PostgreSQL ]
             │                                   │      (Users & Media tables)
             ├─────── S3 Presigned URLs ─────────┼──► [ Amazon S3 Bucket ]
             │        (Direct & Secure GET/PUT)  │      (Private Media Assets)
             │                                   │
             └──────── View Images via CDN ──────┴──► [ AWS CloudFront CDN ]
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
3. **Deploy Job (SSH to EC2)**:
   - Connects to your EC2 instance securely via SSH using `appleboy/ssh-action`.
   - Authenticates Docker with Amazon ECR using the EC2 instance's IAM Role.
   - Pulls updated environment configuration dynamically from SSM Parameter Store and Secrets Manager.
   - Pulls the newly built Docker image from ECR.
   - Stops and cleans up the previous container.
   - Runs Alembic database migrations against RDS: `docker run --rm --env-file .env <IMAGE> alembic upgrade head`.
   - Launches the new container on port 80: `docker run -d --name fastapi-app --restart always -p 80:8000 --env-file .env <IMAGE>`.
   - Automatically prunes dangling images older than 48 hours to preserve Free-Tier EBS disk space.

### Required GitHub Repository Secrets:
Configure these under **Settings** ➔ **Secrets and variables** ➔ **Actions**:

| Secret Name | Description | Example Value |
|---|---|---|
| `AWS_ACCESS_KEY_ID` | IAM User key with ECR push permissions | `AKIAIOSFODNN7EXAMPLE` |
| `AWS_SECRET_ACCESS_KEY` | IAM User secret key | `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY` |
| `AWS_REGION` | AWS Region of your ECR repository | `eu-north-1` |
| `ECR_REPOSITORY` | Amazon ECR repository name | `devops-web-app` |
| `EC2_HOST` | Public IP or DNS of EC2 instance | `13.51.xxx.xxx` |
| `EC2_SSH_KEY` | Private SSH key contents (`.pem`) | `-----BEGIN RSA PRIVATE KEY----- ...` |
| `EC2_USERNAME` | SSH user | `ec2-user` |

For an in-depth breakdown of all deployment options (SSH, SSM Run Command, Self-Hosted Runner), see [docs/ec2-deployment-options.md](file:///home/mohamed/workspace/fastapi_workspace/fastapi-web-app/docs/ec2-deployment-options.md).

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
