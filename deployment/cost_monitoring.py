"""
Cost monitoring and budget setup for SageMaker deployments.
"""

import boto3
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import yaml
import os
import json

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class CostMonitor:
    """Monitor and manage costs for SageMaker deployments."""

    def __init__(self, region: str = 'us-east-1', config_path: str = '../config/config.yaml'):
        """
        Initialize cost monitor.

        Args:
            region: AWS region
            config_path: Path to configuration file
        """
        self.region = region
        self.session = boto3.Session(region_name=region)
        self.ce = self.session.client('ce', region_name='us-east-1')  # Cost Explorer is only in us-east-1
        self.budgets = self.session.client('budgets', region_name='us-east-1')  # Budgets is only in us-east-1
        self.sns = self.session.client('sns', region_name=region)
        self.sts = self.session.client('sts')

        # Load config
        config_file = os.path.join(os.path.dirname(__file__), config_path)
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)

        self.cost_config = self.config.get('cost', {})
        self.account_id = self.sts.get_caller_identity()['Account']

    def create_budget(self, budget_name: Optional[str] = None,
                     limit: Optional[float] = None,
                     notification_email: Optional[str] = None):
        """
        Create AWS Budget for cost monitoring.

        Args:
            budget_name: Name of the budget
            limit: Monthly budget limit in USD
            notification_email: Email for budget notifications
        """
        budget_name = budget_name or self.cost_config.get('budget_name', 'sagemaker-deployment-budget')
        limit = limit or self.cost_config.get('monthly_limit', 100)
        notification_email = notification_email or self.cost_config.get('notification_email')

        if not notification_email:
            logger.error("Notification email is required")
            return

        logger.info(f"Creating budget: {budget_name}")
        logger.info(f"Monthly limit: ${limit}")

        # Budget structure
        budget = {
            'BudgetName': budget_name,
            'BudgetLimit': {
                'Amount': str(limit),
                'Unit': 'USD'
            },
            'TimeUnit': 'MONTHLY',
            'BudgetType': 'COST',
            'CostFilters': {
                'Service': ['Amazon SageMaker']
            }
        }

        # Notification configuration
        notifications = [
            {
                'Notification': {
                    'NotificationType': 'ACTUAL',
                    'ComparisonOperator': 'GREATER_THAN',
                    'Threshold': self.cost_config.get('alert_threshold', 80),
                    'ThresholdType': 'PERCENTAGE'
                },
                'Subscribers': [
                    {
                        'SubscriptionType': 'EMAIL',
                        'Address': notification_email
                    }
                ]
            },
            {
                'Notification': {
                    'NotificationType': 'FORECASTED',
                    'ComparisonOperator': 'GREATER_THAN',
                    'Threshold': 100,
                    'ThresholdType': 'PERCENTAGE'
                },
                'Subscribers': [
                    {
                        'SubscriptionType': 'EMAIL',
                        'Address': notification_email
                    }
                ]
            }
        ]

        try:
            # Create budget
            self.budgets.create_budget(
                AccountId=self.account_id,
                Budget=budget,
                NotificationsWithSubscribers=[
                    {
                        'Notification': notif['Notification'],
                        'Subscribers': notif['Subscribers']
                    }
                    for notif in notifications
                ]
            )
            logger.info(f"Budget created successfully: {budget_name}")
            logger.info(f"Notifications will be sent to: {notification_email}")

        except self.budgets.exceptions.DuplicateRecordException:
            logger.warning(f"Budget already exists: {budget_name}")
            logger.info("Use update_budget() to modify existing budget")

        except Exception as e:
            logger.error(f"Error creating budget: {e}")

    def get_cost_and_usage(self, days: int = 30, service: str = 'Amazon SageMaker') -> Dict:
        """
        Get cost and usage data.

        Args:
            days: Number of days to look back
            service: AWS service to filter (default: Amazon SageMaker)

        Returns:
            Cost and usage data
        """
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=days)

        logger.info(f"Retrieving cost data from {start_date} to {end_date}")

        try:
            response = self.ce.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity='DAILY',
                Metrics=['UnblendedCost', 'UsageQuantity'],
                Filter={
                    'Dimensions': {
                        'Key': 'SERVICE',
                        'Values': [service]
                    }
                },
                GroupBy=[
                    {
                        'Type': 'DIMENSION',
                        'Key': 'USAGE_TYPE'
                    }
                ]
            )

            return response['ResultsByTime']

        except Exception as e:
            logger.error(f"Error retrieving cost data: {e}")
            return {}

    def get_forecast(self, days: int = 30) -> Dict:
        """
        Get cost forecast.

        Args:
            days: Number of days to forecast

        Returns:
            Forecast data
        """
        start_date = datetime.now().date()
        end_date = start_date + timedelta(days=days)

        logger.info(f"Retrieving cost forecast from {start_date} to {end_date}")

        try:
            response = self.ce.get_cost_forecast(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Metric='UNBLENDED_COST',
                Granularity='DAILY',
                Filter={
                    'Dimensions': {
                        'Key': 'SERVICE',
                        'Values': ['Amazon SageMaker']
                    }
                }
            )

            return response

        except Exception as e:
            logger.error(f"Error retrieving forecast: {e}")
            return {}

    def print_cost_summary(self, days: int = 30):
        """
        Print a summary of costs.

        Args:
            days: Number of days to summarize
        """
        logger.info(f"\nCost Summary - Last {days} days")
        logger.info("=" * 60)

        # Get cost data
        results = self.get_cost_and_usage(days)

        if not results:
            logger.info("No cost data available")
            return

        total_cost = 0.0
        daily_costs = []

        for result in results:
            date = result['TimePeriod']['Start']
            cost = float(result['Total']['UnblendedCost']['Amount'])
            total_cost += cost
            daily_costs.append((date, cost))

            if cost > 0:
                logger.info(f"{date}: ${cost:.2f}")

        logger.info("-" * 60)
        logger.info(f"Total Cost: ${total_cost:.2f}")
        logger.info(f"Average Daily Cost: ${total_cost/days:.2f}")
        logger.info(f"Projected Monthly Cost: ${(total_cost/days)*30:.2f}")

        # Get forecast
        forecast = self.get_forecast(30)
        if forecast and 'Total' in forecast:
            forecast_amount = float(forecast['Total']['Amount'])
            logger.info(f"\nForecasted 30-day Cost: ${forecast_amount:.2f}")

        logger.info("=" * 60)

    def get_endpoint_costs(self, endpoint_name: str, days: int = 7) -> Dict:
        """
        Get costs for a specific endpoint (approximation using tags if available).

        Args:
            endpoint_name: Name of the endpoint
            days: Number of days to analyze

        Returns:
            Cost data
        """
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=days)

        logger.info(f"Retrieving costs for endpoint: {endpoint_name}")

        try:
            # Try to filter by tags (requires tags to be set)
            response = self.ce.get_cost_and_usage(
                TimePeriod={
                    'Start': start_date.strftime('%Y-%m-%d'),
                    'End': end_date.strftime('%Y-%m-%d')
                },
                Granularity='DAILY',
                Metrics=['UnblendedCost'],
                Filter={
                    'And': [
                        {
                            'Dimensions': {
                                'Key': 'SERVICE',
                                'Values': ['Amazon SageMaker']
                            }
                        },
                        {
                            'Tags': {
                                'Key': 'EndpointName',
                                'Values': [endpoint_name]
                            }
                        }
                    ]
                }
            )

            return response['ResultsByTime']

        except Exception as e:
            logger.warning(f"Could not retrieve endpoint-specific costs: {e}")
            logger.info("Note: Tag-based cost filtering requires proper tagging")
            return {}

    def create_cost_anomaly_monitor(self, monitor_name: Optional[str] = None):
        """
        Create AWS Cost Anomaly Detection monitor.

        Args:
            monitor_name: Name of the monitor
        """
        monitor_name = monitor_name or 'SageMaker-Cost-Anomaly-Monitor'

        logger.info(f"Creating cost anomaly monitor: {monitor_name}")

        try:
            response = self.ce.create_anomaly_monitor(
                AnomalyMonitor={
                    'MonitorName': monitor_name,
                    'MonitorType': 'DIMENSIONAL',
                    'MonitorDimension': 'SERVICE',
                    'MonitorSpecification': {
                        'Dimensions': {
                            'Key': 'SERVICE',
                            'Values': ['Amazon SageMaker']
                        }
                    }
                }
            )

            logger.info(f"Cost anomaly monitor created: {response['MonitorArn']}")

        except Exception as e:
            logger.error(f"Error creating anomaly monitor: {e}")

    def estimate_endpoint_cost(self, instance_type: str, instance_count: int,
                              hours_per_day: int = 24) -> Dict:
        """
        Estimate endpoint running costs.

        Args:
            instance_type: EC2 instance type
            instance_count: Number of instances
            hours_per_day: Hours per day the endpoint runs

        Returns:
            Cost estimates
        """
        # Hourly costs (approximate, varies by region)
        hourly_costs = {
            'ml.t3.medium': 0.05,
            'ml.t3.large': 0.10,
            'ml.t3.xlarge': 0.20,
            'ml.m5.large': 0.115,
            'ml.m5.xlarge': 0.23,
            'ml.m5.2xlarge': 0.46,
            'ml.g4dn.xlarge': 0.736,
            'ml.g4dn.2xlarge': 1.20,
            'ml.g4dn.4xlarge': 1.686,
            'ml.p3.2xlarge': 3.825,
            'ml.p3.8xlarge': 14.688
        }

        hourly_cost = hourly_costs.get(instance_type, 0.10)

        daily_cost = hourly_cost * instance_count * hours_per_day
        monthly_cost = daily_cost * 30
        yearly_cost = daily_cost * 365

        return {
            'instance_type': instance_type,
            'instance_count': instance_count,
            'hours_per_day': hours_per_day,
            'hourly_cost_per_instance': hourly_cost,
            'daily_cost': daily_cost,
            'monthly_cost': monthly_cost,
            'yearly_cost': yearly_cost,
            'currency': 'USD'
        }

    def print_cost_estimate(self, instance_type: str, instance_count: int):
        """Print cost estimate."""
        estimate = self.estimate_endpoint_cost(instance_type, instance_count)

        logger.info("\nCost Estimate")
        logger.info("=" * 60)
        logger.info(f"Instance Type: {estimate['instance_type']}")
        logger.info(f"Instance Count: {estimate['instance_count']}")
        logger.info(f"Hourly Cost per Instance: ${estimate['hourly_cost_per_instance']:.3f}")
        logger.info("-" * 60)
        logger.info(f"Daily Cost (24/7): ${estimate['daily_cost']:.2f}")
        logger.info(f"Monthly Cost (24/7): ${estimate['monthly_cost']:.2f}")
        logger.info(f"Yearly Cost (24/7): ${estimate['yearly_cost']:.2f}")
        logger.info("=" * 60)
        logger.info("\nCost Optimization Tips:")
        logger.info("- Use auto-scaling to scale down during low traffic")
        logger.info("- Consider using Spot instances for non-critical workloads")
        logger.info("- Use smaller instance types for lower QPS requirements")
        logger.info("- Delete endpoints when not in use")
        logger.info("=" * 60)


