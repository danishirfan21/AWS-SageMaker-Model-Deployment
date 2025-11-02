"""
Example script for running inference against a deployed SageMaker endpoint.
"""

import boto3
import json
import argparse
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def invoke_endpoint(endpoint_name: str, text: str, region: str = 'us-east-1',
                   max_length: int = 512, temperature: float = 0.7):
    """
    Invoke SageMaker endpoint with text input.

    Args:
        endpoint_name: Name of the deployed endpoint
        text: Input text
        region: AWS region
        max_length: Maximum generation length
        temperature: Sampling temperature

    Returns:
        Model prediction
    """
    # Create SageMaker runtime client
    runtime = boto3.client('sagemaker-runtime', region_name=region)

    # Prepare payload
    payload = {
        "inputs": [text],
        "parameters": {
            "max_length": max_length,
            "temperature": temperature
        }
    }

    # Invoke endpoint
    logger.info(f"Invoking endpoint: {endpoint_name}")
    logger.info(f"Input: {text}")

    response = runtime.invoke_endpoint(
        EndpointName=endpoint_name,
        ContentType='application/json',
        Accept='application/json',
        Body=json.dumps(payload)
    )

    # Parse response
    result = json.loads(response['Body'].read().decode())

    logger.info(f"Output: {result['predictions'][0]}")
    logger.info(f"Inference time: {result['metadata']['inference_time_seconds']:.3f}s")

    return result


def main():
    """Main function."""
    parser = argparse.ArgumentParser(description='Run inference on SageMaker endpoint')
    parser.add_argument('--endpoint-name', required=True, help='SageMaker endpoint name')
    parser.add_argument('--text', required=True, help='Input text')
    parser.add_argument('--region', default='us-east-1', help='AWS region')
    parser.add_argument('--max-length', type=int, default=512, help='Maximum generation length')
    parser.add_argument('--temperature', type=float, default=0.7, help='Sampling temperature')

    args = parser.parse_args()

    result = invoke_endpoint(
        endpoint_name=args.endpoint_name,
        text=args.text,
        region=args.region,
        max_length=args.max_length,
        temperature=args.temperature
    )

    print(f"\nResult: {result['predictions'][0]}")


if __name__ == '__main__':
    main()
