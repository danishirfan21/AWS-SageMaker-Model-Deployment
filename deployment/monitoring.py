"""
CloudWatch monitoring setup for SageMaker endpoints.
"""

import boto3
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import yaml
import os
import sys

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class MonitoringSetup:
    """Setup and manage CloudWatch monitoring for SageMaker endpoints."""

    def __init__(self, region: str = 'us-east-1', config_path: str = '../config/config.yaml'):
        """
        Initialize monitoring setup.

        Args:
            region: AWS region
            config_path: Path to configuration file
        """
        self.region = region
        self.session = boto3.Session(region_name=region)
        self.cloudwatch = self.session.client('cloudwatch')
        self.logs = self.session.client('logs')
        self.sns = self.session.client('sns')

        # Load config
        config_file = os.path.join(os.path.dirname(__file__), config_path)
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)

        self.monitoring_config = self.config.get('monitoring', {})
        self.namespace = self.monitoring_config.get('cloudwatch', {}).get('namespace',
                                                                          'SageMaker/ModelDeployment')

    def create_log_group(self, log_group_name: str, retention_days: int = 7):
        """
        Create CloudWatch log group.

        Args:
            log_group_name: Name of the log group
            retention_days: Log retention in days
        """
        try:
            self.logs.create_log_group(logGroupName=log_group_name)
            logger.info(f"Created log group: {log_group_name}")

            # Set retention policy
            self.logs.put_retention_policy(
                logGroupName=log_group_name,
                retentionInDays=retention_days
            )
            logger.info(f"Set retention policy: {retention_days} days")

        except self.logs.exceptions.ResourceAlreadyExistsException:
            logger.info(f"Log group already exists: {log_group_name}")

    def create_dashboard(self, endpoint_name: str, dashboard_name: Optional[str] = None):
        """
        Create CloudWatch dashboard for endpoint monitoring.

        Args:
            endpoint_name: Name of the SageMaker endpoint
            dashboard_name: Optional custom dashboard name
        """
        if dashboard_name is None:
            dashboard_name = f"{endpoint_name}-dashboard"

        logger.info(f"Creating dashboard: {dashboard_name}")

        # Dashboard body
        dashboard_body = {
            "widgets": [
                {
                    "type": "metric",
                    "properties": {
                        "metrics": [
                            ["AWS/SageMaker", "ModelLatency", {"stat": "Average"}],
                            [".", ".", {"stat": "p99"}],
                        ],
                        "period": 300,
                        "stat": "Average",
                        "region": self.region,
                        "title": "Model Latency",
                        "yAxis": {"left": {"label": "Milliseconds"}},
                        "annotations": {
                            "horizontal": [{
                                "value": 1000,
                                "label": "1s threshold",
                                "color": "#ff7f0e"
                            }]
                        }
                    }
                },
                {
                    "type": "metric",
                    "properties": {
                        "metrics": [
                            ["AWS/SageMaker", "Invocations", {"stat": "Sum"}],
                        ],
                        "period": 300,
                        "stat": "Sum",
                        "region": self.region,
                        "title": "Total Invocations",
                        "yAxis": {"left": {"label": "Count"}}
                    }
                },
                {
                    "type": "metric",
                    "properties": {
                        "metrics": [
                            ["AWS/SageMaker", "ModelSetupTime", {"stat": "Average"}],
                        ],
                        "period": 300,
                        "stat": "Average",
                        "region": self.region,
                        "title": "Model Setup Time",
                        "yAxis": {"left": {"label": "Milliseconds"}}
                    }
                },
                {
                    "type": "metric",
                    "properties": {
                        "metrics": [
                            ["AWS/SageMaker", "CPUUtilization", {"stat": "Average"}],
                            [".", "MemoryUtilization", {"stat": "Average"}],
                        ],
                        "period": 300,
                        "stat": "Average",
                        "region": self.region,
                        "title": "Resource Utilization",
                        "yAxis": {"left": {"label": "Percent"}}
                    }
                },
                {
                    "type": "metric",
                    "properties": {
                        "metrics": [
                            ["AWS/SageMaker", "GPUUtilization", {"stat": "Average"}],
                            [".", "GPUMemoryUtilization", {"stat": "Average"}],
                        ],
                        "period": 300,
                        "stat": "Average",
                        "region": self.region,
                        "title": "GPU Utilization",
                        "yAxis": {"left": {"label": "Percent"}}
                    }
                },
                {
                    "type": "metric",
                    "properties": {
                        "metrics": [
                            ["AWS/SageMaker", "Invocation4XXErrors", {"stat": "Sum"}],
                            [".", "Invocation5XXErrors", {"stat": "Sum"}],
                        ],
                        "period": 300,
                        "stat": "Sum",
                        "region": self.region,
                        "title": "Errors",
                        "yAxis": {"left": {"label": "Count"}}
                    }
                }
            ]
        }

        # Add endpoint dimension to all metrics
        for widget in dashboard_body["widgets"]:
            if "properties" in widget and "metrics" in widget["properties"]:
                for metric in widget["properties"]["metrics"]:
                    if len(metric) > 1 and isinstance(metric[0], str):
                        # Add dimensions
                        if len(metric) == 2:
                            metric.append({"dimensions": {"EndpointName": endpoint_name}})
                        elif len(metric) == 3 and isinstance(metric[2], dict):
                            if "dimensions" not in metric[2]:
                                metric[2]["dimensions"] = {}
                            metric[2]["dimensions"]["EndpointName"] = endpoint_name

        # Create dashboard
        import json
        self.cloudwatch.put_dashboard(
            DashboardName=dashboard_name,
            DashboardBody=json.dumps(dashboard_body)
        )

        logger.info(f"Dashboard created: {dashboard_name}")
        logger.info(f"View at: https://console.aws.amazon.com/cloudwatch/home?region={self.region}#dashboards:name={dashboard_name}")

    def create_alarms(self, endpoint_name: str, sns_topic_arn: Optional[str] = None):
        """
        Create CloudWatch alarms for endpoint monitoring.

        Args:
            endpoint_name: Name of the SageMaker endpoint
            sns_topic_arn: Optional SNS topic ARN for notifications
        """
        logger.info(f"Creating alarms for endpoint: {endpoint_name}")

        alarm_actions = [sns_topic_arn] if sns_topic_arn else []

        # High latency alarm
        self.cloudwatch.put_metric_alarm(
            AlarmName=f"{endpoint_name}-high-latency",
            ComparisonOperator='GreaterThanThreshold',
            EvaluationPeriods=2,
            MetricName='ModelLatency',
            Namespace='AWS/SageMaker',
            Period=300,
            Statistic='Average',
            Threshold=2000.0,  # 2 seconds
            ActionsEnabled=True,
            AlarmActions=alarm_actions,
            AlarmDescription='Alert when model latency is high',
            Dimensions=[
                {'Name': 'EndpointName', 'Value': endpoint_name},
            ]
        )
        logger.info("Created high latency alarm")

        # High error rate alarm
        self.cloudwatch.put_metric_alarm(
            AlarmName=f"{endpoint_name}-high-errors",
            ComparisonOperator='GreaterThanThreshold',
            EvaluationPeriods=1,
            MetricName='Invocation5XXErrors',
            Namespace='AWS/SageMaker',
            Period=300,
            Statistic='Sum',
            Threshold=10.0,
            ActionsEnabled=True,
            AlarmActions=alarm_actions,
            AlarmDescription='Alert when error rate is high',
            Dimensions=[
                {'Name': 'EndpointName', 'Value': endpoint_name},
            ]
        )
        logger.info("Created high error rate alarm")

        # Low invocations alarm (might indicate issues)
        self.cloudwatch.put_metric_alarm(
            AlarmName=f"{endpoint_name}-low-invocations",
            ComparisonOperator='LessThanThreshold',
            EvaluationPeriods=3,
            MetricName='Invocations',
            Namespace='AWS/SageMaker',
            Period=300,
            Statistic='Sum',
            Threshold=1.0,
            ActionsEnabled=True,
            AlarmActions=alarm_actions,
            AlarmDescription='Alert when invocations drop to zero',
            Dimensions=[
                {'Name': 'EndpointName', 'Value': endpoint_name},
            ],
            TreatMissingData='notBreaching'
        )
        logger.info("Created low invocations alarm")

    def get_metrics(self, endpoint_name: str, hours: int = 24) -> Dict:
        """
        Retrieve endpoint metrics for the specified time period.

        Args:
            endpoint_name: Name of the SageMaker endpoint
            hours: Number of hours to look back

        Returns:
            Dictionary of metrics
        """
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=hours)

        metrics = {}
        metric_names = ['ModelLatency', 'Invocations', 'Invocation4XXErrors',
                       'Invocation5XXErrors', 'CPUUtilization', 'MemoryUtilization']

        for metric_name in metric_names:
            response = self.cloudwatch.get_metric_statistics(
                Namespace='AWS/SageMaker',
                MetricName=metric_name,
                Dimensions=[
                    {'Name': 'EndpointName', 'Value': endpoint_name},
                ],
                StartTime=start_time,
                EndTime=end_time,
                Period=3600,  # 1 hour
                Statistics=['Average', 'Sum', 'Maximum', 'Minimum']
            )

            metrics[metric_name] = response['Datapoints']

        return metrics

    def print_metrics_summary(self, endpoint_name: str, hours: int = 1):
        """
        Print a summary of recent metrics.

        Args:
            endpoint_name: Name of the SageMaker endpoint
            hours: Number of hours to look back
        """
        logger.info(f"\nMetrics summary for {endpoint_name} (last {hours} hour(s)):")
        logger.info("=" * 60)

        metrics = self.get_metrics(endpoint_name, hours)

        for metric_name, datapoints in metrics.items():
            if datapoints:
                avg = sum(d.get('Average', 0) for d in datapoints) / len(datapoints)
                max_val = max((d.get('Maximum', 0) for d in datapoints), default=0)
                min_val = min((d.get('Minimum', 0) for d in datapoints), default=0)
                total = sum(d.get('Sum', 0) for d in datapoints)

                logger.info(f"\n{metric_name}:")
                logger.info(f"  Average: {avg:.2f}")
                logger.info(f"  Maximum: {max_val:.2f}")
                logger.info(f"  Minimum: {min_val:.2f}")
                logger.info(f"  Total: {total:.2f}")
            else:
                logger.info(f"\n{metric_name}: No data available")

        logger.info("=" * 60)


def main():
    """Main function for monitoring setup."""
    import argparse

    parser = argparse.ArgumentParser(description='Setup monitoring for SageMaker endpoint')
    parser.add_argument('--endpoint-name', required=True, help='SageMaker endpoint name')
    parser.add_argument('--action', choices=['setup', 'metrics'],
                       default='setup', help='Action to perform')
    parser.add_argument('--sns-topic', help='SNS topic ARN for alarms')
    parser.add_argument('--region', default='us-east-1', help='AWS region')

    args = parser.parse_args()

    monitor = MonitoringSetup(args.region)

    if args.action == 'setup':
        # Create log group
        log_group = f"/aws/sagemaker/Endpoints/{args.endpoint_name}"
        monitor.create_log_group(log_group)

        # Create dashboard
        monitor.create_dashboard(args.endpoint_name)

        # Create alarms
        monitor.create_alarms(args.endpoint_name, args.sns_topic)

        logger.info("\nMonitoring setup complete!")

    elif args.action == 'metrics':
        monitor.print_metrics_summary(args.endpoint_name)


if __name__ == '__main__':
    main()
