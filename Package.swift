// swift-tools-version: 5.9
import PackageDescription

// At the repository root, because Swift Package Manager only finds a remote package's manifest there.
let sources = "Packages/Whoop5Protocol/Sources"

let package = Package(
    name: "Whoop5Protocol",
    products: [
        .library(name: "Whoop5Protocol", targets: ["Whoop5Protocol"]),
        .executable(name: "whoop5-decode", targets: ["whoop5-decode"]),
    ],
    targets: [
        .target(name: "Whoop5Protocol", path: "\(sources)/Whoop5Protocol", resources: [.copy("Resources/whoop5_protocol.json")]),
        .executableTarget(name: "whoop5-decode", dependencies: ["Whoop5Protocol"], path: "\(sources)/whoop5-decode"),
        .testTarget(name: "Whoop5ProtocolTests", dependencies: ["Whoop5Protocol"],
                    path: "Packages/Whoop5Protocol/Tests/Whoop5ProtocolTests",
                    resources: [.copy("Resources/golden.json")]),
    ]
)
