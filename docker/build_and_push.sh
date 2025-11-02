#!/bin/bash

# Build and push Docker image to Amazon ECR
# Usage: ./build_and_push.sh [image-name] [region]

set -e

# Configuration
IMAGE_NAME=${1:-flan-t5-sagemaker}
REGION=${2:-us-east-1}
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

if [ -z "$ACCOUNT_ID" ]; then
    echo "Error: Unable to get AWS account ID. Make sure AWS CLI is configured."
    exit 1
fi

# Full image URI
REPOSITORY_URI="${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com/${IMAGE_NAME}"

echo "Building and pushing Docker image to ECR"
echo "Repository: ${REPOSITORY_URI}"
echo ""

# Create ECR repository if it doesn't exist
echo "Checking if ECR repository exists..."
if ! aws ecr describe-repositories --repository-names ${IMAGE_NAME} --region ${REGION} > /dev/null 2>&1; then
    echo "Creating ECR repository: ${IMAGE_NAME}"
    aws ecr create-repository \
        --repository-name ${IMAGE_NAME} \
        --region ${REGION} \
        --image-scanning-configuration scanOnPush=true
else
    echo "ECR repository already exists"
fi

# Login to ECR
echo ""
echo "Logging in to ECR..."
aws ecr get-login-password --region ${REGION} | docker login --username AWS --password-stdin ${REPOSITORY_URI}

# Build the Docker image
echo ""
echo "Building Docker image..."
docker build -t ${IMAGE_NAME}:latest -f Dockerfile .

# Tag the image
echo ""
echo "Tagging image..."
docker tag ${IMAGE_NAME}:latest ${REPOSITORY_URI}:latest
docker tag ${IMAGE_NAME}:latest ${REPOSITORY_URI}:$(date +%Y%m%d-%H%M%S)

# Push to ECR
echo ""
echo "Pushing image to ECR..."
docker push ${REPOSITORY_URI}:latest
docker push ${REPOSITORY_URI}:$(date +%Y%m%d-%H%M%S)

echo ""
echo "Successfully pushed image to: ${REPOSITORY_URI}:latest"
echo ""
echo "You can now use this image URI in your SageMaker deployment:"
echo "${REPOSITORY_URI}:latest"
