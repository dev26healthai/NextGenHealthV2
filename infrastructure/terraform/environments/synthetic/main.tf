# Blueprint v1.6 Synthetic Environment Topology (Zero-PHI Control Plane + Isolated IN & EU Cells)

module "global_control_plane" {
  source                 = "../../modules/global-control-plane"
  synthetic_only         = var.synthetic_only
  phi_storage_prohibited = true
}

module "cell_in_synthetic" {
  source                           = "../../modules/regional-cell"
  cell_id                          = "cell-in-synthetic"
  region                           = "ap-south-1"
  jurisdiction                     = "IN"
  kms_key_alias                    = "alias/hip-synthetic-in-kms"
  synthetic_only                   = var.synthetic_only
  cross_region_failover_allowed    = false
  cross_region_replication_allowed = false
  enable_live_endpoints            = false
  egress_allowlist                 = ["https://synthetic-in-llm.invalid", "https://synthetic-in-ocr.invalid"]
  approved_markets                 = ["IN"]
}

module "cell_eu_synthetic" {
  source                           = "../../modules/regional-cell"
  cell_id                          = "cell-eu-synthetic"
  region                           = "eu-central-1"
  jurisdiction                     = "EU"
  kms_key_alias                    = "alias/hip-synthetic-eu-kms"
  synthetic_only                   = var.synthetic_only
  cross_region_failover_allowed    = false
  cross_region_replication_allowed = false
  enable_live_endpoints            = false
  egress_allowlist                 = ["https://synthetic-eu-llm.invalid", "https://synthetic-eu-ocr.invalid"]
  approved_markets                 = ["DE"]
}
