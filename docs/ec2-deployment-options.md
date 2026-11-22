# CI/CD: GitHub OIDC + AWS SSM Deployment

GitHub Actions authenticates to AWS via **OIDC** (no long-lived access keys) and deploys to EC2 via **SSM Run Command** (no open port 22).

---

## Architecture

```
GitHub Actions
  │  OIDC token (no secrets)
  ▼
AWS IAM (assumes GitHub OIDC role)
  │
  ├─► ECR  — push Docker image
  │
  └─► SSM Run Command ──► EC2 (SSM Agent)
                              │  EC2 IAM role
                              └─► ECR pull + docker compose up
```

---

## Step 1 — Create the GitHub OIDC Identity Provider in AWS

1. Open **IAM Console** → **Identity providers** → **Add provider**.
2. Select **OpenID Connect**.
3. Set:
   - **Provider URL**: `https://token.actions.githubusercontent.com`
   - **Audience**: `sts.amazonaws.com`
4. Click **Get thumbprint** → **Add provider**.

---

## Step 2 — Create the GitHub Actions IAM Role

1. **IAM Console** → **Roles** → **Create role**.
2. **Trusted entity type**: Web identity.
3. **Identity provider**: `token.actions.githubusercontent.com`.
4. **Audience**: `sts.amazonaws.com`.
5. Add a **condition** to restrict to your repo:
   - Key: `token.actions.githubusercontent.com:sub`
   - Condition: `StringLike`
   - Value: `repo:YOUR_GITHUB_USERNAME/YOUR_REPO_NAME:*`
6. Name the role: `GitHubActions-FastAPI-Role`.

### Attach these policies to the role:

| Policy | Why |
|---|---|
| `AmazonEC2ContainerRegistryPowerUser` | Build & push images to ECR |
| `AmazonSSMFullAccess` *(or inline below)* | Send SSM Run Commands to EC2 |

**Recommended: use this minimal inline policy instead of `AmazonSSMFullAccess`:**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ssm:SendCommand",
        "ssm:GetCommandInvocation"
      ],
      "Resource": [
        "arn:aws:ec2:YOUR_REGION:YOUR_ACCOUNT_ID:instance/YOUR_EC2_INSTANCE_ID",
        "arn:aws:ssm:*:*:document/AWS-RunShellScript"
      ]
    }
  ]
}
```

> [!NOTE]
> Copy the **Role ARN** (e.g. `arn:aws:iam::123456789012:role/GitHubActions-FastAPI-Role`) — you'll need it as a GitHub secret.

---

## Step 3 — Set Up the EC2 IAM Role for SSM + ECR

Your EC2 instance needs its own IAM role to receive SSM commands and pull from ECR.

1. **IAM Console** → **Roles** → open `FastAPI-EC2-Role` (or create one if it doesn't exist).
2. Attach these policies:

| Policy | Why |
|---|---|
| `AmazonSSMManagedInstanceCore` | Allows SSM Agent to receive commands |
| `AmazonEC2ContainerRegistryReadOnly` | Allows EC2 to pull images from ECR |

3. If EC2 doesn't have an IAM role attached yet:
   - **EC2 Console** → select your instance → **Actions** → **Security** → **Modify IAM role** → attach `FastAPI-EC2-Role`.

---

## Step 4 — Install & Verify SSM Agent on EC2

SSM Agent is pre-installed on Amazon Linux 2023. Just verify it's running:

```bash
sudo systemctl status amazon-ssm-agent
# If not running:
sudo systemctl enable amazon-ssm-agent --now
```

Verify your instance appears as managed:
- **Systems Manager Console** → **Fleet Manager** → your instance should show as **Online**.

> [!IMPORTANT]
> If the instance doesn't appear in Fleet Manager, the EC2 IAM role is missing `AmazonSSMManagedInstanceCore` or the SSM Agent is not running.

---

## Step 5 — Close Port 22

1. **EC2 Console** → **Security Groups** → `fastapi-ec2-sg`.
2. **Inbound rules** → delete the **SSH (Port 22)** rule.

SSM connects through the AWS API — no inbound ports needed.

---

## Step 6 — Add GitHub Repository Secrets

**Settings** → **Secrets and variables** → **Actions** → **New repository secret**:

| Secret | Value |
|---|---|
| `AWS_ROLE_ARN` | `arn:aws:iam::YOUR_ACCOUNT_ID:role/GitHubActions-FastAPI-Role` |
| `AWS_REGION` | `eu-north-1` |
| `ECR_REPOSITORY` | `devops-web-app` |
| `EC2_INSTANCE_ID` | `i-0abcdef1234567890` |

> [!NOTE]
> No `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `.pem` key, or EC2 IP needed anymore.

---

## What the Deployment Script Does on EC2

The SSM command triggers `/opt/fastapi-web-app/scripts/deploy.sh` which:

1. **ECR Login** — authenticates Docker using the EC2 IAM role (no keys).
2. **Fetch config** — pulls params from SSM Parameter Store + Secrets Manager into `.env`.
3. **Pull image** — pulls the new image tag from ECR.
4. **Migrate** — runs `alembic upgrade head` via `docker run --rm`.
5. **Restart** — stops old container, starts new one on port 80.
6. **Prune** — removes Docker images older than 48h to save disk.
