"""
Main deployment script for SageMaker model deployment.
Handles model deployment, endpoint creation, and auto-scaling configuration.
"""

import boto3
import sagemaker
from sagemaker.model import Model
from sagemaker.predictor import Predictor
import yaml
import logging
import sys
import os
from datetime import datetime
from typing import Dict, Optional
import time

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from utils import AWSHelper, format_cost_estimate

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SageMakerDeployer:
    """Handles SageMaker model deployment."""

    def __init__(self, config_path: str = '../config/config.yaml'):
        """
        Initialize deployer.

        Args:
            config_path: Path to configuration file
        """
        self.config = self._load_config(config_path)
        self.region = os.environ.get('AWS_REGION', 'us-east-1')
        self.session = boto3.Session(region_name=self.region)
        self.sagemaker_session = sagemaker.Session(boto_session=self.session)
        self.sagemaker_client = self.session.client('sagemaker')
        self.aws_helper = AWSHelper(self.region)

        # Get execution role
        self.role = self._get_execution_role()

        logger.info(f"Initialized deployer in region: {self.region}")

    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from YAML file."""
        # Handle relative path
        config_file = os.path.join(os.path.dirname(__file__), config_path)
        with open(config_file, 'r') as f:
            return yaml.safe_load(f)

    def _get_execution_role(self) -> str:
        """Get SageMaker execution role."""
        role_arn = os.environ.get('SAGEMAKER_ROLE_ARN')

        if role_arn:
            logger.info(f"Using role from environment: {role_arn}")
            return role_arn

        # Try to get from config
        role_arn = self.config['sagemaker'].get('execution_role')
        if role_arn:
            logger.info(f"Using role from config: {role_arn}")
            return role_arn

        # Try to get default SageMaker role
        try:
            role_arn = sagemaker.get_execution_role()
            logger.info(f"Using default SageMaker role: {role_arn}")
            return role_arn
        except Exception:
            # Construct role ARN
            account_id = self.session.client('sts').get_caller_identity()['Account']
            role_arn = f"arn:aws:iam::{account_id}:role/SageMakerExecutionRole"
            logger.warning(f"Could not find role, using: {role_arn}")
            logger.warning("Please ensure this role exists or set SAGEMAKER_ROLE_ARN environment variable")
            return role_arn

    def create_model(self, image_uri: str, model_data_url: Optional[str] = None) -> str:
        """
        Create SageMaker model.

        Args:
            image_uri: Docker image URI in ECR
            model_data_url: Optional S3 URL for model artifacts

        Returns:
            Model name
        """
        model_name = self.config['sagemaker']['model_name']
        timestamp = datetime.now().strftime('%Y-%m-%d-%H-%M-%S')
        model_name = f"{model_name}-{timestamp}"

        logger.info(f"Creating model: {model_name}")

        # Create model
        model = Model(
            image_uri=image_uri,
            model_data=model_data_url,
            role=self.role,
            name=model_name,
            sagemaker_session=self.sagemaker_session,
            env={
                'MODEL_NAME': self.config['model']['name'],
                'QUANTIZATION_ENABLED': str(self.config['model']['quantization']['enabled'])
            }
        )

        logger.info(f"Model {model_name} created successfully")
        return model_name, model

    def deploy_endpoint(self, model, endpoint_name: Optional[str] = None) -> str:
        """
        Deploy model to SageMaker endpoint.

        Args:
            model: SageMaker model object
            endpoint_name: Optional endpoint name

        Returns:
            Endpoint name
        """
        if endpoint_name is None:
            endpoint_name = self.config['sagemaker']['endpoint_name']
            timestamp = datetime.now().strftime('%Y-%m-%d-%H-%M-%S')
            endpoint_name = f"{endpoint_name}-{timestamp}"

        instance_type = self.config['sagemaker']['instance_type']
        instance_count = self.config['sagemaker']['instance_count']

        logger.info(f"Deploying endpoint: {endpoint_name}")
        logger.info(f"Instance type: {instance_type}")
        logger.info(f"Instance count: {instance_count}")

        # Show cost estimate
        cost_estimate = format_cost_estimate(instance_type, instance_count)
        logger.info(f"Estimated monthly cost: ${cost_estimate['estimated_monthly_cost']:.2f}")

        # Deploy
        predictor = model.deploy(
            initial_instance_count=instance_count,
            instance_type=instance_type,
            endpoint_name=endpoint_name,
            wait=True
        )

        logger.info(f"Endpoint {endpoint_name} deployed successfully")
        return endpoint_name, predictor

    def configure_autoscaling(self, endpoint_name: str, variant_name: str = 'AllTraffic'):
        """
        Configure auto-scaling for the endpoint.

        Args:
            endpoint_name: Name of the endpoint
            variant_name: Name of the variant (default: AllTraffic)
        """
        if not self.config['autoscaling']['enabled']:
            logger.info("Auto-scaling is disabled in config")
            return

        logger.info(f"Configuring auto-scaling for endpoint: {endpoint_name}")

        autoscaling_client = self.session.client('application-autoscaling')

        # Resource ID for the endpoint variant
        resource_id = f"endpoint/{endpoint_name}/variant/{variant_name}"

        # Register scalable target
        try:
            autoscaling_client.register_scalable_target(
                ServiceNamespace='sagemaker',
                ResourceId=resource_id,
                ScalableDimension='sagemaker:variant:DesiredInstanceCount',
                MinCapacity=self.config['autoscaling']['min_capacity'],
                MaxCapacity=self.config['autoscaling']['max_capacity']
            )
            logger.info("Registered scalable target")
        except Exception as e:
            logger.warning(f"Could not register scalable target: {e}")

        # Define scaling policy
        try:
            response = autoscaling_client.put_scaling_policy(
                PolicyName=f"{endpoint_name}-scaling-policy",
                ServiceNamespace='sagemaker',
                ResourceId=resource_id,
                ScalableDimension='sagemaker:variant:DesiredInstanceCount',
                PolicyType='TargetTrackingScaling',
                TargetTrackingScalingPolicyConfiguration={
                    'TargetValue': float(self.config['autoscaling']['target_invocations_per_instance']),
                    'PredefinedMetricSpecification': {
                        'PredefinedMetricType': 'SageMakerVariantInvocationsPerInstance'
                    },
                    'ScaleInCooldown': self.config['autoscaling']['scale_in_cooldown'],
                    'ScaleOutCooldown': self.config['autoscaling']['scale_out_cooldown']
                }
            )
            logger.info("Created auto-scaling policy")
            logger.info(f"Policy ARN: {response['PolicyARN']}")
        except Exception as e:
            logger.error(f"Could not create scaling policy: {e}")

    def update_endpoint(self, endpoint_name: str, new_model_name: str):
        """
        Update existing endpoint with new model.

        Args:
            endpoint_name: Name of the endpoint to update
            new_model_name: Name of the new model
        """
        logger.info(f"Updating endpoint {endpoint_name} with model {new_model_name}")

        # Create endpoint config
        config_name = f"{endpoint_name}-config-{datetime.now().strftime('%Y-%m-%d-%H-%M-%S')}"

        self.sagemaker_client.create_endpoint_config(
            EndpointConfigName=config_name,
            ProductionVariants=[{
                'VariantName': 'AllTraffic',
                'ModelName': new_model_name,
                'InitialInstanceCount': self.config['sagemaker']['instance_count'],
                'InstanceType': self.config['sagemaker']['instance_type']
            }]
        )

        # Update endpoint
        self.sagemaker_client.update_endpoint(
            EndpointName=endpoint_name,
            EndpointConfigName=config_name
        )

        logger.info(f"Endpoint update initiated. Waiting for completion...")
        self._wait_for_endpoint(endpoint_name)

    def _wait_for_endpoint(self, endpoint_name: str):
        """Wait for endpoint to be in service."""
        logger.info("Waiting for endpoint to be in service...")

        while True:
            response = self.sagemaker_client.describe_endpoint(EndpointName=endpoint_name)
            status = response['EndpointStatus']

            if status == 'InService':
                logger.info("Endpoint is in service")
                break
            elif status in ['Failed', 'RollingBack']:
                raise Exception(f"Endpoint deployment failed with status: {status}")

            logger.info(f"Current status: {status}")
            time.sleep(30)

    def delete_endpoint(self, endpoint_name: str, delete_model: bool = True,
                       delete_config: bool = True):
        """
        Delete endpoint and optionally associated resources.

        Args:
            endpoint_name: Name of the endpoint
            delete_model: Whether to delete the model
            delete_config: Whether to delete the endpoint config
        """
        logger.info(f"Deleting endpoint: {endpoint_name}")

        try:
            # Get endpoint config name before deleting
            endpoint_info = self.sagemaker_client.describe_endpoint(EndpointName=endpoint_name)
            config_name = endpoint_info['EndpointConfigName']

            if delete_model:
                # Get model name from config
                config_info = self.sagemaker_client.describe_endpoint_config(
                    EndpointConfigName=config_name
                )
                model_name = config_info['ProductionVariants'][0]['ModelName']

            # Delete endpoint
            self.sagemaker_client.delete_endpoint(EndpointName=endpoint_name)
            logger.info(f"Deleted endpoint: {endpoint_name}")

            # Delete endpoint config
            if delete_config:
                self.sagemaker_client.delete_endpoint_config(EndpointConfigName=config_name)
                logger.info(f"Deleted endpoint config: {config_name}")

            # Delete model
            if delete_model:
                self.sagemaker_client.delete_model(ModelName=model_name)
                logger.info(f"Deleted model: {model_name}")

        except Exception as e:
            logger.error(f"Error deleting endpoint: {e}")


def main():
    """Main deployment function."""
    import argparse

    parser = argparse.ArgumentParser(description='Deploy model to SageMaker')
    parser.add_argument('--image-uri', required=True, help='Docker image URI in ECR')
    parser.add_argument('--model-data', help='S3 URL for model artifacts (optional)')
    parser.add_argument('--endpoint-name', help='Custom endpoint name (optional)')
    parser.add_argument('--config', default='../config/config.yaml', help='Path to config file')
    parser.add_argument('--action', choices=['deploy', 'update', 'delete'],
                       default='deploy', help='Action to perform')

    args = parser.parse_args()

    # Initialize deployer
    deployer = SageMakerDeployer(args.config)

    if args.action == 'deploy':
        # Create model
        model_name, model = deployer.create_model(args.image_uri, args.model_data)

        # Deploy endpoint
        endpoint_name, predictor = deployer.deploy_endpoint(model, args.endpoint_name)

        # Configure auto-scaling
        deployer.configure_autoscaling(endpoint_name)

        logger.info("\n" + "="*60)
        logger.info("Deployment complete!")
        logger.info(f"Endpoint name: {endpoint_name}")
        logger.info(f"Model name: {model_name}")
        logger.info("="*60)

    elif args.action == 'delete':
        if not args.endpoint_name:
            logger.error("--endpoint-name is required for delete action")
            sys.exit(1)

        deployer.delete_endpoint(args.endpoint_name)

    elif args.action == 'update':
        if not args.endpoint_name:
            logger.error("--endpoint-name is required for update action")
            sys.exit(1)

        model_name, model = deployer.create_model(args.image_uri, args.model_data)
        deployer.update_endpoint(args.endpoint_name, model_name)


if __name__ == '__main__':
    main()
