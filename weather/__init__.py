"""
weather — Automatic Weather System (AWS) integration package.

This package provides the foundational schema, normalizer, quality
control, store, and aggregation components for ingesting and processing
Automatic Weather System data.
"""

from .aws_schema import AwsWeatherPayload
from .aws_normalizer import normalize_aws_payload
from .aws_quality_control import quality_check_weather_observation
from .aws_aggregator import aggregate_aws_to_daily

__all__ = [
    "AwsWeatherPayload",
    "normalize_aws_payload",
    "quality_check_weather_observation",
    "aggregate_aws_to_daily",
]