Here are the exact commands to run inside your EC2 instance via SSH to fetch the configuration, pull your image from ECR, and start the app:

### 1. SSH into the EC2 Instance
```bash
ssh -i your-key.pem ec2-user@<YOUR_EC2_PUBLIC_IP>
```

---

### 2. Install & Start Docker (if not already installed)
```bash
sudo dnf install -y docker
sudo systemctl enable --now docker
sudo usermod -aG docker ec2-user
newgrp docker
```

---

### 3. Authenticate Docker with Amazon ECR
Set your region and Account ID (or let the AWS CLI detect them):
```bash
AWS_REGION="eu-north-1"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_REPO_NAME="devops-web-app"
ECR_IMAGE="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${ECR_REPO_NAME}:latest"

# Login using the EC2 IAM Role
aws ecr get-login-password --region ${AWS_REGION} | docker login --username AWS --password-stdin ${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com
```

---

### 4. Fetch Configuration into `.env` (SSM + Secrets Manager)
```bash
# Clean up any old env file
rm -f .env

# Pull non-sensitive params from SSM Parameter Store
aws ssm get-parameters-by-path \
  --path "/fastapi-app/" \
  --recursive \
  --with-decryption \
  --region ${AWS_REGION} \
  --query "Parameters[*].[Name,Value]" \
  --output text | while IFS=$'\t' read -r name val; do
    echo "$(basename "$name")=$val" >> .env
done

# Pull sensitive secrets from Secrets Manager
aws secretsmanager get-secret-value \
  --secret-id "fastapi-app/secrets" \
  --region ${AWS_REGION} \
  --query "SecretString" \
  --output text | python3 -c '
import sys, json
data = json.loads(sys.stdin.read())
for k, v in data.items():
    print(f"{k}={v}")
' >> .env

chmod 600 .env
```

---

### 5. Pull & Run the Container
```bash
# Pull the latest image from ECR
docker pull ${ECR_IMAGE}

# Stop old container if running
docker stop fastapi-app 2>/dev/null || true
docker rm -f fastapi-app 2>/dev/null || true

# Run database migrations against RDS
docker run --rm --env-file .env ${ECR_IMAGE} alembic upgrade head

# Run the web application on port 80
docker run -d \
  --name fastapi-app \
  --restart always \
  -p 80:8000 \
  --env-file .env \
  ${ECR_IMAGE}
```

---

### 6. Verify Container Status & Logs
```bash
docker ps
docker logs -f fastapi-app
```

Then visit `http://<YOUR_EC2_PUBLIC_IP>` in your browser.