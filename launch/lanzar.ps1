<#
Launch day, start to finish: switch on the paid part, check it, record a real attack,
build the final reel, write the real numbers into the README and the cheat sheet,
commit and push.

  .\lanzar.ps1 -DryRun       Free test of every step: plan only, 5 s recording, test reel. Changes nothing.
  .\lanzar.ps1 -Confirmed    The real thing. Costs money (about $0.07/h, see the plan check).

Making the repo public is NOT done here: it is printed at the end as a manual step.
#>
param([switch]$DryRun, [switch]$Confirmed, [string]$Zone = "eu-west-1a")

$ErrorActionPreference = "Stop"
$Root    = Split-Path $PSScriptRoot -Parent
$Py      = "python"
$AwsProfile = "antigua"
$Region  = "eu-west-1"
$Stamp   = Get-Date -Format "yyyyMMdd-HHmm"
$Live    = Join-Path $Root "docs\reel\out\live-$Stamp"
$Final   = Join-Path $Root "docs\reel\out\reel_LIVE_FINAL_EN.mp4"

if (-not $DryRun -and -not $Confirmed) {
    Write-Host "Use -DryRun (free) or -Confirmed (switches on the paid part)."; exit 1
}
function Step($n, $text) { Write-Host "`n=== $n. $text ===" -ForegroundColor Cyan }
function Check($ok, $msg) { if (-not $ok) { Write-Host "STOP: $msg" -ForegroundColor Red; exit 1 } }

Set-Location $Root
New-Item -ItemType Directory -Force $Live | Out-Null
$Url = (terraform output -raw url).Trim()

# 1. Plan + check: only the expected paid resources, and the 72 h shutdown included
Step 1 "Plan with the paid switch on"
terraform plan -input=false -var enable_paid_resources=true -out paid.tfplan | Out-Null
Check ($LASTEXITCODE -eq 0) "terraform plan failed"
terraform show -json paid.tfplan | Out-File -Encoding utf8 "$Live\plan.json"
& $Py "$PSScriptRoot\check_plan.py" "$Live\plan.json" 72
Check ($LASTEXITCODE -eq 0) "the plan has something unexpected, nothing was applied"

if ($DryRun) {
    Remove-Item paid.tfplan
    Step 2 "(dry run) apply skipped"
    Step 3 "(dry run) wait skipped"
    Step 4 "(dry run) record 5 s of the panel, no attack"
    & $Py "$PSScriptRoot\live_test.py" dry $Url $Live
    Check ($LASTEXITCODE -eq 0) "recording failed"
    Step 5 "(dry run) AWS captures skipped"
    Step 6 "(dry run) build a test reel with the 5 s clip"
    & $Py "$PSScriptRoot\build_reel.py" $Live "$Live\reel_TEST.mp4"
    Check ($LASTEXITCODE -eq 0) "reel build failed"
    Step 7 "(dry run) what the docs would get"
    & $Py "$PSScriptRoot\fill_docs.py" $Live --dry
    Step 8 "(dry run) no commit, no push"
    Write-Host "`nDry run OK. Test reel: $Live\reel_TEST.mp4" -ForegroundColor Green
    exit 0
}

# 2. Apply (includes the automatic shutdown) and check the schedule really exists
Step 2 "Apply"
terraform apply -input=false paid.tfplan
Check ($LASTEXITCODE -eq 0) "terraform apply failed. Run: terraform apply -var enable_paid_resources=false"
Remove-Item paid.tfplan
$sched = aws scheduler get-schedule --name chaos-demo-shutdown --profile $AwsProfile --region $Region `
         --query "[ScheduleExpression,State]" --output text
Check ($LASTEXITCODE -eq 0) "the automatic shutdown schedule was not created"
Write-Host "Automatic shutdown: $sched (UTC)" -ForegroundColor Yellow

# 3. Wait for 2 healthy servers and /app/ answering through CloudFront
Step 3 "Wait until the site is up"
& $Py "$PSScriptRoot\live_test.py" wait $Url
Check ($LASTEXITCODE -eq 0) "the site did not come up"

# 4. Record the panel while killing the zone, and measure
Step 4 "Record the real attack on $Zone"
& $Py "$PSScriptRoot\live_test.py" record $Url $Live $Zone
Check ($LASTEXITCODE -eq 0) "the live test failed (the site stays on; look at the ASG)"

# 5. Raw AWS output for the README
Step 5 "AWS captures"
$Docs = Join-Path $Root "docs\live"
New-Item -ItemType Directory -Force $Docs | Out-Null
$tg = aws elbv2 describe-target-groups --names chaos-demo-tg --profile $AwsProfile --region $Region `
      --query "TargetGroups[0].TargetGroupArn" --output text
aws elbv2 describe-target-health --target-group-arn $tg --profile $AwsProfile --region $Region --output table |
    Out-File -Encoding utf8 "$Docs\target-health.txt"
aws autoscaling describe-scaling-activities --auto-scaling-group-name chaos-demo-asg --max-items 10 `
    --profile $AwsProfile --region $Region --query "Activities[].[StartTime,StatusCode,Description]" --output table |
    Out-File -Encoding utf8 "$Docs\asg-activity.txt"
$since = [DateTimeOffset]::UtcNow.AddMinutes(-30).ToUnixTimeMilliseconds()
aws logs filter-log-events --log-group-name /aws/lambda/chaos-demo-attack --start-time $since `
    --profile $AwsProfile --region $Region --query "events[].message" --output text |
    Out-File -Encoding utf8 "$Docs\attack-lambda-log.txt"
Copy-Item "$Live\results.json" "$Docs\results.json"
Write-Host "Saved in docs\live (screenshots of the console, if wanted, are manual)"

# 6. Final reel
Step 6 "Build the final reel"
& $Py "$PSScriptRoot\build_reel.py" $Live $Final
Check ($LASTEXITCODE -eq 0) "reel build failed (the recording is in $Live)"
New-Item -ItemType Directory -Force "$Root\docs\media" | Out-Null
# He chose the version with the 2 s hook
Copy-Item ($Final -replace "\.mp4$", "_HOOK.mp4") "$Root\docs\media\demo.mp4" -Force

# 7. Real numbers into README + cheat sheet, commit and push
Step 7 "README, cheat sheet, commit and push"
& $Py "$PSScriptRoot\fill_docs.py" $Live
Check ($LASTEXITCODE -eq 0) "could not fill the docs"
git add README.md docs/live docs/media/demo.mp4
git commit -q -m "Add live test results and demo video"
git push -q
Check ($LASTEXITCODE -eq 0) "git push failed (the commit is local)"

# 8. Left for the owner
Step 8 "Manual steps"
Write-Host "Reel for LinkedIn:  $Final"
Write-Host "Site:               $Url"
Write-Host "Shutdown at:        $sched (UTC)"
Write-Host "Make the repo public (only with Juanmi's OK): GitHub > Settings > General > Danger Zone > Change visibility"
Write-Host "After the 72 h: terraform destroy, then check there is nothing left."
