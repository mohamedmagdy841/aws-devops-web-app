# FastAPI AWS Cloud Deployment Showcase

A high-performance asynchronous web application built with **FastAPI**, **SQLAlchemy (Async)**, **Alembic**, and **asyncpg**, designed as an end-to-end test case and demonstration for AWS Cloud services:

- **GitHub**: Source code repository integrated with AWS CodePipeline.
- **AWS CodeBuild**: Automated multi-stage Docker build and push to Amazon ECR (`buildspec.yml`).
- **Amazon ECR**: Elastic Container Registry hosting the application Docker image.
- **AWS CodeDeploy**: Pulls image directly from ECR and orchestrates container deployments on EC2 (`appspec.yml`).
- **AWS CodePipeline**: Fully automated CI/CD pipeline (GitHub ➔ CodeBuild ➔ CodeDeploy).
- **AWS Secrets Manager**: Secure storage for sensitive secrets (`DATABASE_URL`, `SECRET_KEY`).
- **AWS Systems Manager (SSM) Parameter Store**: Non-sensitive application configuration.
- **AWS RDS (PostgreSQL)**: Managed relational database connected via `asyncpg` and SQLAlchemy async sessions.
- **Amazon S3**: Scalable object storage for uploaded media assets.
- **Amazon CloudFront (CDN)**: Global low-latency CDN caching and delivering images stored in S3.

---

## Architecture Flow

```
                        ┌────────────────────────────────────────────────────────┐
                        │                 AWS CodePipeline                      │
                        │  GitHub ──► CodeBuild (ECR) ──► CodeDeploy (EC2)       │
                        └────────────────────────┬───────────────────────────────┘
                                                 ▼
      [ User Browser ]                   [ Amazon EC2 ]
      (HTML5/CSS3/JS)               FastAPI Backend (Docker)
             │                                   │
             │           IAM Role Fetch:         ├──► [ AWS Secrets Manager ] (DATABASE_URL, SECRET_KEY)
             │                                   ├──► [ AWS SSM Parameter Store ] (S3, CDN, Port, etc.)
             ├─────── Auth & API Calls ──────────┼──► [ AWS RDS PostgreSQL ]
             │                                   │      (Users & Media tables)
             │                                   └──► [ Amazon S3 Bucket ]
             │                                          (Raw Media Assets)
             │                                                  │
             └──────── View Images via Cached CDN ──────────────┤
                                                                ▼
                                                      [ AWS CloudFront CDN ]
```

---

## Configuration Reference: Secrets Manager & Parameter Store

### 1. AWS Secrets Manager (Sensitive Configuration)
**Secret Name**: `fastapi-app/secrets` (Key/Value pairs)

| Key | Description | Example Value |
|---|---|---|
| `DATABASE_URL` | RDS PostgreSQL connection string | `postgresql+asyncpg://postgres:YourPassword@mydb.xxx.us-east-1.rds.amazonaws.com:5432/app_db` |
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
| `/fastapi-app/AWS_REGION` | AWS Region | `us-east-1` |
| `/fastapi-app/AWS_S3_BUCKET_NAME` | Media storage S3 bucket | `my-fastapi-media-bucket` |
| `/fastapi-app/CDN_DOMAIN` | CloudFront Distribution URL | `https://d111111abcdef8.cloudfront.net` |
| `/fastapi-app/ALGORITHM` | JWT token algorithm | `HS256` |
| `/fastapi-app/ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime in minutes | `1440` |

#### Create with AWS CLI:
```bash
aws ssm put-parameter --name "/fastapi-app/APP_ENV" --value "production" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/DEBUG" --value "false" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/PORT" --value "8000" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/AWS_REGION" --value "us-east-1" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/AWS_S3_BUCKET_NAME" --value "<YOUR_BUCKET_NAME>" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/CDN_DOMAIN" --value "https://<YOUR_DISTRIBUTION_ID>.cloudfront.net" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/ALGORITHM" --value "HS256" --type "String" --overwrite
aws ssm put-parameter --name "/fastapi-app/ACCESS_TOKEN_EXPIRE_MINUTES" --value "1440" --type "String" --overwrite
```

---

## Deployment Workflow (GitHub ➔ CodePipeline ➔ CodeDeploy)

1. **GitHub**: Push your code to your GitHub repository `main` branch.
2. **CodePipeline**:
   - **Source**: Connected to GitHub via AWS CodeStar Connection.
   - **Build**: AWS CodeBuild runs `buildspec.yml`:
     - Builds Docker image and tags with commit SHA.
     - Pushes image to Amazon ECR.
     - Generates `image_info.env` and emits deployment revision artifact containing `appspec.yml`, `scripts/`, and `image_info.env`.
   - **Deploy**: AWS CodeDeploy unpacks the revision on your EC2 instance:
     - `stop_server.sh`: Gracefully stops and cleans up existing container.
     - `start_server.sh`:
       - Automatically queries **SSM Parameter Store** (`/fastapi-app/`) and **Secrets Manager** (`fastapi-app/secrets`) via the EC2 IAM Role.
       - Authenticates Docker to ECR.
       - Pulls the Docker image directly from ECR.
       - Runs Alembic database migrations (`alembic upgrade head`).
       - Starts the application container (`-p 80:8000`).

---

## EC2 IAM Role Requirements

Your EC2 instance profile needs an IAM Policy granting access to:
- **ECR**: `ecr:GetAuthorizationToken`, `ecr:BatchCheckLayerAvailability`, `ecr:GetDownloadUrlForLayer`, `ecr:BatchGetImage`
- **S3**: `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject` for your media bucket
- **SSM**: `ssm:GetParametersByPath`, `ssm:GetParameter`
- **Secrets Manager**: `secretsmanager:GetSecretValue`
- **CodeDeploy**: AWS managed policy `AWSCodeDeployRole` (for CodeDeploy service) / CodeDeploy agent on EC2.
