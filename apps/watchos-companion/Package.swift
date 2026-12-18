// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "HealthCompanionWatch",
    platforms: [
        .watchOS(.v10),
        .macOS(.v14)
    ],
    products: [
        .library(name: "HealthCompanionWatch", targets: ["HealthCompanionWatch"])
    ],
    targets: [
        .target(
            name: "HealthCompanionWatch",
            path: "Sources/HealthCompanionWatch"
        ),
        .testTarget(
            name: "HealthCompanionWatchTests",
            dependencies: ["HealthCompanionWatch"],
            path: "Tests/HealthCompanionWatchTests"
        )
    ]
)
