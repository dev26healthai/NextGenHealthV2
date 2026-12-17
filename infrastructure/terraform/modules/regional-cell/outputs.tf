output "cell_id" {
  value = var.cell_id
}

output "kms_key_arn" {
  value = aws_kms_key.cell_cmk.arn
}

output "residency_policy" {
  value = local.cell_residency_policy
}
