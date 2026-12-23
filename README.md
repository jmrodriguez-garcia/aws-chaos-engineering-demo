# AWS Chaos Engineering Demo

A public website with a red button. Each click killed a real server on AWS, or a whole Availability Zone, and a live panel showed how the site kept answering from the other zone and how many seconds it took to heal itself.

> **The demo is offline.** It was live on AWS from 22 to 23 December 2026 and was then deleted with `terraform destroy`, so nothing is left running or billing. The results and the video below are from that run. `terraform apply` brings it back.

I built it after my [3-tier project](https://github.com/jmrodriguez-garcia/aws-3tier-terraform). There I tested the failures myself; here anybody could try.

## Live test (22 Dec 2026)

Whole-zone failure (eu-west-1a), measured from the browser through CloudFront:

- **Failover:** 17.9 s until every answer came from the other zone.
- **Back to 100%:** 89 s until the Auto Scaling Group was full and healthy again.
- **Failed requests during the test:** 11.

Video: [docs/media/demo.mp4](docs/media/demo.mp4) · Raw output: [docs/live/](docs/live/)

## How it works

```
Browser ──HTTPS──> CloudFront ──┬── /          -> S3 (the panel: html, css, js)
                                ├── /api/*     -> API Gateway -> Lambda (status / attack)
                                └── /app/*     -> ALB -> EC2 in 2 AZs (Auto Scaling)
```

- **The site:** 2 small EC2 instances (t4g.micro), one per AZ, behind an ALB, in an Auto Scaling Group with ELB health checks.
- **The button:** `POST /api/attack` calls a Lambda that terminates a random instance, or every instance in one AZ (a whole-zone failure).
- **The panel:** asks `/api/status` every 2 seconds (instances per AZ and their health in the ALB) and calls the site every second to show which instance answered.
- **The timer:** starts with the attack and stops when the killed instances are gone and the ASG is full and healthy again. Times are saved in DynamoDB (last, average, best).

## Making recovery fast

- Health checks every 5 s, 2 failures to mark an instance as unhealthy, 5 s deregistration delay.
- The app is a small `python3` server (already in Amazon Linux 2023), so there's nothing to install at boot.

## Keeping it safe and cheap

- **One attack at a time for everybody:** 2 minutes between attacks, 10 minutes between AZ attacks, max 20 AZ attacks per day. The cooldown is a conditional write in DynamoDB, so two clicks at the same time can't both win.
- **Least privilege:** the attack Lambda can only terminate instances tagged `Project = chaos-demo`. (No AWS FIS: it is not available on the AWS Free plan, so the Lambda terminates the zone itself.)
- **Only CloudFront reaches the ALB:** the ALB security group only allows the CloudFront prefix list, and the ALB returns 403 unless the request has a secret header that CloudFront adds.
- **The status is cached 2 s in CloudFront**, so the Lambda runs a few times per second at most no matter how many people are watching. API Gateway also has rate limits.
- **No NAT Gateway:** the instances are in public subnets but their security group only accepts the ALB. It's a trade-off to keep the cost low.
- **Paid resources behind a switch** (`enable_paid_resources`): ALB and EC2 cost per hour (about $1.5-2/day). Everything else is pay per use.
- **Automatic shutdown:** when the paid part is switched on, EventBridge Scheduler creates a one-time schedule. After 72 hours it runs a Lambda that scales the ASG to 0 and deletes the ALB, so nothing billed by the hour can be forgotten.

## Usage

```bash
terraform init
terraform apply                                   # free part: VPC, Lambdas, API, CloudFront...
terraform apply -var="enable_paid_resources=true" # the site and the button work
terraform apply -var="enable_paid_resources=false" # turn it off again
```

After the first apply, set the repo variables `AWS_ROLE_ARN`, `SITE_BUCKET` and `CLOUDFRONT_ID` from the outputs so the deploy workflow can upload the panel.

## Author

Juan Miguel Rodríguez · [GitHub](https://github.com/jmrodriguez-garcia)
