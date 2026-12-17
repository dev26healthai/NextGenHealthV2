#if canImport(SwiftUI)
import SwiftUI

/// Billing-, quota-, and LLM-independent emergency red-flag guidance card (PR-09, FSE-03).
public struct UrgentGuidanceView: View {
    public let emergencyContact: String
    public let localizedMessage: String

    public init(emergencyContact: String, localizedMessage: String) {
        self.emergencyContact = emergencyContact
        self.localizedMessage = localizedMessage
    }

    public var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("SYNTHETIC EMERGENCY GUIDANCE")
                .font(.caption2)
                .bold()
            Text(localizedMessage)
                .font(.footnote)
            Text("Local Emergency Resource: \(emergencyContact)")
                .font(.caption)
        }
        .padding(.horizontal, 12)
        .accessibilityElement(children: .combine)
    }
}
#endif
