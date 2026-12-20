"""Amazon SNS alerting helper with safe local fallback when SNS_TOPIC_ARN is unset."""

from __future__ import annotations

import os
import re
from typing import Any

try:
    import boto3
except ImportError:
    boto3 = None

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_EMAIL_LENGTH = 254
MAX_CITY_NAME_LENGTH = 100


class AlertService:
    """Subscribe email endpoints and publish fog/smog shift alerts via Amazon SNS."""

    def __init__(self, topic_arn: str | None = None) -> None:
        self.topic_arn = (topic_arn or os.environ.get("SNS_TOPIC_ARN", "")).strip()
        self._client = boto3.client("sns") if (self.topic_arn and boto3 is not None) else None

    @property
    def is_live_aws(self) -> bool:
        return self._client is not None

    def subscribe_email(self, email: str, city: str, threshold_score: int = 60) -> dict[str, Any]:
        cleaned_email = email.strip()
        if len(cleaned_email) > MAX_EMAIL_LENGTH:
            raise ValueError(f"Email address must be {MAX_EMAIL_LENGTH} characters or fewer.")
        if not EMAIL_PATTERN.match(cleaned_email):
            raise ValueError("Enter a valid email address for fog alerts.")

        cleaned_city = city.strip() or "Delhi"
        if len(cleaned_city) > MAX_CITY_NAME_LENGTH:
            raise ValueError(f"City name must be {MAX_CITY_NAME_LENGTH} characters or fewer.")
        threshold = max(20, min(100, int(threshold_score)))

        if self._client is not None:
            resp = self._client.subscribe(
                TopicArn=self.topic_arn,
                Protocol="email",
                Endpoint=cleaned_email,
                ReturnSubscriptionArn=True,
            )
            return {
                "status": "pending_confirmation",
                "mode": "aws-sns",
                "email": cleaned_email,
                "city": cleaned_city,
                "thresholdScore": threshold,
                "subscriptionArn": resp.get("SubscriptionArn", "pending confirmation"),
                "message": (
                    f"AWS SNS confirmation email sent to {cleaned_email}. "
                    f"Confirm once to receive {cleaned_city} window alerts (threshold < {threshold})."
                ),
            }

        return {
            "status": "simulated_subscribed",
            "mode": "local-simulated",
            "email": cleaned_email,
            "city": cleaned_city,
            "thresholdScore": threshold,
            "subscriptionArn": "local-demo-subscription",
            "message": (
                f"Local preview: registered {cleaned_email} for {cleaned_city} alerts "
                f"(configure SNS_TOPIC_ARN in AWS for live email delivery)."
            ),
        }

    def publish_alert(self, subject: str, message: str) -> dict[str, Any]:
        safe_subject = subject[:98]
        if self._client is not None:
            resp = self._client.publish(
                TopicArn=self.topic_arn,
                Subject=safe_subject,
                Message=message,
            )
            return {
                "sent": True,
                "mode": "aws-sns",
                "messageId": resp.get("MessageId", ""),
                "subject": safe_subject,
            }

        return {
            "sent": True,
            "mode": "local-simulated",
            "messageId": "local-demo-alert",
            "subject": safe_subject,
            "preview": message,
        }
