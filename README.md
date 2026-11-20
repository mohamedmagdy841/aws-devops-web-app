# FastAPI AWS Cloud Deployment Showcase

A high-performance asynchronous web application built with **FastAPI**, **SQLAlchemy (Async)**, **Alembic**, and **asyncpg**, designed as an end-to-end test case and demonstration for AWS Cloud services:

- **AWS CodeCommit**: Git source repository.
- **AWS CodeBuild**: Automated multi-stage Docker build and test (`buildspec.yml`).
- **AWS ECR**: Amazon Elastic Container Registry hosting the container image.
- **AWS CodeDeploy & CodePipeline**: Continuous integration and deployment orchestration (`appspec.yml`).
- **AWS RDS (PostgreSQL)**: Fully managed relational database using `asyncpg` and SQLAlchemy async sessions.
- **Amazon S3**: Scalable object storage for uploaded media assets.
- **Amazon CloudFront (CDN)**: Global low-latency CDN caching and delivering images stored in S3.

---

## Architecture Overview

```
                        ┌──────────────────────────────────────────────────┐
                        │             AWS CodePipeline                    │
                        │  CodeCommit ──► CodeBuild ──► ECR ──► CodeDeploy│
                        └───────────────────────┬──────────────────────────┘
                                                ▼
     [ User Browser ]                     [ ECS / EC2 ]
     (HTML5/CSS3/JS)               FastAPI Backend (Docker)
            │                                   │
            ├─────── Auth & Metadata API ───────┼──► [ AWS RDS PostgreSQL ]
            │                                   │      (Users & Media tables)
            │                                   │
            │                                   └──► [ Amazon S3 Bucket ]
            │                                          (Raw Media Assets)
            │                                                  │
            └──────── View Images via Cached CDN ──────────────┤
                                                               ▼
                                                     [ AWS CloudFront CDN ]
```

---

## Features

1. **Modern Security & Authentication**:
   - **Argon2id** password hashing (`argon2-cffi`).
   - **JWT Tokens** (`PyJWT`) stored securely inside **`httpOnly`**, `SameSite=Lax` cookies to prevent XSS.
   - CLI script (`scripts/create_admin.py`) for creating admin users.
2. **Media Storage & CloudFront CDN Integration**:
   - Upload images directly to S3.
   - Database stores both the direct **S3 URL** and the **CloudFront CDN URL**.
   - Frontend displays the assets with real-time status badges and links to both CDN and S3.
   - Graceful local fallback for instant local testing before AWS resources are created.
3. **Async Database with RDS PostgreSQL**:
   - Fully asynchronous queries using SQLAlchemy 2.0 `select()` and `asyncpg`.
   - Migration management using **Alembic**.
4. **AWS Deployment Artifacts**:
   - `Dockerfile`: Production-ready multi-stage build.
   - `docker-compose.yml`: Local PostgreSQL + FastAPI orchestration.
   - `buildspec.yml`: AWS CodeBuild instructions to build, tag, and push Docker images to AWS ECR.
   - `appspec.yml`: AWS CodeDeploy specification.

---

## Quickstart

### 1. Environment Configuration

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Adjust variables as needed:
```ini
APP_ENV=development
DEBUG=true
SECRET_KEY=generate-a-secure-32-byte-hex-string
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/app_db

# AWS Configuration (When your AWS resources are created)
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=your-key
AWS_SECRET_ACCESS_KEY=your-secret
AWS_S3_BUCKET_NAME=your-bucket-name
CDN_DOMAIN=https://d111111abcdef8.cloudfront.net
```

### 2. Local Setup with Python Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Run Database Migrations

Apply Alembic migrations to your database (local or RDS):

```bash
alembic upgrade head
```

### 4. Create an Admin User

Run the CLI script to create your administrator account:

```bash
python scripts/create_admin.py
```
Or with CLI flags:
```bash
python scripts/create_admin.py --username admin --email admin@example.com --password adminpassword
```

### 5. Start the Web Server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open your browser at:
- **Dashboard & Gallery**: [http://localhost:8000/](http://localhost:8000/)
- **Sign In**: [http://localhost:8000/login](http://localhost:8000/login)
- **Interactive API Docs**: [http://localhost:8000/api/docs](http://localhost:8000/api/docs)
- **Health Check**: [http://localhost:8000/api/health](http://localhost:8000/api/health)

---

## Running with Docker & Local Compose

```bash
# Build and run Postgres and FastAPI containers together
docker compose up --build
```

---

## AWS Cloud Deployment Steps

### 1. AWS RDS (PostgreSQL)
1. Launch an Amazon RDS PostgreSQL instance.
2. In the RDS Security Group, allow inbound traffic on port 5432 from your ECS/EC2 Security Group.
3. Update `DATABASE_URL` in `.env` or AWS Secrets Manager:
   `postgresql+asyncpg://<db_user>:<db_pass>@<rds-endpoint>:5432/<db_name>`

### 2. Amazon S3 & CloudFront CDN
1. Create an S3 bucket (e.g. `my-app-media-bucket`).
2. Create a CloudFront Distribution pointing to your S3 bucket as origin with Origin Access Control (OAC).
3. Set `AWS_S3_BUCKET_NAME` and `CDN_DOMAIN` in `.env`.

### 3. AWS ECR
1. Create an ECR repository named `fastapi-app`.
2. CodeBuild will authenticate and push the Docker container directly.

### 4. AWS CodePipeline (CodeCommit ➔ CodeBuild ➔ CodeDeploy)
1. **Source Stage**: AWS CodeCommit repository.
2. **Build Stage**: AWS CodeBuild uses `buildspec.yml` to build the Docker image and push to ECR.
3. **Deploy Stage**: AWS CodeDeploy / ECS deploys the new image revision using `imagedefinitions.json`.

