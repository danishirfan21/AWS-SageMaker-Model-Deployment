"""
Utility functions for SageMaker deployment.
"""

import boto3
import logging
from typing import Dict, Optional
import json

logger = logging.getLogger(__name__)


class AWSHelper:
    """Helper class for AWS operations."""

    def __init__(self, region: str = 'us-east-1'):
        """
        Initialize AWS helper.

        Args:
            region: AWS region
        """
        self.region = region
        self.session = boto3.Session(region_name=region)
        self.sagemaker = self.session.client('sagemaker')
        self.cloudwatch = self.session.client('cloudwatch')
        self.logs = self.session.client('logs')
        self.iam = self.session.client('iam')
        self.sts = self.session.client('sts')

    def get_execution_role(self, role_name: str = 'SageMakerExecutionRole') -> str:
        """
        Get or create SageMaker execution role.

        Args:
            role_name: Name of the IAM role

        Returns:
            Role ARN
        """
        try:
            response = self.iam.get_role(RoleName=role_name)
            role_arn = response['Role']['Arn']
            logger.info(f"Found existing role: {role_arn}")
            return role_arn
        except self.iam.exceptions.NoSuchEntityException:
            logger.warning(f"Role {role_name} not found. Please create it manually.")
            # Return a template ARN - user needs to replace with actual role
            account_id = self.sts.get_caller_identity()['Account']
            return f"arn:aws:iam::{account_id}:role/{role_name}"

    def create_log_group(self, log_group_name: str):
        """
        Create CloudWatch log group if it doesn't exist.

        Args:
            log_group_name: Name of the log group
        """
        try:
            self.logs.create_log_group(logGroupName=log_group_name)
            logger.info(f"Created log group: {log_group_name}")
        except self.logs.exceptions.ResourceAlreadyExistsException:
            logger.info(f"Log group already exists: {log_group_name}")

    def put_metric(self, namespace: str, metric_name: str, value: float,
                   dimensions: Optional[Dict] = None, unit: str = 'None'):
        """
        Put custom metric to CloudWatch.

        Args:
            namespace: Metric namespace
            metric_name: Metric name
            value: Metric value
            dimensions: Optional dimensions
            unit: Metric unit
        """
        metric_data = {
            'MetricName': metric_name,
            'Value': value,
            'Unit': unit
        }

        if dimensions:
            metric_data['Dimensions'] = [
                {'Name': k, 'Value': v} for k, v in dimensions.items()
            ]

        self.cloudwatch.put_metric_data(
            Namespace=namespace,
            MetricData=[metric_data]
        )

    def get_endpoint_metrics(self, endpoint_name: str, metric_name: str,
                            start_time, end_time, period: int = 300):
        """
        Get endpoint metrics from CloudWatch.

        Args:
            endpoint_name: SageMaker endpoint name
            metric_name: Metric name to retrieve
            start_time: Start time
            end_time: End time
            period: Period in seconds

        Returns:
            Metric data
        """
        response = self.cloudwatch.get_metric_statistics(
            Namespace='AWS/SageMaker',
            MetricName=metric_name,
            Dimensions=[
                {'Name': 'EndpointName', 'Value': endpoint_name},
                {'Name': 'VariantName', 'Value': 'AllTraffic'}
            ],
            StartTime=start_time,
            EndTime=end_time,
            Period=period,
            Statistics=['Average', 'Sum', 'Maximum']
        )
        return response['Datapoints']


class ModelMetrics:
    """Track and report model metrics."""

    def __init__(self, cloudwatch_helper: AWSHelper, namespace: str):
        """
        Initialize metrics tracker.

        Args:
            cloudwatch_helper: AWS helper instance
            namespace: CloudWatch namespace
        """
        self.cw = cloudwatch_helper
        self.namespace = namespace
        self.metrics = []

    def record_inference(self, latency: float, batch_size: int,
                        endpoint_name: str, success: bool = True):
        """
        Record inference metrics.

        Args:
            latency: Inference latency in seconds
            batch_size: Batch size
            endpoint_name: Endpoint name
            success: Whether inference was successful
        """
        dimensions = {
            'EndpointName': endpoint_name,
            'Status': 'Success' if success else 'Error'
        }

        # Record latency
        self.cw.put_metric(
            self.namespace,
            'InferenceLatency',
            latency * 1000,  # Convert to milliseconds
            dimensions,
            'Milliseconds'
        )

        # Record batch size
        self.cw.put_metric(
            self.namespace,
            'BatchSize',
            batch_size,
            dimensions,
            'Count'
        )

        # Record success/failure
        self.cw.put_metric(
            self.namespace,
            'InvocationCount',
            1,
            dimensions,
            'Count'
        )


def format_cost_estimate(instance_type: str, instance_count: int,
                        hours_per_month: int = 730) -> Dict:
    """
    Estimate monthly costs for SageMaker endpoint.

    Args:
        instance_type: EC2 instance type
        instance_count: Number of instances
        hours_per_month: Hours per month (default: 730 = 30.4 days * 24h)

    Returns:
        Cost estimate
    """
    # Approximate hourly costs (as of 2024, vary by region)
    hourly_costs = {
        'ml.t3.medium': 0.05,
        'ml.t3.large': 0.10,
        'ml.m5.large': 0.115,
        'ml.m5.xlarge': 0.23,
        'ml.g4dn.xlarge': 0.736,  # GPU instance
        'ml.g4dn.2xlarge': 1.20,
        'ml.p3.2xlarge': 3.825
    }

    hourly_cost = hourly_costs.get(instance_type, 0.10)
    monthly_cost = hourly_cost * instance_count * hours_per_month

    return {
        'instance_type': instance_type,
        'instance_count': instance_count,
        'hourly_cost_per_instance': hourly_cost,
        'estimated_monthly_cost': monthly_cost,
        'currency': 'USD'
    }
