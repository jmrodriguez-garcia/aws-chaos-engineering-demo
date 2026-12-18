"""GET /api/status

Returns the instances per AZ with their health in the ALB, and the
scoreboard. It also stops the recovery timer when everything is healthy
again. CloudFront caches this answer for 2 seconds, so even with a lot of
people watching it runs at most a few times per second.
"""
import json
import os
import time
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

ASG_NAME = os.environ["ASG_NAME"]
TG_ARN = os.environ["TG_ARN"]
TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
SERVER_COOLDOWN = int(os.environ["SERVER_COOLDOWN"])
AZ_COOLDOWN = int(os.environ["AZ_COOLDOWN"])
AZ_PER_DAY = int(os.environ["AZ_PER_DAY"])

asg = boto3.client("autoscaling")
elb = boto3.client("elbv2")


def to_json(value):
    if isinstance(value, Decimal):
        return int(value)
    raise TypeError


def handler(event, context):
    now = int(time.time())
    stats = TABLE.get_item(Key={"pk": "stats"}).get("Item", {})

    groups = asg.describe_auto_scaling_groups(AutoScalingGroupNames=[ASG_NAME])["AutoScalingGroups"]
    online = bool(groups)
    instances, desired = [], 0
    if online:
        desired = groups[0]["DesiredCapacity"]
        health = {
            t["Target"]["Id"]: t["TargetHealth"]["State"]
            for t in elb.describe_target_health(TargetGroupArn=TG_ARN)["TargetHealthDescriptions"]
        }
        for i in groups[0]["Instances"]:
            instances.append({
                "id": i["InstanceId"],
                "az": i["AvailabilityZone"],
                "lifecycle": i["LifecycleState"],
                "health": health.get(i["InstanceId"], "launching"),
            })

    healthy = sum(1 for i in instances if i["health"] == "healthy")
    broken_since = stats.get("broken_since")

    # Recovered = the killed instances are gone and the ASG is full and healthy again
    victims = set(stats.get("victims", []))
    victims_gone = not victims & {i["id"] for i in instances}
    if online and broken_since and victims_gone and healthy >= desired and len(instances) == desired:
        seconds = now - int(broken_since)
        try:
            TABLE.update_item(
                Key={"pk": "stats"},
                UpdateExpression="REMOVE broken_since, victims SET last_recovery = :s "
                                 "ADD recoveries :one, recovery_total :s",
                ConditionExpression="broken_since = :b",
                ExpressionAttributeValues={":s": seconds, ":one": 1, ":b": broken_since},
            )
            # Best time so far
            TABLE.update_item(
                Key={"pk": "stats"},
                UpdateExpression="SET best_recovery = :s",
                ConditionExpression="attribute_not_exists(best_recovery) OR best_recovery > :s",
                ExpressionAttributeValues={":s": seconds},
            )
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
        stats = TABLE.get_item(Key={"pk": "stats"}).get("Item", {})
        broken_since = None

    recoveries = int(stats.get("recoveries", 0))
    last_attack = int(stats.get("last_attack", 0))
    body = {
        "online": online,
        "now": now,
        "desired": desired,
        "instances": instances,
        "recovering_for": now - int(broken_since) if broken_since else None,
        "last_target": stats.get("last_target"),
        "last_type": stats.get("last_type"),
        "attacks": int(stats.get("attacks", 0)),
        "last_recovery": stats.get("last_recovery"),
        "best_recovery": stats.get("best_recovery"),
        "avg_recovery": round(int(stats.get("recovery_total", 0)) / recoveries) if recoveries else None,
        "last_attack_ago": now - last_attack if last_attack else None,
        "az_left_today": AZ_PER_DAY - int(stats.get("az_count", 0))
        if stats.get("az_day") == time.strftime("%Y-%m-%d", time.gmtime(now)) else AZ_PER_DAY,
        "next_server_attack": max(0, last_attack + SERVER_COOLDOWN - now),
        "next_az_attack": max(0, last_attack + SERVER_COOLDOWN - now,
                              int(stats.get("last_az_attack", 0)) + AZ_COOLDOWN - now),
    }
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=to_json),
    }
