# Deploying FastAPI with ALB, Auto Scaling Group (ASG), and Target Group

Step-by-step AWS Management Console setup guide for transitioning from a single EC2 instance to high availability using an Application Load Balancer (ALB), Auto Scaling Group (ASG), and Target Group without CodeDeploy.

---

## Architecture Overview

```text
                  Internet
                     │
                     ▼
       Application Load Balancer (ALB)
            [Public Subnets - 2 AZs]
                     │  Port 8000
                     ▼
                Target Group
                     │
         ┌───────────┴───────────┐
         ▼                       ▼
    EC2 Instance #1         EC2 Instance #2
 [Private Subnet - AZ1]   [Private Subnet - AZ2]
         │                       │
         └───────────┬───────────┘
                     │  SSM Run Command
                     ▼
               GitHub Actions
         (OIDC Rolling Deployment)
```

- **ALB**: Deployed across 2 **Public** subnets; terminates public HTTP traffic and routes to EC2 instances on port 8000.
- **ASG**: Deploys EC2 instances across 2 **Private** subnets across Availability Zones.
- **SSM Agent**: Manages deployments securely inside private subnets without SSH or open port 22.
- **Outbound Requirement**: Private subnets must have outbound internet connectivity (via NAT Gateway or AWS VPC Endpoints) to reach SSM, ECR, S3, and Secrets Manager.

---

## Step 1 — Create Security Groups

Navigate to **VPC Console** → **Security Groups** → **Create security group**.

### 1. ALB Security Group (`fastapi-alb-sg`)
- **VPC**: Select your VPC.
- **Inbound Rules**:
  | Type | Port | Source | Description |
  |---|---|---|---|
  | HTTP | `80` | `0.0.0.0/0` | Public web traffic |
  | HTTPS | `443` | `0.0.0.0/0` | Secure web traffic (if using SSL) |
- **Outbound Rules**:
  - Keep default (All traffic) or restrict to Custom TCP `8000` pointing to `fastapi-ec2-sg`.

### 2. EC2 Security Group (`fastapi-ec2-sg`)
- **VPC**: Select your VPC.
- **Inbound Rules**:
  | Type | Port | Source | Description |
  |---|---|---|---|
  | Custom TCP | `8000` | Select `fastapi-alb-sg` | Traffic forwarded only from ALB |
- **Outbound Rules**:
  | Type | Port | Destination | Description |
  |---|---|---|---|
  | All Traffic | All | `0.0.0.0/0` | Outbound access for SSM, ECR, RDS, Secrets Manager |

### 3. Update RDS Security Group
- Open your RDS Security Group (`fastapi-rds-sg`).
- **Edit inbound rules**:
  - Add rule: **PostgreSQL** (Port `5432`) → Source: `fastapi-ec2-sg`.
  - (Delete any old single-instance EC2 IP rules).

---

## Step 2 — Configure IAM Roles

### 1. EC2 Instance Role (`FastAPI-EC2-Role`)
Navigate to **IAM Console** → **Roles** → Open or create `FastAPI-EC2-Role`.

1. **Trusted entity**: EC2 (`ec2.amazonaws.com`).
2. **Attach AWS managed policies**:
   - `AmazonSSMManagedInstanceCore`
   - `AmazonEC2ContainerRegistryReadOnly`
3. **Add inline policy** for Secrets Manager, SSM Parameter Store, and S3:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": [
           "ssm:GetParametersByPath",
           "ssm:GetParameter"
         ],
         "Resource": "arn:aws:ssm:*:*:parameter/fastapi-app/*"
       },
       {
         "Effect": "Allow",
         "Action": "secretsmanager:GetSecretValue",
         "Resource": "arn:aws:secretsmanager:*:*:secret:fastapi-app/secrets*"
       },
       {
         "Effect": "Allow",
         "Action": [
           "s3:PutObject",
           "s3:GetObject"
         ],
         "Resource": "arn:aws:s3:::*/*"
       }
     ]
   }
   ```

### 2. GitHub Actions OIDC Role (`GitHubActions-FastAPI-Role`)
Navigate to **IAM Console** → **Roles** → Open `GitHubActions-FastAPI-Role`.

Ensure the role has permission to inspect the ASG and send SSM commands to dynamically scaled instances:

1. **Attach AWS managed policy**: `AmazonEC2ContainerRegistryPowerUser`.
2. **Add or update inline policy** (`GitHubActions-SSM-ASG-Policy`):
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": [
           "autoscaling:DescribeAutoScalingGroups"
         ],
         "Resource": "*"
       },
       {
         "Effect": "Allow",
         "Action": [
           "ssm:SendCommand",
           "ssm:GetCommandInvocation"
         ],
         "Resource": [
           "arn:aws:ec2:*:*:instance/*",
           "arn:aws:ssm:*::document/AWS-RunShellScript"
         ]
       }
     ]
   }
   ```

