"""
Test script for SageMaker endpoint inference.
"""

import boto3
import json
import logging
import time
from typing import Dict, List
import argparse

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class EndpointTester:
    """Test SageMaker endpoint functionality."""

    def __init__(self, endpoint_name: str, region: str = 'us-east-1'):
        """
        Initialize tester.

        Args:
            endpoint_name: Name of the SageMaker endpoint
            region: AWS region
        """
        self.endpoint_name = endpoint_name
        self.region = region
        self.runtime = boto3.client('sagemaker-runtime', region_name=region)

    def invoke(self, payload: Dict, content_type: str = 'application/json',
               accept: str = 'application/json') -> Dict:
        """
        Invoke the endpoint.

        Args:
            payload: Input payload
            content_type: Content type of the request
            accept: Accept header

        Returns:
            Response from endpoint
        """
        try:
            response = self.runtime.invoke_endpoint(
                EndpointName=self.endpoint_name,
                ContentType=content_type,
                Accept=accept,
                Body=json.dumps(payload)
            )

            result = json.loads(response['Body'].read().decode())
            return result

        except Exception as e:
            logger.error(f"Error invoking endpoint: {e}")
            raise

    def test_single_input(self):
        """Test with a single input."""
        logger.info("\n=== Testing Single Input ===")

        payload = {
            "inputs": ["Translate to French: Hello, how are you today?"],
            "parameters": {
                "max_length": 128,
                "temperature": 0.7
            }
        }

        start_time = time.time()
        result = self.invoke(payload)
        latency = time.time() - start_time

        logger.info(f"Input: {payload['inputs'][0]}")
        logger.info(f"Output: {result['predictions'][0]}")
        logger.info(f"Latency: {latency:.3f}s")
        logger.info(f"Server-side latency: {result['metadata']['inference_time_seconds']:.3f}s")

        return result

    def test_batch_input(self):
        """Test with batch inputs."""
        logger.info("\n=== Testing Batch Input ===")

        payload = {
            "inputs": [
                "Translate to German: Good morning!",
                "Translate to Spanish: Thank you very much.",
                "Summarize: The Amazon rainforest is a tropical rainforest in South America."
            ],
            "parameters": {
                "max_length": 128
            }
        }

        start_time = time.time()
        result = self.invoke(payload)
        latency = time.time() - start_time

        for i, (inp, out) in enumerate(zip(payload['inputs'], result['predictions'])):
            logger.info(f"\nInput {i+1}: {inp}")
            logger.info(f"Output {i+1}: {out}")

        logger.info(f"\nTotal latency: {latency:.3f}s")
        logger.info(f"Average latency per input: {latency/len(payload['inputs']):.3f}s")

        return result

    def test_different_tasks(self):
        """Test different task types."""
        logger.info("\n=== Testing Different Tasks ===")

        test_cases = [
            {
                "name": "Translation",
                "input": "Translate to Japanese: Welcome to our service."
            },
            {
                "name": "Summarization",
                "input": "Summarize: Machine learning is a subset of artificial intelligence that provides systems the ability to automatically learn and improve from experience without being explicitly programmed."
            },
            {
                "name": "Question Answering",
                "input": "Answer the question: What is the capital of France?"
            },
            {
                "name": "Paraphrasing",
                "input": "Paraphrase: The weather today is beautiful."
            }
        ]

        results = []

        for test_case in test_cases:
            logger.info(f"\n--- {test_case['name']} ---")

            payload = {
                "inputs": [test_case['input']],
                "parameters": {"max_length": 128}
            }

            start_time = time.time()
            result = self.invoke(payload)
            latency = time.time() - start_time

            logger.info(f"Input: {test_case['input']}")
            logger.info(f"Output: {result['predictions'][0]}")
            logger.info(f"Latency: {latency:.3f}s")

            results.append({
                'task': test_case['name'],
                'latency': latency,
                'output': result['predictions'][0]
            })

        return results

    def load_test(self, num_requests: int = 10, concurrency: int = 1):
        """
        Perform load testing.

        Args:
            num_requests: Number of requests to send
            concurrency: Number of concurrent requests (currently sequential)
        """
        logger.info(f"\n=== Load Test: {num_requests} requests ===")

        payload = {
            "inputs": ["Translate to German: Hello world!"],
            "parameters": {"max_length": 128}
        }

        latencies = []
        errors = 0

        for i in range(num_requests):
            try:
                start_time = time.time()
                result = self.invoke(payload)
                latency = time.time() - start_time
                latencies.append(latency)

                if (i + 1) % 10 == 0:
                    logger.info(f"Completed {i+1}/{num_requests} requests")

            except Exception as e:
                logger.error(f"Request {i+1} failed: {e}")
                errors += 1

        # Calculate statistics
        if latencies:
            avg_latency = sum(latencies) / len(latencies)
            min_latency = min(latencies)
            max_latency = max(latencies)
            p95_latency = sorted(latencies)[int(len(latencies) * 0.95)]

            logger.info("\n--- Load Test Results ---")
            logger.info(f"Total requests: {num_requests}")
            logger.info(f"Successful: {len(latencies)}")
            logger.info(f"Failed: {errors}")
            logger.info(f"Average latency: {avg_latency:.3f}s")
            logger.info(f"Min latency: {min_latency:.3f}s")
            logger.info(f"Max latency: {max_latency:.3f}s")
            logger.info(f"P95 latency: {p95_latency:.3f}s")
            logger.info(f"Throughput: {len(latencies)/sum(latencies):.2f} req/s")

        return latencies

    def test_error_handling(self):
        """Test error handling."""
        logger.info("\n=== Testing Error Handling ===")

        test_cases = [
            {
                "name": "Empty input",
                "payload": {"inputs": []}
            },
            {
                "name": "Very long input",
                "payload": {"inputs": ["Test " * 1000]}
            },
            {
                "name": "Invalid parameters",
                "payload": {
                    "inputs": ["Test"],
                    "parameters": {"max_length": -1}
                }
            }
        ]

        for test_case in test_cases:
            logger.info(f"\n--- {test_case['name']} ---")

            try:
                result = self.invoke(test_case['payload'])
                logger.info(f"Unexpectedly succeeded: {result}")
            except Exception as e:
                logger.info(f"Expected error: {type(e).__name__}")


def main():
    """Main test function."""
    parser = argparse.ArgumentParser(description='Test SageMaker endpoint')
    parser.add_argument('--endpoint-name', required=True, help='SageMaker endpoint name')
    parser.add_argument('--region', default='us-east-1', help='AWS region')
    parser.add_argument('--test', choices=['single', 'batch', 'tasks', 'load', 'errors', 'all'],
                       default='all', help='Test type to run')
    parser.add_argument('--num-requests', type=int, default=10, help='Number of requests for load test')

    args = parser.parse_args()

    tester = EndpointTester(args.endpoint_name, args.region)

    logger.info(f"Testing endpoint: {args.endpoint_name}")
    logger.info(f"Region: {args.region}")

    if args.test in ['single', 'all']:
        tester.test_single_input()

    if args.test in ['batch', 'all']:
        tester.test_batch_input()

    if args.test in ['tasks', 'all']:
        tester.test_different_tasks()

    if args.test in ['load', 'all']:
        tester.load_test(args.num_requests)

    if args.test in ['errors', 'all']:
        tester.test_error_handling()

    logger.info("\n=== All tests completed ===")


if __name__ == '__main__':
    main()
