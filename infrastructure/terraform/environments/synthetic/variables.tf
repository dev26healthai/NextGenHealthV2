variable "synthetic_only" {
  type    = bool
  default = true

  validation {
    condition     = var.synthetic_only == true
    error_message = "SYNTHETIC_ONLY=true is mandatory for this environment."
  }
}
