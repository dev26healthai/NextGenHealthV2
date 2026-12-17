# Zero-PHI Global Control Plane Module (Blueprint v1.6 Ch. 38)
# Publishes strictly non-PHI metadata: signed locale packs, market manifests, compatibility, policies, and kill switches.

resource "aws_ssm_parameter" "control_plane_boundary" {
  name  = "/hip/synthetic/global-control-plane/phi-boundary"
  type  = "String"
  value = jsonencode({
    phi_allowed            = false
    phi_storage_prohibited = var.phi_storage_prohibited
    synthetic_only         = var.synthetic_only
    managed_registries     = [
      "gate_registry",
      "market_manifests",
      "signed_locale_packs",
      "compatibility_profiles",
      "feature_policies",
      "global_kill_switches"
    ]
  })
}
