#!/bin/bash
# Quick start script for deploying FLAN-T5 to SageMaker
# Usage: ./quickstart.sh

set -e

echo "======================================"
echo "SageMaker FLAN-T5 Quick Start"
echo "======================================"
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check prerequisites
echo "Checking prerequisites..."

# Check AWS CLI
if ! command -v aws &> /dev/null; then
    echo -e "${RED}Error: AWS CLI not found. Please install it first.${NC}"
    exit 1
fi
echo -e "${GREEN}✓ AWS CLI found${NC}"

# Check Docker
if ! command -v docker &> /dev/null; then
    echo -e "${RED}Error: Docker not found. Please install it first.${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Docker found${NC}"

# Check Python
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}Error: Python 3 not found. Please install it first.${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Python 3 found${NC}"

# Check AWS credentials
if ! aws sts get-caller-identity &> /dev/null; then
    echo -e "${RED}Error: AWS credentials not configured. Run 'aws configure' first.${NC}"
    exit 1
fi
echo -e "${GREEN}✓ AWS credentials configured${NC}"

# Get AWS account details
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REGION=${AWS_REGION:-us-east-1}

echo ""
echo "AWS Account ID: $ACCOUNT_ID"
echo "Region: $REGION"
echo ""

# Prompt for configuration
read -p "Enter your email for cost alerts: " EMAIL
read -p "Enter monthly budget limit (USD) [default: 100]: " BUDGET
BUDGET=${BUDGET:-100}

echo ""
echo "Configuration:"
echo "  Email: $EMAIL"
echo "  Budget: \$$BUDGET"
echo ""
read -p "Continue with deployment? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Deployment cancelled."
    exit 0
fi

# Install Python dependencies
echo ""
echo "Installing Python dependencies..."
pip install -q -r requirements.txt
echo -e "${GREEN}✓ Dependencies installed${NC}"

# Build and push Docker image
echo ""
echo "Building and pushing Docker image..."
echo "This may take 5-10 minutes..."
cd docker
chmod +x build_and_push.sh
IMAGE_URI=$(./build_and_push.sh flan-t5-sagemaker $REGION | grep "Successfully pushed" | awk '{print $NF}')

if [ -z "$IMAGE_URI" ]; then
    echo -e "${RED}Error: Failed to build and push Docker image${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Docker image built and pushed${NC}"
echo "Image URI: $IMAGE_URI"

# Deploy to SageMaker
echo ""
echo "Deploying to SageMaker..."
echo "This may take 5-10 minutes..."
cd ../deployment

DEPLOY_OUTPUT=$(python deploy.py --image-uri "$IMAGE_URI" --action deploy 2>&1)
ENDPOINT_NAME=$(echo "$DEPLOY_OUTPUT" | grep "Endpoint name:" | awk '{print $NF}')

if [ -z "$ENDPOINT_NAME" ]; then
    echo -e "${RED}Error: Failed to deploy endpoint${NC}"
    echo "$DEPLOY_OUTPUT"
    exit 1
fi
echo -e "${GREEN}✓ Endpoint deployed${NC}"
echo "Endpoint name: $ENDPOINT_NAME"

# Setup monitoring
echo ""
echo "Setting up monitoring..."
python monitoring.py --endpoint-name "$ENDPOINT_NAME" --action setup
echo -e "${GREEN}✓ Monitoring configured${NC}"

# Setup cost monitoring
echo ""
echo "Setting up cost monitoring..."
python cost_monitoring.py --action budget --email "$EMAIL" --limit "$BUDGET"
echo -e "${GREEN}✓ Cost monitoring configured${NC}"

# Test endpoint
echo ""
echo "Testing endpoint..."
cd ../scripts
TEST_OUTPUT=$(python inference_example.py \
  --endpoint-name "$ENDPOINT_NAME" \
  --text "Translate to French: Hello, how are you?" 2>&1)

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ Endpoint test successful${NC}"
    echo "$TEST_OUTPUT"
else
    echo -e "${YELLOW}⚠ Endpoint test failed, but deployment completed${NC}"
fi

# Summary
echo ""
echo "======================================"
echo "Deployment Complete!"
echo "======================================"
echo ""
echo "Endpoint Name: $ENDPOINT_NAME"
echo "Region: $REGION"
echo "Image URI: $IMAGE_URI"
echo ""
echo "CloudWatch Dashboard:"
echo "https://console.aws.amazon.com/cloudwatch/home?region=$REGION#dashboards:name=${ENDPOINT_NAME}-dashboard"
echo ""
echo "Next steps:"
echo "1. Check your email and confirm budget alert subscription"
echo "2. View the CloudWatch dashboard to monitor your endpoint"
echo "3. Run comprehensive tests: cd tests && python test_inference.py --endpoint-name $ENDPOINT_NAME --test all"
echo "4. Integrate with your application using the endpoint name above"
echo ""
echo "To clean up and delete all resources:"
echo "  cd scripts && python cleanup.py --endpoint-name $ENDPOINT_NAME --all"
echo ""
echo "Estimated monthly cost (24/7): ~\$540"
echo "With auto-scaling (8h/day): ~\$200-300"
echo ""
echo "======================================"
