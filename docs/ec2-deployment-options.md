# EC2 Deployment Options & GitHub Actions Setup

This guide presents the options for automating Docker deployments from GitHub Actions to your AWS EC2 instance.

---

## Deployment Options Overview

| Option | Inbound Port 22 | Secrets Required | Free-Tier Friendly | Complexity | Best For |
|---|---|---|---|---|---|
| **1. SSH via GitHub Actions (Active)** | Yes (Port 22) | SSH Key + AWS ECR | 100% Free | Low | Simple, direct, mirrors manual steps |
| **2. AWS Systems Manager (SSM)** | No (Port 22 closed) | AWS IAM + Instance ID | 100% Free | Medium | Enterprise security, zero open ports |
| **3. Self-Hosted Runner on EC2** | No (Port 22 closed) | GitHub Runner Token | Consumes EC2 RAM | Medium | Private VPCs, internal pipelines |

---

## Option 1: SSH via GitHub Actions (Configured & Recommended)

This option is pre-configured in `.github/workflows/deploy.yml`. On every push to `main`, GitHub Actions builds and pushes the image to Amazon ECR, connects to EC2 via SSH, and runs the exact deployment sequence verified in your manual tests.

### Steps to Enable:

1. **Configure EC2 Security Group (`fastapi-ec2-sg`)**:
   - Ensure inbound **SSH (Port 22)** is open from `0.0.0.0/0` (or GitHub Actions IP ranges).

2. **Add Repository Secrets in GitHub**:
   Navigate to **Settings** ➔ **Secrets and variables** ➔ **Actions** ➔ **New repository secret**:

   | Secret Name | Description | Example Value |
   |---|---|---|
   | `AWS_ACCESS_KEY_ID` | IAM User key with ECR push permissions | `AKIAIOSFODNN7EXAMPLE` |
   | `AWS_SECRET_ACCESS_KEY` | IAM User secret key | `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY` |
   | `AWS_REGION` | AWS Region of your ECR repository | `eu-north-1` |
   | `ECR_REPOSITORY` | Amazon ECR repository name | `devops-web-app` |
   | `EC2_HOST` | Public IP or Public DNS of your EC2 instance | `13.51.xxx.xxx` |
   | `EC2_SSH_KEY` | Entire private `.pem` key file | `-----BEGIN RSA PRIVATE KEY----- ...` |
   | `EC2_USERNAME` | SSH username | `ec2-user` |

3. **Verify Deployment**:
   - Push a commit to `main` (or click **Run workflow** under the **Actions** tab).
   - The workflow will build the image, push to ECR, SSH into EC2, run migrations, and launch the container on port 80.

---

## Option 2: AWS Systems Manager (SSM) Run Command

Executes deployment commands on EC2 through the AWS Systems Manager Agent without exposing SSH port 22.

### Steps:

1. **Attach SSM Policy to EC2 IAM Role**:
   - Open AWS IAM Console ➔ Roles ➔ `FastAPI-EC2-Role`.
   - Attach policy: `AmazonSSMManagedInstanceCore`.

2. **Verify SSM Agent on EC2**:
   - SSM Agent is pre-installed on Amazon Linux 2023. Verify with:
     ```bash
     sudo systemctl status amazon-ssm-agent
     ```

3. **Add GitHub Secret**:
   - `EC2_INSTANCE_ID`: Your EC2 instance ID (e.g., `i-0abcdef1234567890`).

4. **Workflow Implementation**:
   - Instead of SSH, the GitHub workflow runs:
     ```yaml
     - name: Deploy via AWS SSM
       run: |
         aws ssm send-command \
           --instance-ids "${{ secrets.EC2_INSTANCE_ID }}" \
           --document-name "AWS-RunShellScript" \
           --parameters 'commands=["bash /opt/fastapi-web-app/scripts/deploy.sh"]' \
           --region "${{ secrets.AWS_REGION }}"
     ```

---

## Option 3: GitHub Actions Self-Hosted Runner on EC2

Runs the GitHub Actions runner agent directly inside the EC2 instance. The workflow job runs locally on `runs-on: self-hosted`.

### Steps:

1. **Register Runner in GitHub**:
   - Navigate to your repository ➔ **Settings** ➔ **Actions** ➔ **Runners** ➔ **New self-hosted runner**.
   - Select **Linux** and architecture **x64**.

2. **Install Runner on EC2 via SSH**:
   ```bash
   mkdir actions-runner && cd actions-runner
   curl -o actions-runner-linux-x64.tar.gz -L https://github.com/actions/runner/releases/download/...
   tar xzf ./actions-runner-linux-x64.tar.gz
   ./config.sh --url https://github.com/YOUR_USER/YOUR_REPO --token YOUR_TOKEN
   sudo ./svc.sh install
   sudo ./svc.sh start
   ```

3. **Workflow Implementation**:
   ```yaml
   deploy:
     runs-on: self-hosted
     steps:
       - name: Deploy Container
         run: /opt/fastapi-web-app/scripts/deploy.sh
   ```

> [!NOTE]
> On `t3.micro` or `t2.micro` instances (1 vCPU, 1 GB RAM), running a continuous background runner process uses memory. Option 1 or 2 is lighter for Free-Tier instances.

---

## What the Automated Script Executes on EC2

Whether invoked via SSH (Option 1) or SSM (Option 2), the deployment script performs these steps:
1. **ECR Login**: Authenticates Docker with Amazon ECR using the instance IAM role.
2. **Fetch Config**: Pulls non-sensitive parameters from SSM (`/fastapi-app/`) and secrets from Secrets Manager (`fastapi-app/secrets`) into `.env`.
3. **Pull Docker Image**: Pulls `${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com/${ECR_REPO_NAME}:${IMAGE_TAG}`.
4. **Run Migrations**: Runs `docker run --rm --env-file .env ${IMAGE} alembic upgrade head` against RDS.
5. **Restart Container**: Stops existing container, launches new container (`-p 80:8000`).
6. **Disk Prune**: Prunes unused Docker images older than 48 hours to preserve EBS disk space.

