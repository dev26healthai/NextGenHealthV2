variable "cell_id" {
  type        = string
  description = "Immutable regional cell identifier (e.g., cell-in-synthetic)."
}

variable "region" {
  type        = string
  description = "Single home region for all cell PHI storage and KMS keys."
}

variable "jurisdiction" {
  type        = string
  description = "Jurisdiction code bound to this cell (IN, EU, etc.)."
}

variable "kms_key_alias" {
  type        = string
  description = "Unique per-cell CMK alias."
}

variable "egress_allowlist" {
  type        = list(string)
  description = "Explicitly approved synthetic egress endpoints for this cell."
  default     = []
}

variable "approved_markets" {
  type        = list(string)
  description = "ISO-2 market codes homed inside this cell."
  default     = []
}

variable "synthetic_only" {
  type        = bool
  description = "Constitutional synthetic-only guard; must stay true without human G5 release approval."
  default     = true

  validation {
    condition     = var.synthetic_only == true
    error_message = "synthetic_only must be true in the synthetic Sprint/Phase-1 Terraform environment."
  }
}

variable "cross_region_failover_allowed" {
  type        = bool
  description = "Cross-region failover for PHI cells is prohibited (ARC-16 / REG-08)."
  default     = false

  validation {
    condition     = var.cross_region_failover_allowed == false
    error_message = "cross_region_failover_allowed must remain false to guarantee data residency."
  }
}

variable "cross_region_replication_allowed" {
  type        = bool
  description = "Cross-region replication of health data or backups is prohibited (GOP-08 / REG-08)."
  default     = false

  validation {
    condition     = var.cross_region_replication_allowed == false
    error_message = "cross_region_replication_allowed must remain false to guarantee cell isolation."
  }
}

variable "enable_live_endpoints" {
  type        = bool
  description = "Must remain false until external human release gates pass."
  default     = false

  validation {
    condition     = var.enable_live_endpoints == false
    error_message = "Live cloud endpoints cannot be enabled without human gate sign-off."
  }
}
