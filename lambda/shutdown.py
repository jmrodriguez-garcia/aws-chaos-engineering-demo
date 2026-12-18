"""Safety net: switches off everything that is billed by the hour.

EventBridge Scheduler runs this once, a fixed number of hours after the paid
part was switched on. It scales the Auto Scaling group to 0 (so the EC2
instances are terminated) and deletes the load balancer. After that, run
`terraform apply` with enable_paid_resources=false (or destroy) to bring the
state back in line.
"""
import os

import boto3

asg = boto3.client("autoscaling")
elb = boto3.client("elbv2")


def handler(event, context):
    asg_name = os.environ["ASG_NAME"]
    alb_arn = os.environ["ALB_ARN"]
    done = []

    asg.update_auto_scaling_group(
        AutoScalingGroupName=asg_name, MinSize=0, MaxSize=0, DesiredCapacity=0
    )
    done.append(f"ASG {asg_name} scaled to 0")

    try:
        elb.delete_load_balancer(LoadBalancerArn=alb_arn)
        done.append("load balancer deleted")
    except elb.exceptions.LoadBalancerNotFoundException:
        done.append("load balancer was already gone")

    print("; ".join(done))
    return {"done": done}
