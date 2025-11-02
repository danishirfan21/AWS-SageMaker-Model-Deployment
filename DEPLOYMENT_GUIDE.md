# Deployment Guide

Step-by-step guide to deploy the FLAN-T5 model on AWS SageMaker.

## Prerequisites Checklist

- [ ] AWS Account with administrator access
- [ ] AWS CLI installed and configured
- [ ] Docker installed and running
- [ ] Python 3.10 or higher installed
- [ ] Git installed (optional)

## Step 1: AWS Account Setup

### 1.1 Configure AWS CLI

```bash
aws configure
```

Enter:
- AWS Access Key ID
- AWS Secret Access Key
- Default region (e.g., us-east-1)
- Default output format (json)

### 1.2 Verify AWS Configuration

```bash
aws sts get-caller-identity
```

You should see your account ID and user ARN.

### 1.3 Create SageMaker Execution Role

```bash
# Create trust policy
cat > trust-policy.json << EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Service": "sagemaker.amazonaws.com"
      },
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF

# Create the role
aws iam create-role \
  --role-name SageMakerExecutionRole \
  --assume-role-policy-document file://trust-policy.json

# Attach policies
aws iam attach-role-policy \
  --role-name SageMakerExecutionRole \
  --policy-arn arn:aws:iam::aws:policy/AmazonSageMakerFullAccess

aws iam attach-role-policy \
  --role-name SageMakerExecutionRole \
  --policy-arn arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly

# Get the role ARN
aws iam get-role --role-name SageMakerExecutionRole --query 'Role.Arn'
```

Save the role ARN for later use.

## Step 2: Environment Setup

### 2.1 Install Dependencies

```bash
cd "AWS SageMaker Model Deployment"
pip install -r requirements.txt
```

### 2.2 Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env` and update:

```bash
AWS_REGION=us-east-1
AWS_ACCOUNT_ID=<your-account-id>
SAGEMAKER_ROLE_ARN=<role-arn-from-step-1.3>
ECR_REPOSITORY=flan-t5-sagemaker
COST_ALERT_EMAIL=your-email@example.com
```

### 2.3 Review Configuration

Edit `config/config.yaml` to customize:

```yaml
sagemaker:
  instance_type: "ml.g4dn.xlarge"  # GPU instance
  # Or use CPU: "ml.m5.large"
  instance_count: 1

autoscaling:
  enabled: true
  max_capacity: 3

cost:
  monthly_limit: 100  # USD
  notification_email: "your-email@example.com"
```

## Step 3: Test Locally (Optional but Recommended)

### 3.1 Test Model Loading

```bash
cd scripts
python local_test.py
```

This will:
- Download the model from Hugging Face
- Test quantization
- Run sample inferences
- Verify everything works

**Note**: First run will download the model (~300MB).

## Step 4: Build Docker Image

### 4.1 Build and Push to ECR

**Linux/Mac:**
```bash
cd docker
chmod +x build_and_push.sh
./build_and_push.sh flan-t5-sagemaker us-east-1
```

**Windows PowerShell:**
```powershell
cd docker
.\build_and_push.ps1 -ImageName "flan-t5-sagemaker" -Region "us-east-1"
```

The script will:
1. Create ECR repository if it doesn't exist
2. Build the Docker image
3. Tag the image
4. Push to ECR

**Expected output:**
```
Successfully pushed image to: 123456789012.dkr.ecr.us-east-1.amazonaws.com/flan-t5-sagemaker:latest
```

Save this image URI!

### 4.2 Verify Image in ECR

```bash
aws ecr describe-images --repository-name flan-t5-sagemaker
```

## Step 5: Deploy to SageMaker

### 5.1 Deploy Endpoint

```bash
cd ../deployment

python deploy.py \
  --image-uri <image-uri-from-step-4.1> \
  --action deploy
```

**This will take ~5-10 minutes**. You'll see:
- Model creation
- Endpoint configuration
- Endpoint deployment
- Auto-scaling setup

### 5.2 Monitor Deployment

In another terminal:
```bash
watch -n 5 aws sagemaker describe-endpoint \
  --endpoint-name <endpoint-name> \
  --query 'EndpointStatus'
```

Status progression:
- Creating → InService

### 5.3 Note the Endpoint Name

The script will output:
```
Deployment complete!
Endpoint name: flan-t5-small-endpoint-2024-01-15-10-30-45
```

Save this endpoint name!

## Step 6: Setup Monitoring

### 6.1 Create CloudWatch Dashboard and Alarms

```bash
python monitoring.py \
  --endpoint-name <endpoint-name> \
  --action setup
```

### 6.2 View Dashboard

```bash
# Get dashboard URL
echo "https://console.aws.amazon.com/cloudwatch/home?region=us-east-1#dashboards:name=<endpoint-name>-dashboard"
```

Open this URL in your browser.

## Step 7: Setup Cost Monitoring

### 7.1 Create Budget

```bash
python cost_monitoring.py \
  --action budget \
  --email your-email@example.com \
  --limit 100
```

You'll receive an email to confirm the budget alert subscription.

### 7.2 Get Cost Estimate

```bash
python cost_monitoring.py \
  --action estimate \
  --instance-type ml.g4dn.xlarge \
  --instance-count 1
```

## Step 8: Test the Endpoint

### 8.1 Quick Test

```bash
cd ../scripts

python inference_example.py \
  --endpoint-name <endpoint-name> \
  --text "Translate to French: Hello, how are you?"
```

