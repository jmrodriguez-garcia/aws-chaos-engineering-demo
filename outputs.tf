output "url" {
  description = "The website"
  value       = "https://${aws_cloudfront_distribution.site.domain_name}"
}

output "cloudfront_id" {
  value = aws_cloudfront_distribution.site.id
}

output "site_bucket" {
  value = aws_s3_bucket.site.bucket
}

output "automatic_shutdown_at" {
  description = "When the paid part switches itself off (UTC)"
  value       = var.enable_paid_resources ? aws_scheduler_schedule.shutdown[0].schedule_expression : "switch is off"
}