def main():
    """Main function for cost monitoring."""
    import argparse

    parser = argparse.ArgumentParser(description='Monitor SageMaker deployment costs')
    parser.add_argument('--action', choices=['budget', 'summary', 'estimate', 'forecast'],
                       required=True, help='Action to perform')
    parser.add_argument('--email', help='Email for budget notifications')
    parser.add_argument('--limit', type=float, help='Monthly budget limit')
    parser.add_argument('--days', type=int, default=30, help='Number of days for analysis')
    parser.add_argument('--instance-type', help='Instance type for estimate')
    parser.add_argument('--instance-count', type=int, default=1, help='Instance count for estimate')
    parser.add_argument('--region', default='us-east-1', help='AWS region')

    args = parser.parse_args()

    monitor = CostMonitor(args.region)

    if args.action == 'budget':
        if not args.email:
            logger.error("--email is required for budget creation")
            return

        monitor.create_budget(
            limit=args.limit,
            notification_email=args.email
        )

    elif args.action == 'summary':
        monitor.print_cost_summary(args.days)

    elif args.action == 'estimate':
        if not args.instance_type:
            logger.error("--instance-type is required for estimate")
            return

        monitor.print_cost_estimate(args.instance_type, args.instance_count)

    elif args.action == 'forecast':
        forecast = monitor.get_forecast(args.days)
        if forecast and 'Total' in forecast:
            amount = float(forecast['Total']['Amount'])
            logger.info(f"\nForecasted {args.days}-day cost: ${amount:.2f}")
        else:
            logger.info("Forecast data not available")


if __name__ == '__main__':
    main()