### 8.2 Comprehensive Testing

```bash
cd ../tests

python test_inference.py \
  --endpoint-name <endpoint-name> \
  --test all
```

This runs:
- Single input test
- Batch input test
- Different task types
- Load test (10 requests)
- Error handling test

### 8.3 Load Testing

```bash
python test_inference.py \
  --endpoint-name <endpoint-name> \
  --test load \
  --num-requests 100
```

## Step 9: Verify Monitoring

### 9.1 Check Metrics

```bash
cd ../deployment

python monitoring.py \
  --endpoint-name <endpoint-name> \
  --action metrics
```

### 9.2 View CloudWatch Logs

```bash
aws logs tail /aws/sagemaker/Endpoints/<endpoint-name> --follow
```

## Step 10: Production Checklist

Before going to production:

### Performance
- [ ] Load tested under expected traffic
- [ ] Auto-scaling verified
- [ ] Latency acceptable (check P99)
- [ ] Error rates < 0.1%

### Monitoring
- [ ] CloudWatch dashboard accessible
- [ ] Alarms configured and tested
- [ ] Log retention set appropriately
- [ ] Metrics being recorded

### Cost
- [ ] Budget alerts configured
- [ ] Cost estimates reviewed
- [ ] Auto-scaling to reduce costs
- [ ] Cleanup procedures documented

### Security
- [ ] IAM roles follow least privilege
- [ ] Encryption enabled
- [ ] VPC configured (if needed)
- [ ] Access logging enabled

## Common Issues and Solutions

### Issue: Endpoint fails to deploy

**Symptom**: Deployment fails with "InsufficientCapacity"

**Solution**:
```bash
# Try a different instance type
# Edit config/config.yaml
instance_type: "ml.m5.xlarge"  # Use CPU instance

# Or try a different AZ
# Add to deploy.py:
availability_zone_preference = ['us-east-1a', 'us-east-1b']
```

### Issue: Out of memory during inference

**Symptom**: 5XX errors, logs show OOM

**Solution**:
```yaml
# Edit config/config.yaml
model:
  quantization:
    enabled: true  # Ensure this is enabled

inference:
  batch_size: 1  # Reduce batch size
```

### Issue: High costs

**Solution**:
```bash
# Enable auto-scaling
# Edit config/config.yaml
autoscaling:
  enabled: true
  min_capacity: 0  # Scale to zero when idle
  max_capacity: 2

# Or delete when not in use
cd scripts
python cleanup.py --endpoint-name <endpoint-name> --all
```

### Issue: Slow inference

**Solution**:
```yaml
# Edit config/config.yaml
inference:
  num_beams: 2  # Reduce from 4
  max_length: 256  # Reduce from 512
```

Or use a larger instance:
```yaml
sagemaker:
  instance_type: "ml.g4dn.2xlarge"
```

## Updating the Deployment

### Update Model or Code

```bash
# 1. Make changes to src/ or config/

# 2. Rebuild Docker image
cd docker
./build_and_push.sh flan-t5-sagemaker us-east-1

# 3. Update endpoint
cd ../deployment
python deploy.py \
  --image-uri <new-image-uri> \
  --endpoint-name <existing-endpoint-name> \
  --action update
```

### Update Configuration Only

```bash
# Edit config/config.yaml

# Redeploy
python deploy.py --image-uri <current-image-uri> --action deploy
```

## Cleanup

### Delete All Resources

```bash
cd scripts

# Delete endpoint and associated resources
python cleanup.py --endpoint-name <endpoint-name> --all

# Delete ECR repository
python cleanup.py --ecr-repository flan-t5-sagemaker --region us-east-1

# Delete IAM role (if not needed)
aws iam detach-role-policy \
  --role-name SageMakerExecutionRole \
  --policy-arn arn:aws:iam::aws:policy/AmazonSageMakerFullAccess

aws iam detach-role-policy \
  --role-name SageMakerExecutionRole \
  --policy-arn arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly

aws iam delete-role --role-name SageMakerExecutionRole
```

## Cost Estimation

### Monthly Costs (24/7 operation)

| Instance Type | vCPU | Memory | GPU | Hourly | Monthly* |
|--------------|------|--------|-----|--------|----------|
| ml.t3.large | 2 | 8 GB | No | $0.10 | $73 |
| ml.m5.large | 2 | 8 GB | No | $0.115 | $84 |
| ml.g4dn.xlarge | 4 | 16 GB | 1 (T4) | $0.736 | $540 |
| ml.g4dn.2xlarge | 8 | 32 GB | 1 (T4) | $1.20 | $876 |

*Based on 730 hours/month

### With Auto-scaling (estimated)

Assuming 8 hours/day peak, 16 hours/day idle:

| Instance Type | Monthly (Auto-scaled) |
|--------------|-----------------------|
| ml.g4dn.xlarge | $200-300 |

## Next Steps

1. **Integrate with Application**: Use the Python SDK or REST API
2. **Add Authentication**: Use API Gateway + Cognito
3. **Implement Caching**: Use ElastiCache for common requests
4. **Set up CI/CD**: Automate deployments with GitHub Actions
5. **Monitor Usage**: Track metrics and optimize

## Support

- AWS Documentation: https://docs.aws.amazon.com/sagemaker/
- Hugging Face: https://huggingface.co/docs
- Project Issues: [GitHub Issues]

---

**Deployment Time**: ~20 minutes
**Difficulty**: Intermediate
**Prerequisites**: AWS Account, Docker, Python
