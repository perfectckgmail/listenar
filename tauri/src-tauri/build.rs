use std::process::Command;

fn main() {
    // The build script itself runs on the host, but it is the *target* that
    // decides which resources have to be produced. `#[cfg(target_os)]` would
    // answer for the host instead, so a macOS host cross-compiling for
    // Windows would still try to run actool and link ScreenCaptureKit.
    let target_os = std::env::var("CARGO_CFG_TARGET_OS").unwrap_or_default();
    let is_macos = target_os == "macos";

    // Link Swift runtime libraries for screencapturekit crate
    if is_macos {
        // ScreenCaptureKit does not exist on macOS 11, so weak-link it to
        // allow the app to launch and gate usage at runtime instead.
        println!("cargo:rustc-link-arg=-Wl,-weak_framework,ScreenCaptureKit");

        // Add Swift runtime library paths to RPATH
        println!("cargo:rustc-link-arg=-Wl,-rpath,/usr/lib/swift");
        println!("cargo:rustc-link-arg=-L/usr/lib/swift");

        // Also try Xcode's Swift libraries
        if let Ok(output) = Command::new("xcode-select").arg("-p").output() {
            if output.status.success() {
                let xcode_path = String::from_utf8_lossy(&output.stdout).trim().to_string();
                let swift_lib_path = format!(
                    "{}/Toolchains/XcodeDefault.xctoolchain/usr/lib/swift/macosx",
                    xcode_path
                );
                println!("cargo:rustc-link-arg=-Wl,-rpath,{}", swift_lib_path);
                println!("cargo:rustc-link-arg=-L{}", swift_lib_path);
            }
        }
    }

    let project_root = env!("CARGO_MANIFEST_DIR");
    let gen_dir = format!("{}/gen", project_root);
    std::fs::create_dir_all(&gen_dir).expect("Failed to create gen directory");

    // Compile macOS Liquid Glass icon
    if is_macos {
        // douyaer.icon is in tauri/assets/douyaer.icon (one level up from src-tauri)
        let icon_source = format!("{}/../assets/douyaer.icon", project_root);

        if std::path::Path::new(&icon_source).exists() {
            println!("cargo:rerun-if-changed={}", icon_source);
            println!("cargo:rerun-if-changed={}/icon.json", icon_source);
            println!("cargo:rerun-if-changed={}/Assets", icon_source);

            let partial_plist = format!("{}/partial.plist", gen_dir);
            let output = Command::new("xcrun")
                .args([
                    "actool",
                    "--compile",
                    &gen_dir,
                    "--output-format",
                    "human-readable-text",
                    "--output-partial-info-plist",
                    &partial_plist,
                    "--app-icon",
                    "douyaer",
                    "--include-all-app-icons",
                    "--target-device",
                    "mac",
                    "--minimum-deployment-target",
                    "11.0",
                    "--platform",
                    "macosx",
                    &icon_source,
                ])
                .output();

            // A missing or failing actool is survivable for dev builds (the
            // stub block below writes empty Assets.car / partial.plist), but a
            // release bundle must never ship those stubs as its icon catalog.
            //
            // ``LISTENAR_ALLOW_STUB_ICON=1`` is the explicit escape hatch for
            // build machines that only have the Command Line Tools, where
            // ``actool`` (Xcode 26+, for the Liquid Glass ``.icon`` catalog)
            // simply does not exist. The bundle then falls back to the classic
            // ``douyaer.icns`` — which is generated below with ``sips`` +
            // ``iconutil`` and is present in the Command Line Tools — and
            // macOS renders that instead of the catalog.
            let release_build = std::env::var("PROFILE").as_deref() == Ok("release");
            let allow_stub_icon = std::env::var("LISTENAR_ALLOW_STUB_ICON").as_deref() == Ok("1");
            match output {
                Ok(output) => {
                    if !output.status.success() {
                        let detail = String::from_utf8_lossy(&output.stdout)
                            .lines()
                            .chain(String::from_utf8_lossy(&output.stderr).lines())
                            .filter(|line| !line.trim().is_empty())
                            .map(|line| line.trim().to_string())
                            .collect::<Vec<_>>();
                        if release_build && !allow_stub_icon {
                            for line in &detail {
                                eprintln!("actool: {}", line);
                            }
                            panic!("actool failed to compile icon (release build requires full Xcode)");
                        }
                        println!(
                            "cargo:warning=actool failed (requires full Xcode, not just CLT) — \
                             stub files will be used for this build"
                        );
                        for line in &detail {
                            println!("cargo:warning=actool: {}", line);
                        }
                    } else {
                        println!("Successfully compiled icon to {}", gen_dir);
                    }
                }
                Err(e) => {
                    if release_build && !allow_stub_icon {
                        eprintln!("Failed to execute xcrun actool: {}", e);
                        panic!("Icon compilation failed (release build requires full Xcode)");
                    }
                    println!(
                        "cargo:warning=xcrun actool not available ({e}) — \
                         install Xcode from the App Store for Liquid Glass icons. \
                         Stub files will be used for this build."
                    );
                }
            }

            // Generate douyaer.icns from the source PNG via sips + iconutil
            let icns_path = format!("{}/douyaer.icns", gen_dir);
            if !std::path::Path::new(&icns_path).exists() {
                let source_png = format!("{}/Assets/Douyaer.png", icon_source);
                if std::path::Path::new(&source_png).exists() {
                    let iconset_dir = format!("{}/douyaer.iconset", gen_dir);
                    std::fs::create_dir_all(&iconset_dir).ok();

                    let sizes: &[(u32, &str)] = &[
                        (16, "icon_16x16.png"),
                        (32, "icon_16x16@2x.png"),
                        (32, "icon_32x32.png"),
                        (64, "icon_32x32@2x.png"),
                        (128, "icon_128x128.png"),
                        (256, "icon_128x128@2x.png"),
                        (256, "icon_256x256.png"),
                        (512, "icon_256x256@2x.png"),
                        (512, "icon_512x512.png"),
                        (1024, "icon_512x512@2x.png"),
                    ];

                    for (size, name) in sizes {
                        let dest = format!("{}/{}", iconset_dir, name);
                        let status = Command::new("sips")
                            .args([
                                "-z",
                                &size.to_string(),
                                &size.to_string(),
                                &source_png,
                                "--out",
                                &dest,
                            ])
                            .output();
                        if let Ok(out) = status {
                            if !out.status.success() {
                                eprintln!(
                                    "sips failed for {}: {}",
                                    name,
                                    String::from_utf8_lossy(&out.stderr)
                                );
                            }
                        }
                    }

                    let iconutil_output = Command::new("iconutil")
                        .args(["-c", "icns", "-o", &icns_path, &iconset_dir])
                        .output();

                    match iconutil_output {
                        Ok(out) if out.status.success() => {
                            println!("Generated douyaer.icns");
                        }
                        Ok(out) => {
                            eprintln!("iconutil failed: {}", String::from_utf8_lossy(&out.stderr));
                        }
                        Err(e) => {
                            eprintln!("Failed to run iconutil: {}", e);
                        }
                    }

                    // Clean up iconset directory
                    std::fs::remove_dir_all(&iconset_dir).ok();
                }
            }
        } else {
            println!(
                "cargo:warning=Icon source not found at {}, skipping icon compilation",
                icon_source
            );
        }
    }

    // Ensure all resource files exist so Tauri's bundler doesn't fail.
    // On non-macOS these are always stubs. On macOS, actool may not produce
    // Assets.car if the Xcode version doesn't support the .icon format.
    {
        let required = ["Assets.car", "douyaer.icns", "partial.plist"];
        for name in required {
            let path = format!("{}/{}", gen_dir, name);
            if !std::path::Path::new(&path).exists() {
                std::fs::write(&path, b"").ok();
            }
        }
    }

    tauri_build::build()
}
