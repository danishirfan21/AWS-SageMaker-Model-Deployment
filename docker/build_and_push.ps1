# PowerShell script to build and push Docker image to Amazon ECR
# Usage: .\build_and_push.ps1 -ImageName "flan-t5-sagemaker" -Region "us-east-1"

param(
    [string]$ImageName = "flan-t5-sagemaker",
    [string]$Region = "us-east-1"
)

$ErrorActionPreference = "Stop"

# Get AWS Account ID
Write-Host "Getting AWS Account ID..."
$AccountId = aws sts get-caller-identity --query Account --output text

if ([string]::IsNullOrEmpty($AccountId)) {
    Write-Error "Unable to get AWS account ID. Make sure AWS CLI is configured."
    exit 1
}

# Full image URI
$RepositoryUri = "${AccountId}.dkr.ecr.${Region}.amazonaws.com/${ImageName}"

Write-Host ""
Write-Host "Building and pushing Docker image to ECR"
Write-Host "Repository: $RepositoryUri"
Write-Host ""

# Create ECR repository if it doesn't exist
Write-Host "Checking if ECR repository exists..."
try {
    aws ecr describe-repositories --repository-names $ImageName --region $Region | Out-Null
    Write-Host "ECR repository already exists"
}
catch {
    Write-Host "Creating ECR repository: $ImageName"
    aws ecr create-repository `
        --repository-name $ImageName `
        --region $Region `
        --image-scanning-configuration scanOnPush=true
}

# Login to ECR
Write-Host ""
Write-Host "Logging in to ECR..."
$LoginCommand = aws ecr get-login-password --region $Region
$LoginCommand | docker login --username AWS --password-stdin $RepositoryUri

# Build the Docker image
Write-Host ""
Write-Host "Building Docker image..."
docker build -t "${ImageName}:latest" -f Dockerfile .

# Tag the image
Write-Host ""
Write-Host "Tagging image..."
$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
docker tag "${ImageName}:latest" "${RepositoryUri}:latest"
docker tag "${ImageName}:latest" "${RepositoryUri}:${Timestamp}"

# Push to ECR
Write-Host ""
Write-Host "Pushing image to ECR..."
docker push "${RepositoryUri}:latest"
docker push "${RepositoryUri}:${Timestamp}"

Write-Host ""
Write-Host "Successfully pushed image to: ${RepositoryUri}:latest"
Write-Host ""
Write-Host "You can now use this image URI in your SageMaker deployment:"
Write-Host "${RepositoryUri}:latest"