---

## Step 3 — Create the Target Group

Navigate to **EC2 Console** → **Target groups** → **Create target group**.

1. **Target type**: Choose **Instances**.
2. **Target group name**: `fastapi-tg`.
3. **Protocol**: `HTTP`.
4. **Port**: `8000`.
5. **IP address type**: `IPv4`.
6. **VPC**: Select your application VPC.
7. **Health checks**:
   - **Health check protocol**: `HTTP`.
   - **Health check path**: `/api/health`.
8. **Advanced health check settings**:
   - **Healthy threshold**: `2`
   - **Unhealthy threshold**: `3`
   - **Timeout**: `5` seconds
   - **Interval**: `15` seconds
   - **Success codes**: `200`
9. **Register targets**: Leave blank (ASG will register instances automatically).
10. Click **Create target group**.

---

## Step 4 — Create the Application Load Balancer (ALB)

Navigate to **EC2 Console** → **Load balancers** → **Create load balancer** → **Application Load Balancer**.

1. **Basic configuration**:
   - **Load balancer name**: `fastapi-alb`.
   - **Scheme**: **Internet-facing**.
   - **IP address type**: `IPv4`.
2. **Network mapping**:
   - **VPC**: Select your VPC.
   - **Mappings**: Select both Availability Zones and assign your **2 Public Subnets** (one per AZ).
3. **Security groups**:
   - Select `fastapi-alb-sg`.
   - Remove `default` security group.
4. **Listeners and routing**:
   - **Protocol**: `HTTP`
   - **Port**: `80`
   - **Default action**: Forward to `fastapi-tg`.
5. Click **Create load balancer**.
6. Copy the **DNS name** (e.g., `fastapi-alb-123456789.eu-north-1.elb.amazonaws.com`).

---

## Step 5 — Create the EC2 Launch Template

Navigate to **EC2 Console** → **Launch templates** → **Create launch template**.

1. **Launch template name**: `fastapi-launch-template`.
2. **Template version description**: `Initial template for FastAPI ASG`.
3. **Application and OS Images (Amazon Machine Image)**:
   - Select **Amazon Linux 2023 AMI** (64-bit x86).
4. **Instance type**: `t3.micro` or `t3.small`.
5. **Key pair**: **Don't include in launch template** (SSM manages access).
6. **Network settings**:
   - **Subnet**: Do not specify in template.
   - **Firewall (Security groups)**: Select `fastapi-ec2-sg`.
7. **Advanced details**:
   - **IAM instance profile**: Select `FastAPI-EC2-Role`.
   - **User data** (expand and paste the following script):

