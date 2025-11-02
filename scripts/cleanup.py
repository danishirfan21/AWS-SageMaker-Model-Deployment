"""
Cleanup script to delete SageMaker resources.
"""

import boto3
import logging
import argparse
import time

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ResourceCleanup:
    """Cleanup SageMaker and related AWS resources."""

    def __init__(self, region: str = 'us-east-1'):
        """
        Initialize cleanup.

        Args:
            region: AWS region
        """
        self.region = region
        self.session = boto3.Session(region_name=region)
        self.sagemaker = self.session.client('sagemaker')
        self.ecr = self.session.client('ecr')
        self.cloudwatch = self.session.client('cloudwatch')

    def delete_endpoint(self, endpoint_name: str):
        """Delete SageMaker endpoint."""
        try:
            logger.info(f"Deleting endpoint: {endpoint_name}")
            self.sagemaker.delete_endpoint(EndpointName=endpoint_name)
            logger.info(f"Endpoint deletion initiated: {endpoint_name}")

            # Wait for deletion
            while True:
                try:
                    self.sagemaker.describe_endpoint(EndpointName=endpoint_name)
                    logger.info("Waiting for endpoint deletion...")
                    time.sleep(10)
                except self.sagemaker.exceptions.ClientError as e:
                    if 'Could not find endpoint' in str(e):
                        logger.info("Endpoint deleted successfully")
                        break
                    raise

        except self.sagemaker.exceptions.ClientError as e:
            logger.error(f"Error deleting endpoint: {e}")

    def delete_endpoint_config(self, config_name: str):
        """Delete endpoint configuration."""
        try:
            logger.info(f"Deleting endpoint config: {config_name}")
            self.sagemaker.delete_endpoint_config(EndpointConfigName=config_name)
            logger.info(f"Endpoint config deleted: {config_name}")
        except self.sagemaker.exceptions.ClientError as e:
            logger.error(f"Error deleting endpoint config: {e}")

    def delete_model(self, model_name: str):
        """Delete SageMaker model."""
        try:
            logger.info(f"Deleting model: {model_name}")
            self.sagemaker.delete_model(ModelName=model_name)
            logger.info(f"Model deleted: {model_name}")
        except self.sagemaker.exceptions.ClientError as e:
            logger.error(f"Error deleting model: {e}")

    def delete_ecr_repository(self, repository_name: str):
        """Delete ECR repository."""
        try:
            logger.info(f"Deleting ECR repository: {repository_name}")
            self.ecr.delete_repository(
                repositoryName=repository_name,
                force=True  # Delete even if it contains images
            )
            logger.info(f"ECR repository deleted: {repository_name}")
        except self.ecr.exceptions.RepositoryNotFoundException:
            logger.warning(f"Repository not found: {repository_name}")
        except Exception as e:
            logger.error(f"Error deleting ECR repository: {e}")

    def delete_cloudwatch_alarms(self, prefix: str):
        """Delete CloudWatch alarms with given prefix."""
        try:
            logger.info(f"Deleting CloudWatch alarms with prefix: {prefix}")

            # List alarms
            response = self.cloudwatch.describe_alarms(
                AlarmNamePrefix=prefix
            )

            alarm_names = [alarm['AlarmName'] for alarm in response['MetricAlarms']]

            if alarm_names:
                self.cloudwatch.delete_alarms(AlarmNames=alarm_names)
                logger.info(f"Deleted {len(alarm_names)} alarms")
            else:
                logger.info("No alarms found")

        except Exception as e:
            logger.error(f"Error deleting alarms: {e}")

    def delete_dashboard(self, dashboard_name: str):
        """Delete CloudWatch dashboard."""
        try:
            logger.info(f"Deleting dashboard: {dashboard_name}")
            self.cloudwatch.delete_dashboards(DashboardNames=[dashboard_name])
            logger.info(f"Dashboard deleted: {dashboard_name}")
        except Exception as e:
            logger.error(f"Error deleting dashboard: {e}")

    def list_endpoints(self, prefix: str = None):
        """List SageMaker endpoints."""
        try:
            logger.info("Listing endpoints...")

            params = {}
            if prefix:
                params['NameContains'] = prefix

            response = self.sagemaker.list_endpoints(**params)

            endpoints = response['Endpoints']

            if endpoints:
                logger.info(f"\nFound {len(endpoints)} endpoint(s):")
                for ep in endpoints:
                    logger.info(f"  - {ep['EndpointName']} ({ep['EndpointStatus']})")
            else:
                logger.info("No endpoints found")

            return endpoints

        except Exception as e:
            logger.error(f"Error listing endpoints: {e}")
            return []

    def cleanup_all(self, endpoint_name: str):
        """
        Clean up all resources associated with an endpoint.

        Args:
            endpoint_name: Name of the endpoint
        """
        logger.info(f"\n=== Cleaning up resources for: {endpoint_name} ===\n")

        try:
            # Get endpoint info
            endpoint_info = self.sagemaker.describe_endpoint(EndpointName=endpoint_name)
            config_name = endpoint_info['EndpointConfigName']

            # Get config info
            config_info = self.sagemaker.describe_endpoint_config(
                EndpointConfigName=config_name
            )
            model_name = config_info['ProductionVariants'][0]['ModelName']

            # Delete in order
            self.delete_endpoint(endpoint_name)
            self.delete_endpoint_config(config_name)
            self.delete_model(model_name)

            # Delete monitoring resources
            self.delete_cloudwatch_alarms(endpoint_name)
            self.delete_dashboard(f"{endpoint_name}-dashboard")

            logger.info("\n=== Cleanup completed ===")

        except self.sagemaker.exceptions.ClientError as e:
            logger.error(f"Error during cleanup: {e}")


def main():
    """Main cleanup function."""
    parser = argparse.ArgumentParser(description='Cleanup SageMaker resources')
    parser.add_argument('--endpoint-name', help='Endpoint name to clean up')
    parser.add_argument('--list', action='store_true', help='List all endpoints')
    parser.add_argument('--ecr-repository', help='ECR repository to delete')
    parser.add_argument('--region', default='us-east-1', help='AWS region')
    parser.add_argument('--all', action='store_true',
                       help='Delete all resources for the endpoint')

    args = parser.parse_args()

    cleanup = ResourceCleanup(args.region)

    if args.list:
        cleanup.list_endpoints()

    elif args.endpoint_name:
        if args.all:
            cleanup.cleanup_all(args.endpoint_name)
        else:
            cleanup.delete_endpoint(args.endpoint_name)

    elif args.ecr_repository:
        cleanup.delete_ecr_repository(args.ecr_repository)

    else:
        parser.print_help()


if __name__ == '__main__':
    main()
