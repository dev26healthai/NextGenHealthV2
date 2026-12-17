# Residency-Isolated Regional Cell Infrastructure Module (ARC-16, REG-08, GOP-08)
# Guarantees single-region KMS, encrypted PG16 + NOBYPASSRLS marker, and zero cross-region replication.

resource "aws_kms_key" "cell_cmk" {
  description             = "Single-region CMK for ${var.cell_id} (${var.jurisdiction})"
  deletion_window_in_days = 30
  enable_key_rotation     = true
  multi_region            = false

  tags = {
    CellId        = var.cell_id
    Jurisdiction  = var.jurisdiction
    SyntheticOnly = tostring(var.synthetic_only)
    DataPlane     = "regional-phi-isolated"
  }
}

resource "aws_kms_alias" "cell_cmk_alias" {
  name          = var.kms_key_alias
  target_key_id = aws_kms_key.cell_cmk.key_id
}

resource "aws_rds_cluster" "cell_pg16" {
  cluster_identifier              = "${var.cell_id}-pg16"
  engine                          = "aurora-postgresql"
  engine_version                  = "16.4"
  database_name                   = "health_intel_cell"
  storage_encrypted               = true
  kms_key_id                      = aws_kms_key.cell_cmk.arn
  backup_retention_period         = 35
  deletion_protection             = true
  apply_immediately               = false
  enable_global_write_forwarding  = false

  tags = {
    CellId                  = var.cell_id
    RlsMode                 = "FORCE_RLS_NOBYPASSRLS"
    CrossRegionReplication  = "disabled"
    CrossRegionFailover     = "disabled"
    SyntheticOnly           = tostring(var.synthetic_only)
  }
}

resource "aws_s3_bucket" "raw_vault" {
  bucket        = "${var.cell_id}-raw-vault"
  force_destroy = false

  tags = {
    CellId                 = var.cell_id
    Jurisdiction           = var.jurisdiction
    CrossRegionReplication = "disabled"
    SyntheticOnly          = tostring(var.synthetic_only)
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "raw_vault_sse" {
  bucket = aws_s3_bucket.raw_vault.id

  rule {
    apply_server_side_encryption_by_default {
      kms_master_key_id = aws_kms_key.cell_cmk.arn
      sse_algorithm     = "aws:kms"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "raw_vault_pab" {
  bucket                  = aws_s3_bucket.raw_vault.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

locals {
  cell_residency_policy = {
    cell_id                        = var.cell_id
    region                         = var.region
    jurisdiction                   = var.jurisdiction
    kms_key_alias                  = var.kms_key_alias
    cross_region_failover_allowed  = var.cross_region_failover_allowed
    cross_region_replication_allowed = var.cross_region_replication_allowed
    egress_allowlist               = var.egress_allowlist
    approved_markets               = var.approved_markets
  }
}
