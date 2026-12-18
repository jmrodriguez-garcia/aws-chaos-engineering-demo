"""POST /api/attack  body: {"type": "server"} or {"type": "az"}

Kills a random instance of the ASG, or starts an AWS FIS experiment
that kills every instance in one AZ. One attack at a time for everybody
(cooldown), so nobody can take the whole site down by clicking fast.
"""
import json
import os
import random
import time

import boto3
from botocore.exceptions import ClientError

ASG_NAME = os.environ["ASG_NAME"]
TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
FIS_TEMPLATES = json.loads(os.environ["FIS_TEMPLATES"])  # {"eu-west-1a": "EXT...", ...}
SERVER_COOLDOWN = int(os.environ["SERVER_COOLDOWN"])
AZ_COOLDOWN = int(os.environ["AZ_COOLDOWN"])
AZ_PER_DAY = int(os.environ["AZ_PER_DAY"])

asg = boto3.client("autoscaling")
ec2 = boto3.client("ec2")
fis = boto3.client("fis")


def reply(code, body):
    return {
        "statusCode": code,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
        "body": json.dumps(body),
    }


def handler(event, context):
    try:
        kind = json.loads(event.get("body") or "{}").get("type", "server")
    except json.JSONDecodeError:
        kind = "server"
    if kind not in ("server", "az"):
        return reply(400, {"error": "type must be server or az"})

    now = int(time.time())
    today = time.strftime("%Y-%m-%d", time.gmtime(now))

    groups = asg.describe_auto_scaling_groups(AutoScalingGroupNames=[ASG_NAME])["AutoScalingGroups"]
    if not groups:
        return reply(503, {"error": "La web está apagada ahora mismo"})
    alive = [i for i in groups[0]["Instances"] if i["LifecycleState"] == "InService"]
    if not alive:
        return reply(409, {"error": "Ya está todo caído, espera a que se recupere"})

    # Take the "attack slot" in DynamoDB. The condition makes it atomic:
    # if two people click at the same time only one wins.
    # Any attack waits SERVER_COOLDOWN after the previous one.
    # Killing a whole AZ also waits AZ_COOLDOWN after the previous AZ attack.
    condition = "(attribute_not_exists(last_attack) OR last_attack < :limit)"
    values = {":now": now, ":limit": now - SERVER_COOLDOWN, ":one": 1}
    update = "SET last_attack = :now ADD attacks :one"
    if kind == "az":
        condition += (" AND (attribute_not_exists(last_az_attack) OR last_az_attack < :az_limit)"
                      " AND (attribute_not_exists(az_day) OR az_day <> :today OR az_count < :max)")
        values.update({":az_limit": now - AZ_COOLDOWN, ":today": today, ":max": AZ_PER_DAY})
        update = "SET last_attack = :now, last_az_attack = :now ADD attacks :one"
    try:
        item = TABLE.update_item(
            Key={"pk": "stats"},
            UpdateExpression=update,
            ConditionExpression=condition,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_OLD",
        ).get("Attributes", {})
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return reply(429, {"error": "Alguien se te ha adelantado. Espera al siguiente ataque"})
        raise

    if kind == "server":
        victim = random.choice(alive)
        ec2.terminate_instances(InstanceIds=[victim["InstanceId"]])
        target = {"instance": victim["InstanceId"], "az": victim["AvailabilityZone"]}
        victims = [victim["InstanceId"]]
    else:
        az = random.choice(sorted({i["AvailabilityZone"] for i in alive}))
        fis.start_experiment(experimentTemplateId=FIS_TEMPLATES[az])
        target = {"az": az}
        victims = [i["InstanceId"] for i in alive if i["AvailabilityZone"] == az]
        # Count AZ attacks per day (FIS costs money per experiment)
        if item.get("az_day") == today:
            TABLE.update_item(Key={"pk": "stats"}, UpdateExpression="ADD az_count :one",
                              ExpressionAttributeValues={":one": 1})
        else:
            TABLE.update_item(Key={"pk": "stats"}, UpdateExpression="SET az_day = :d, az_count = :one",
                              ExpressionAttributeValues={":d": today, ":one": 1})

    # Start the recovery timer (only if one isn't already running)
    TABLE.update_item(
        Key={"pk": "stats"},
        UpdateExpression="SET broken_since = if_not_exists(broken_since, :now), last_target = :t, "
                         "last_type = :k, victims = list_append(if_not_exists(victims, :empty), :v)",
        ExpressionAttributeValues={":now": now, ":t": target, ":k": kind, ":v": victims, ":empty": []},
    )
    return reply(200, {"ok": True, "type": kind, "target": target})
