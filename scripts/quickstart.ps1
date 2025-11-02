# Quick start script for deploying FLAN-T5 to SageMaker (Windows PowerShell)
# Usage: .\quickstart.ps1

$ErrorActionPreference = "Stop"

Write-Host "======================================" -ForegroundColor Cyan
Write-Host "SageMaker FLAN-T5 Quick Start" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

# Check prerequisites
Write-Host "Checking prerequisites..." -ForegroundColor Yellow

# Check AWS CLI
try {
    aws --version | Out-Null
    Write-Host "✓ AWS CLI found" -ForegroundColor Green
}
catch {
    Write-Host "Error: AWS CLI not found. Please install it first." -ForegroundColor Red
    exit 1
}

# Check Docker
try {
    docker --version | Out-Null
    Write-Host "✓ Docker found" -ForegroundColor Green
}
catch {
    Write-Host "Error: Docker not found. Please install it first." -ForegroundColor Red
    exit 1
}

# Check Python
try {
    python --version | Out-Null
    Write-Host "✓ Python found" -ForegroundColor Green
}
catch {
    Write-Host "Error: Python not found. Please install it first." -ForegroundColor Red
    exit 1
}

# Check AWS credentials
try {
    aws sts get-caller-identity | Out-Null
    Write-Host "✓ AWS credentials configured" -ForegroundColor Green
}
catch {
    Write-Host "Error: AWS credentials not configured. Run 'aws configure' first." -ForegroundColor Red
    exit 1
}

# Get AWS account details
$AccountId = aws sts get-caller-identity --query Account --output text
$Region = if ($env:AWS_REGION) { $env:AWS_REGION } else { "us-east-1" }

Write-Host ""
Write-Host "AWS Account ID: $AccountId"
Write-Host "Region: $Region"
Write-Host ""

# Prompt for configuration
$Email = Read-Host "Enter your email for cost alerts"
$BudgetInput = Read-Host "Enter monthly budget limit (USD) [default: 100]"
$Budget = if ($BudgetInput) { $BudgetInput } else { "100" }

Write-Host ""
Write-Host "Configuration:"
Write-Host "  Email: $Email"
Write-Host "  Budget: `$$Budget"
Write-Host ""

$Confirmation = Read-Host "Continue with deployment? (y/n)"
if ($Confirmation -ne 'y') {
    Write-Host "Deployment cancelled."
    exit 0
}

# Install Python dependencies
Write-Host ""
Write-Host "Installing Python dependencies..." -ForegroundColor Yellow
pip install -q -r requirements.txt
Write-Host "✓ Dependencies installed" -ForegroundColor Green

# Build and push Docker image
Write-Host ""
Write-Host "Building and pushing Docker image..." -ForegroundColor Yellow
Write-Host "This may take 5-10 minutes..."

Set-Location docker
.\build_and_push.ps1 -ImageName "flan-t5-sagemaker" -Region $Region

# Extract image URI from ECR
$ImageUri = "$AccountId.dkr.ecr.$Region.amazonaws.com/flan-t5-sagemaker:latest"
Write-Host "✓ Docker image built and pushed" -ForegroundColor Green
Write-Host "Image URI: $ImageUri"

# Deploy to SageMaker
Write-Host ""
Write-Host "Deploying to SageMaker..." -ForegroundColor Yellow
Write-Host "This may take 5-10 minutes..."

Set-Location ..\deployment
$DeployOutput = python deploy.py --image-uri $ImageUri --action deploy 2>&1 | Out-String

$EndpointName = ($DeployOutput | Select-String "Endpoint name: (.+)" | ForEach-Object { $_.Matches.Groups[1].Value })

if (-not $EndpointName) {
    Write-Host "Error: Failed to deploy endpoint" -ForegroundColor Red
    Write-Host $DeployOutput
    exit 1
}

Write-Host "✓ Endpoint deployed" -ForegroundColor Green
Write-Host "Endpoint name: $EndpointName"

# Setup monitoring
Write-Host ""
Write-Host "Setting up monitoring..." -ForegroundColor Yellow
python monitoring.py --endpoint-name $EndpointName --action setup
Write-Host "✓ Monitoring configured" -ForegroundColor Green

# Setup cost monitoring
Write-Host ""
Write-Host "Setting up cost monitoring..." -ForegroundColor Yellow
python cost_monitoring.py --action budget --email $Email --limit $Budget
Write-Host "✓ Cost monitoring configured" -ForegroundColor Green

# Test endpoint
Write-Host ""
Write-Host "Testing endpoint..." -ForegroundColor Yellow
Set-Location ..\scripts

try {
    $TestOutput = python inference_example.py `
        --endpoint-name $EndpointName `
        --text "Translate to French: Hello, how are you?" 2>&1 | Out-String

    Write-Host "✓ Endpoint test successful" -ForegroundColor Green
    Write-Host $TestOutput
}
catch {
    Write-Host "⚠ Endpoint test failed, but deployment completed" -ForegroundColor Yellow
}

# Summary
Write-Host ""
Write-Host "======================================" -ForegroundColor Cyan
Write-Host "Deployment Complete!" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Endpoint Name: $EndpointName"
Write-Host "Region: $Region"
Write-Host "Image URI: $ImageUri"
Write-Host ""
Write-Host "CloudWatch Dashboard:"
Write-Host "https://console.aws.amazon.com/cloudwatch/home?region=$Region#dashboards:name=$EndpointName-dashboard"
Write-Host ""
Write-Host "Next steps:"
Write-Host "1. Check your email and confirm budget alert subscription"
Write-Host "2. View the CloudWatch dashboard to monitor your endpoint"
Write-Host "3. Run comprehensive tests: cd tests; python test_inference.py --endpoint-name $EndpointName --test all"
Write-Host "4. Integrate with your application using the endpoint name above"
Write-Host ""
Write-Host "To clean up and delete all resources:"
Write-Host "  cd scripts; python cleanup.py --endpoint-name $EndpointName --all"
Write-Host ""
Write-Host "Estimated monthly cost (24/7): ~`$540"
Write-Host "With auto-scaling (8h/day): ~`$200-300"
Write-Host ""
Write-Host "======================================"
