# AWS SageMaker Model Deployment

Production-ready deployment of FLAN-T5 model on AWS SageMaker with quantization, auto-scaling, and comprehensive monitoring.

## Features

- **Pre-trained Model**: FLAN-T5-Small for text generation tasks
- **Quantization**: 8-bit quantization using bitsandbytes for reduced memory footprint
- **Auto-scaling**: Dynamic scaling based on invocation metrics
- **Monitoring**: CloudWatch dashboards and alarms
- **Cost Tracking**: Budget alerts and cost estimation
- **Production-Ready**: Docker containerization with health checks
- **Testing Suite**: Comprehensive testing and validation scripts

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Client Applications                      │
└────────────────────┬────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────┐
│              SageMaker Endpoint (Auto-scaling)              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  FLAN-T5 Model Container (ml.g4dn.xlarge)           │   │
│  │  - Model Handler with Quantization                   │   │
│  │  - Flask Inference Server                            │   │
│  │  - GPU Optimization                                  │   │
│  └──────────────────────────────────────────────────────┘   │
└────────────────────┬────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────┐
│                   Monitoring & Logging                       │
│  - CloudWatch Metrics & Dashboards                          │
│  - CloudWatch Logs                                          │
│  - Cost Explorer & Budgets                                  │
│  - Custom Alarms                                            │
└─────────────────────────────────────────────────────────────┘
```

## Project Structure

```
AWS SageMaker Model Deployment/
├── config/
│   └── config.yaml              # Configuration file
├── deployment/
│   ├── deploy.py                # Main deployment script
│   ├── monitoring.py            # CloudWatch monitoring setup
│   └── cost_monitoring.py       # Cost tracking and budgets
├── docker/
│   ├── serve                    # SageMaker serving script
│   ├── build_and_push.sh        # Build script (Linux/Mac)
│   └── build_and_push.ps1       # Build script (Windows)
├── src/
│   ├── model_handler.py         # Model loading and inference
│   ├── inference.py             # SageMaker inference handler
│   └── utils.py                 # Utility functions
├── tests/
│   └── test_inference.py        # Endpoint testing suite
├── scripts/
│   ├── inference_example.py     # Simple inference example
│   ├── local_test.py            # Local model testing
│   └── cleanup.py               # Resource cleanup
├── Dockerfile                   # Docker image definition
├── requirements.txt             # Python dependencies
└── README.md                    # This file
```

## Prerequisites

- AWS Account with appropriate permissions
- AWS CLI configured
- Docker installed
- Python 3.10+
- GPU instance quota for ml.g4dn.xlarge (or modify config for CPU)

## Quick Start

### 1. Setup

```bash
# Clone or navigate to the project
cd "AWS SageMaker Model Deployment"

# Install dependencies
pip install -r requirements.txt

# Configure AWS credentials
aws configure

# Copy and edit environment variables
cp .env.example .env
# Edit .env with your AWS account details
```

### 2. Configure Deployment

Edit `config/config.yaml` to customize:

```yaml
model:
  name: "google/flan-t5-small"
  quantization:
    enabled: true
    load_in_8bit: true

sagemaker:
  instance_type: "ml.g4dn.xlarge"
  instance_count: 1

autoscaling:
  enabled: true
  min_capacity: 1
  max_capacity: 3
```

### 3. Build and Push Docker Image

**Linux/Mac:**
```bash
cd docker
chmod +x build_and_push.sh
./build_and_push.sh flan-t5-sagemaker us-east-1
```

**Windows:**
```powershell
cd docker
.\build_and_push.ps1 -ImageName "flan-t5-sagemaker" -Region "us-east-1"
```

### 4. Deploy to SageMaker

```bash
cd deployment

# Get the image URI from the build output
export IMAGE_URI="<your-account-id>.dkr.ecr.us-east-1.amazonaws.com/flan-t5-sagemaker:latest"

# Deploy
python deploy.py --image-uri $IMAGE_URI --action deploy
```

### 5. Setup Monitoring

```bash
# Setup CloudWatch monitoring
python monitoring.py --endpoint-name <endpoint-name> --action setup

# Setup cost monitoring
python cost_monitoring.py \
  --action budget \
  --email your-email@example.com \
  --limit 100
```

### 6. Test the Endpoint

```bash
cd tests

