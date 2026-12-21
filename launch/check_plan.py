"""Checks a Terraform plan (JSON from `terraform show -json`) before switching the paid part on.

Fails if the plan destroys or replaces anything, or creates a resource type that
is not on the expected list. Prints a cost estimate for the live window.

Usage: python check_plan.py plan.json [hours]
"""
import json
import sys

# Resource types the paid switch is expected to create
EXPECTED_NEW = {
    "aws_lb", "aws_lb_listener", "aws_lb_listener_rule", "aws_autoscaling_group",
    "aws_lambda_function", "aws_iam_role", "aws_iam_role_policy",
    "aws_iam_role_policy_attachment", "aws_cloudwatch_log_group", "aws_scheduler_schedule",
}
# Things that must never show up (expensive or not part of this project)
FORBIDDEN = {"aws_nat_gateway", "aws_eip", "aws_db_instance", "aws_rds_cluster", "aws_instance"}

# eu-west-1 prices (USD/hour), checked December 2026
PRICES = {
    "ALB (hour + ~1 LCU)": 0.0252 + 0.008,
    "2 x EC2 t4g.micro": 2 * 0.0092,
    "Public IPv4: 2 on the ALB + 2 on the EC2": 4 * 0.005,
}


def main():
    plan = json.load(open(sys.argv[1], encoding="utf-8-sig"))
    hours = float(sys.argv[2]) if len(sys.argv) > 2 else 72
    problems, created, updated = [], [], []

    for rc in plan.get("resource_changes", []):
        actions = rc["change"]["actions"]
        if actions == ["no-op"] or actions == ["read"]:
            continue
        if "delete" in actions:
            problems.append(f"destroys or replaces {rc['address']} ({actions})")
        elif actions == ["create"]:
            created.append(rc["address"])
            if rc["type"] in FORBIDDEN:
                problems.append(f"FORBIDDEN resource: {rc['address']}")
            elif rc["type"] not in EXPECTED_NEW:
                problems.append(f"unexpected new resource: {rc['address']}")
        elif actions == ["update"]:
            updated.append(rc["address"])

    print(f"Will create ({len(created)}):")
    for a in created:
        print("  +", a)
    if updated:
        print(f"Will update in place ({len(updated)}):")
        for a in updated:
            print("  ~", a)
    if not any(a.startswith("aws_scheduler_schedule.shutdown") for a in created):
        problems.append("the automatic shutdown schedule is NOT in the plan")

    per_hour = sum(PRICES.values())
    print("\nEstimated cost:")
    for k, v in PRICES.items():
        print(f"  {k:<42} ${v:.4f}/h")
    print(f"  {'TOTAL':<42} ${per_hour:.4f}/h  ->  ${per_hour * hours:.2f} for {hours:g} h"
          " (paid from the Free plan credits)")

    if problems:
        print("\nSTOP. The plan has something unexpected:")
        for p in problems:
            print("  !", p)
        sys.exit(1)
    print("\nPlan OK: only the expected paid resources.")


if __name__ == "__main__":
    main()
