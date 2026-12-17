variable "synthetic_only" {
  type    = bool
  default = true

  validation {
    condition     = var.synthetic_only == true
    error_message = "Global control plane operates in SYNTHETIC_ONLY mode."
  }
}

variable "phi_storage_prohibited" {
  type        = bool
  description = "Global control plane must never store PHI or health telemetry."
  default     = true

  validation {
    condition     = var.phi_storage_prohibited == true
    error_message = "phi_storage_prohibited must always be true on the global control plane."
  }
}