# Run comprehensive tests
python test_inference.py \
  --endpoint-name <endpoint-name> \
  --test all

# Or run a quick inference
cd ../scripts
python inference_example.py \
  --endpoint-name <endpoint-name> \
  --text "Translate to French: Hello, how are you?"
```

## Usage Examples

### Python SDK

```python
import boto3
import json

runtime = boto3.client('sagemaker-runtime', region_name='us-east-1')

payload = {
    "inputs": ["Translate to German: Good morning!"],
    "parameters": {
        "max_length": 128,
        "temperature": 0.7
    }
}

response = runtime.invoke_endpoint(
    EndpointName='your-endpoint-name',
    ContentType='application/json',
    Body=json.dumps(payload)
)

result = json.loads(response['Body'].read())
print(result['predictions'][0])
```

### cURL

```bash
aws sagemaker-runtime invoke-endpoint \
  --endpoint-name your-endpoint-name \
  --content-type application/json \
  --body '{"inputs": ["Translate to Spanish: Hello world"]}' \
  output.json

cat output.json
```

## Model Capabilities

FLAN-T5 is a versatile model that supports multiple tasks:

1. **Translation**: "Translate to [language]: [text]"
2. **Summarization**: "Summarize: [long text]"
3. **Question Answering**: "Answer the question: [question]"
4. **Paraphrasing**: "Paraphrase: [text]"
5. **General Text Generation**: Direct prompts

## Auto-scaling Configuration

The deployment includes auto-scaling based on invocations per instance:

- **Minimum Instances**: 1
- **Maximum Instances**: 3
- **Target Metric**: 100 invocations per instance
- **Scale-out Cooldown**: 60 seconds
- **Scale-in Cooldown**: 300 seconds

Auto-scaling helps optimize costs while maintaining performance during traffic spikes.

## Monitoring

### CloudWatch Dashboard

Access your dashboard at:
```
https://console.aws.amazon.com/cloudwatch/home?region=us-east-1#dashboards:name=<endpoint-name>-dashboard
```

**Metrics tracked:**
- Model latency (average, p99)
- Total invocations
- Model setup time
- CPU/Memory utilization
- GPU utilization (if applicable)
- Error rates (4XX, 5XX)

### CloudWatch Alarms

Three alarms are configured:
1. **High Latency**: Triggers when average latency > 2 seconds
2. **High Error Rate**: Triggers when 5XX errors > 10 in 5 minutes
3. **Low Invocations**: Triggers when invocations drop to zero

### View Metrics

```bash
cd deployment
python monitoring.py --endpoint-name <endpoint-name> --action metrics
```

## Cost Management

### Estimate Costs

```bash
cd deployment

# Get cost estimate for your configuration
python cost_monitoring.py \
  --action estimate \
  --instance-type ml.g4dn.xlarge \
  --instance-count 1
```

**Typical costs (24/7 operation):**
- ml.g4dn.xlarge: ~$540/month
- ml.t3.large (CPU): ~$73/month
- ml.m5.large (CPU): ~$84/month

### View Actual Costs

```bash
# View cost summary for last 30 days
python cost_monitoring.py --action summary --days 30

# View cost forecast
python cost_monitoring.py --action forecast --days 30
```

### Cost Optimization Tips

1. **Use Auto-scaling**: Scale down during low traffic periods
2. **Delete when not in use**: Stop endpoints during development
3. **Use appropriate instance types**: CPU instances for low QPS
4. **Implement request batching**: Reduce per-request overhead
5. **Monitor usage patterns**: Identify optimization opportunities

## Quantization

The deployment uses 8-bit quantization to reduce:
- GPU memory usage by ~50%
- Model loading time
- Cost (can use smaller instances)

**Trade-offs:**
- Minimal accuracy loss (<1%)
- Slightly slower inference (~5-10%)
- Requires GPU for best performance

To disable quantization, edit `config/config.yaml`:
```yaml
model:
  quantization:
    enabled: false
```

## Testing

### Local Testing

Test the model locally before deploying:

```bash
cd scripts
python local_test.py
```

### Endpoint Testing

```bash
cd tests

# Single request test
python test_inference.py --endpoint-name <name> --test single

# Batch test
python test_inference.py --endpoint-name <name> --test batch

# Load test
python test_inference.py --endpoint-name <name> --test load --num-requests 100