```bash
#!/bin/bash
set -euxo pipefail

# 1. Install Docker & AWS CLI tools
dnf update -y
dnf install -y docker jq
systemctl enable --now docker
systemctl enable --now amazon-ssm-agent
usermod -aG docker ec2-user

# 2. AWS Region & ECR Registry discovery (IMDSv2 compatible)
TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 21600" || true)
if [ -n "$TOKEN" ]; then
  AWS_REGION=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/placement/region || echo "eu-north-1")
else
  AWS_REGION="eu-north-1"
fi

ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_REPO_NAME="devops-web-app"
ECR_REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
IMAGE="${ECR_REGISTRY}/${ECR_REPO_NAME}:latest"

# 3. Docker ECR login
aws ecr get-login-password --region "${AWS_REGION}" \
  | docker login --username AWS --password-stdin "${ECR_REGISTRY}"

# 4. Pull config
ENV_FILE="/root/.env"
aws ssm get-parameters-by-path \
  --path "/fastapi-app/" --recursive --with-decryption \
  --region "${AWS_REGION}" \
  --query "Parameters[*].[Name,Value]" --output text | while IFS=$'\t' read -r name val; do
    echo "$(basename "$name")=$val" >> "$ENV_FILE"
done

SECRET_JSON=$(aws secretsmanager get-secret-value \
  --secret-id "fastapi-app/secrets" --region "${AWS_REGION}" \
  --query "SecretString" --output text)
python3 -c "import sys, json; [print(f'{k}={v}') for k, v in json.loads(sys.argv[1]).items()]" "$SECRET_JSON" >> "$ENV_FILE"
chmod 600 "$ENV_FILE"

# 5. Pull & start container
docker pull "$IMAGE"
docker run -d \
  --name fastapi-app \
  --restart always \
  -p 8000:8000 \
  --env-file "$ENV_FILE" \
  "$IMAGE"
```

8. Click **Create launch template**.

---

## Step 6 — Create the Auto Scaling Group (ASG)

Navigate to **EC2 Console** → **Auto Scaling Groups** → **Create Auto Scaling group**.

1. **Step 1: Choose launch template**:
   - **Auto Scaling group name**: `fastapi-asg`.
   - **Launch template**: Select `fastapi-launch-template`.
   - **Version**: `Default (1)`.
   - Click **Next**.
2. **Step 2: Choose instance launch options**:
   - **VPC**: Select your VPC.
   - **Availability Zones and subnets**: Select your **2 Private Subnets** (one in each AZ).
   - Click **Next**.
3. **Step 3: Configure advanced options**:
   - **Load balancing**: Select **Attach to an existing load balancer**.
   - **Choose from your load balancer target groups**: Select `fastapi-tg`.
   - **Health checks**:
     - Turn on **Elastic Load Balancing health checks** (replaces EC2 instances if ALB reports them unhealthy).
     - **Health check grace period**: `300` seconds.
   - Click **Next**.
4. **Step 4: Configure group size and scaling**:
   - **Desired capacity**: `2`
   - **Minimum capacity**: `2`
   - **Maximum capacity**: `4`
   - **Scaling policies**: Optional (Target tracking: Average CPU utilization at 70%).
   - Click **Next**.
5. **Step 5: Add notifications / Tags**:
   - Add Tag: Key = `Name`, Value = `fastapi-asg-instance` (tag new instances).
6. Click **Next** → Review → Click **Create Auto Scaling group**.

---

## Step 7 — Update GitHub Actions Configuration

1. In your GitHub repository, open **Settings** → **Secrets and variables** → **Actions**.
2. Under **Variables**, add or update:
   - Name: `ASG_NAME`
   - Value: `fastapi-asg`
3. Verify your existing variables:
   - `AWS_ROLE_ARN`: Your GitHub Actions OIDC role ARN
   - `AWS_REGION`: e.g. `eu-north-1`
   - `ECR_REPOSITORY`: e.g. `devops-web-app`

---

## Step 8 — Verification

1. **Target Group Health**:
   - Go to **EC2 Console** → **Target groups** → `fastapi-tg` → **Targets**.
   - Confirm 2 instances show as **Healthy** on port `8000`.
2. **ALB End-to-End Test**:
   - In your browser or terminal, open the ALB DNS endpoint:
     ```bash
     curl http://<ALB-DNS-NAME>/api/health
     ```
   - Expected response:
     ```json
     {"status":"ok","database":"connected","environment":"production"}
     ```
3. **Deployment Test**:
   - Push a commit to `main` or trigger **Actions** → **CI/CD** manually.
   - The workflow will:
     1. Build and push Docker image tagged with commit SHA and `:latest`.
     2. Query the ASG for healthy InService instances.
     3. Run Alembic migrations **once** on the first instance.
     4. Perform a zero-downtime rolling update across all instances.

