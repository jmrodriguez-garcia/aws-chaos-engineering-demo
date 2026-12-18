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