# All tests
python test_inference.py --endpoint-name <name> --test all
```

## Updating the Endpoint

To update with a new model or configuration:

```bash
# Build new Docker image
cd docker
./build_and_push.sh flan-t5-sagemaker us-east-1

# Update endpoint
cd ../deployment
python deploy.py \
  --image-uri <new-image-uri> \
  --endpoint-name <existing-endpoint> \
  --action update
```

## Cleanup

To delete all resources and avoid ongoing charges:

```bash
cd scripts

# Delete endpoint and related resources
python cleanup.py --endpoint-name <endpoint-name> --all

# Delete ECR repository
python cleanup.py --ecr-repository flan-t5-sagemaker

# List all endpoints
python cleanup.py --list
```

## Troubleshooting

### Deployment Issues

**Issue**: Endpoint fails to deploy
```bash
# Check CloudWatch logs
aws logs tail /aws/sagemaker/Endpoints/<endpoint-name> --follow
```

**Issue**: Out of memory errors
- Reduce batch size in config
- Disable quantization
- Use larger instance type

**Issue**: Slow cold starts
- Keep endpoint warm with periodic requests
- Increase instance size for faster loading

### Permission Issues

Ensure your SageMaker execution role has:
- `AmazonSageMakerFullAccess`
- `AmazonEC2ContainerRegistryReadOnly`
- `CloudWatchLogsFullAccess`

### Performance Optimization

1. **Enable quantization**: Reduces memory and allows batching
2. **Tune batch size**: Balance latency vs throughput
3. **Adjust generation parameters**: Lower `num_beams` for faster inference
4. **Use appropriate instance**: GPU for high QPS, CPU for occasional use

## Production Considerations

### Security
- [ ] Use VPC endpoints for private access
- [ ] Implement API Gateway with authentication
- [ ] Enable encryption at rest and in transit
- [ ] Rotate credentials regularly
- [ ] Use AWS Secrets Manager for sensitive data

### Reliability
- [ ] Enable multi-AZ deployment
- [ ] Set up CloudWatch alarms
- [ ] Implement circuit breakers in client code
- [ ] Configure appropriate timeouts
- [ ] Test disaster recovery procedures

### Performance
- [ ] Load test under expected traffic
- [ ] Configure auto-scaling policies
- [ ] Monitor P99 latency
- [ ] Implement request batching
- [ ] Use CloudFront for global distribution

### Cost
- [ ] Set up budget alerts
- [ ] Monitor daily costs
- [ ] Review and optimize instance types
- [ ] Implement resource tagging
- [ ] Schedule non-critical workloads

## Advanced Configuration

### Custom Model

To deploy a different model, edit `config/config.yaml`:

```yaml
model:
  name: "google/flan-t5-base"  # or flan-t5-large, flan-t5-xl
```

### Multi-Model Endpoint

For multiple models, modify the deployment script to create multiple variants.

### A/B Testing

Deploy multiple variants with traffic splitting:

```python
production_variants = [
    {
        'VariantName': 'VariantA',
        'ModelName': 'model-a',
        'InitialInstanceCount': 1,
        'InstanceType': 'ml.g4dn.xlarge',
        'InitialVariantWeight': 0.5
    },
    {
        'VariantName': 'VariantB',
        'ModelName': 'model-b',
        'InitialInstanceCount': 1,
        'InstanceType': 'ml.g4dn.xlarge',
        'InitialVariantWeight': 0.5
    }
]
```

## Resources

- [AWS SageMaker Documentation](https://docs.aws.amazon.com/sagemaker/)
- [FLAN-T5 Model Card](https://huggingface.co/google/flan-t5-small)
- [Bitsandbytes Documentation](https://github.com/TimDettmers/bitsandbytes)
- [SageMaker Pricing](https://aws.amazon.com/sagemaker/pricing/)

## License

This project is licensed under the MIT License.

## Contributing

Contributions are welcome! Please feel free to submit issues or pull requests.

## Support

For issues and questions:
- Open an issue on GitHub
- Check AWS SageMaker documentation
- Review CloudWatch logs for debugging

---

**Built with**: PyTorch, Transformers, SageMaker, Docker, AWS

**Demonstrates**: Production ML deployment, Cloud infrastructure, Cost optimization, Monitoring & observability
