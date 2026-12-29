{ inputs, ... }:
final: prev:
let
  inherit (prev) lib;

  pkgs-master = import inputs.nixpkgs-master {
    system = prev.stdenv.hostPlatform.system;
    config.allowUnfree = true;
  };

  pkgs-ksa = import inputs.nixpkgs-ksa {
    system = prev.stdenv.hostPlatform.system;
    config.allowUnfree = true;
  };
in
{
  nodejs-slim_26 = pkgs-master.nodejs-slim_26;

  ksa = pkgs-ksa.ksa;
  factorio-space-age-experimental = pkgs-master.factorio-space-age-experimental;

  # OCI CLI 3.99.1 requires dateutil <3. Keep its jmespath override and
  # remove this when it accepts 4 (UPSTREAM-WORKAROUNDS.md#oci-cli-dateutil).
  oci-cli =
    if
      prev.oci-cli.version == "3.99.1"
      && lib.versionAtLeast prev.python3Packages.python-dateutil.version "3"
    then
      let
        py = prev.python3Packages;
        python-dateutil = py.python-dateutil.overridePythonAttrs (
          attrs: _: {
            version = "2.9.0.post0";
            src = final.fetchPypi {
              inherit (attrs) pname version;
              hash = "sha256-N91UII2n4c2HU4ghfV4A69QXkkn5D7ckN+kaNUWaCtM=";
            };
            postPatch = ''
              substituteInPlace pyproject.toml --replace-fail 'setuptools_scm<8.0' 'setuptools_scm'
            '';
            build-system = [ py.setuptools-scm ];
            dependencies = [ py.six ];
          }
        );
      in
      prev.oci-cli.overridePythonAttrs (old: {
        dependencies = map (
          dep:
          if dep.pname == "python-dateutil" then
            python-dateutil
          else if
            lib.elem dep.pname [
              "oci"
              "arrow"
            ]
          then
            dep.override { inherit python-dateutil; }
          else
            dep
        ) old.dependencies;
      })
    else
      prev.oci-cli;

  # cli_test_dir 0.1.8 guesses the wrong binary path with Cargo 1.100.
  # Remove when nix-du locates its CLI (UPSTREAM-WORKAROUNDS.md#nix-du-tests).
  nix-du = prev.nix-du.overrideAttrs (
    old:
    lib.optionalAttrs (old.version == "1.2.4") {
      postPatch = (old.postPatch or "") + ''
        substituteInPlace tests/common.rs \
          --replace-fail 'TestDir::new("nix-du",' 'TestDir::new(env!("CARGO_BIN_EXE_nix-du"),'
      '';
    }
  );

  # Proton VPN 4.22.0 declares this distribution name in setup.py. Remove
  # when nixpkgs matches it (UPSTREAM-WORKAROUNDS.md#proton-vpn-metadata).
  proton-vpn = prev.proton-vpn.overrideAttrs (
    old:
    lib.optionalAttrs (old.version == "4.22.0") {
      pname = "proton-vpn-gtk-app";
    }
  );

  # Modal 1.6.2 requires setuptools >=83,<84. Remove when the nixpkgs
  # build inputs match its pyproject (UPSTREAM-WORKAROUNDS.md#modal-setuptools).
  pythonPackagesExtensions = prev.pythonPackagesExtensions ++ [
    (_: pyPrev: {
      modal =
        if pyPrev.modal.version == "1.6.2" && lib.versionAtLeast pyPrev.setuptools.version "84" then
          let
            setuptools = pyPrev.setuptools.overridePythonAttrs (
              attrs: _: {
                version = "83.0.0";
                src = final.fetchFromGitHub {
                  owner = "pypa";
                  repo = "setuptools";
                  tag = "v${attrs.version}";
                  hash = "sha256-Gn2gH2LnsgeX1MvDRBbnFnI6WjkjBFItU4SelowkjBc=";
                };
                patches = [
                  (final.fetchurl {
                    url = "https://raw.githubusercontent.com/NixOS/nixpkgs/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/development/python-modules/setuptools/reproducible-wheel.patch";
                    hash = "sha256-35RGZxi5JZ9iwt26LBs1cj88KyF2wnXppnDVp0HZU60=";
                  })
                ];
              }
            );
          in
          pyPrev.modal.overridePythonAttrs (old: {
            build-system = [ setuptools ];
            # The build tools propagate setuptools 84 before the build-system inputs.
            nativeBuildInputs = [ setuptools ] ++ old.nativeBuildInputs;
          })
        else
          pyPrev.modal;
    })
  ];

  # llama.cpp 1.2.0 fetches Shaderc during the Vulkan build. Remove when
  # nixpkgs supplies it offline (UPSTREAM-WORKAROUNDS.md#llama-vulkan-shaderc).
  llama-cpp = prev.llama-cpp.overrideAttrs (
    old:
    let
      needsShaderc = old.version == "1.2.0" && lib.elem (lib.cmakeBool "GGML_VULKAN" true) old.cmakeFlags;
    in
    {
      buildInputs = old.buildInputs ++ lib.optional needsShaderc final.shaderc;
      postPatch =
        (old.postPatch or "")
        + lib.optionalString needsShaderc ''
          substituteInPlace ggml/src/ggml-vulkan/CMakeLists.txt \
            --replace-fail 'include(cmake/shaderc.cmake)' 'find_package(PkgConfig REQUIRED)' \
            --replace-fail 'ggml_vk_add_shaderc()' 'pkg_check_modules(Shaderc REQUIRED IMPORTED_TARGET shaderc)' \
            --replace-fail 'ggml-vulkan::shaderc' 'PkgConfig::Shaderc'
        '';
    }
  );

  # devenv 2.4.0's Nix 2.35 fork needs libgit2 1.x. Remove when nixpkgs
  # supplies compatible components (UPSTREAM-WORKAROUNDS.md#devenv-libgit2).
  devenv =
    if prev.devenv.version == "2.4.0" then
      prev.devenv.override {
        nixVersions = prev.nixVersions // {
          nixComponents_git = prev.nixVersions.nixComponents_git.overrideScope (
            _: _: {
              inherit (prev) libgit2;
            }
          );
        };
      }
    else
      prev.devenv;

  # warp-taskbar opens captive portals in GTK3 + WebKitGTK, but nixpkgs wraps
  # it with LD_LIBRARY_PATH only. Without glib-networking on GIO_EXTRA_MODULES,
  # HTTPS portal pages fail with "TLS support is not available"; without
  # gsettings-desktop-schemas on XDG_DATA_DIRS, GDK's Wayland backend returns
  # -1.0 from gdk_screen_get_resolution() and WebKitGTK 2.54 computes a
  # negative devicePixelRatio (-1/96), collapsing responsive portals into a
  # 0 px column. Gated inside overrideAttrs on the Linux GUI variant so
  # headless and Darwin builds stay untouched and warp-svc/warp-cli keep their
  # upstream wrappers. See
  # UPSTREAM-WORKAROUNDS.md#cloudflare-warp-taskbar-glib-networking.
  cloudflare-warp = prev.cloudflare-warp.overrideAttrs (
    old:
    let
      postInstall = old.postInstall or "";
      isLinuxGui = final.stdenv.hostPlatform.isLinux && lib.hasInfix "warp-taskbar" postInstall;
      autoWrapGApps =
        !(old.dontWrapGApps or false)
        && lib.any (p: lib.getName p == "wrap-gapps-hook") (old.nativeBuildInputs or [ ]);
      hasGlibNetworking =
        lib.hasInfix "glib-networking" postInstall
        || (autoWrapGApps && lib.any (p: lib.getName p == "glib-networking") (old.buildInputs or [ ]));
      hasSchemas = lib.hasInfix "gsettings-desktop-schemas" postInstall || autoWrapGApps;
      extraWrapArgs =
        lib.optionals (!hasGlibNetworking) [
          "--prefix"
          "GIO_EXTRA_MODULES"
          ":"
          "${final.glib-networking}/lib/gio/modules"
        ]
        ++ lib.optionals (!hasSchemas) [
          "--prefix"
          "XDG_DATA_DIRS"
          ":"
          "${final.glib.getSchemaDataDirPath final.gsettings-desktop-schemas}:${final.glib.getSchemaDataDirPath final.gtk3}"
        ];
    in
    lib.optionalAttrs (isLinuxGui && extraWrapArgs != [ ]) {
      postInstall = postInstall + ''
        wrapProgram $out/bin/warp-taskbar ${lib.escapeShellArgs extraWrapArgs}
      '';
    }
  );

  # Hermes applies patchelf#672 even before the regression and after the
  # fix shipped in 0.19.3. Remove when Hermes checks the version or drops it.
  # UPSTREAM-WORKAROUNDS.md#hermes-agent-node-patchelf.
  hermes-agent =
    if
      lib.versionOlder final.patchelf.version "0.18" || lib.versionAtLeast final.patchelf.version "0.19.3"
    then
      prev.hermes-agent.override (old: {
        pmPackages = lib.mapAttrs (
          _: pmPackage:
          pmPackage.overrideAttrs (pmOld: {
            nativeBuildInputs = map (
              input: if lib.getName input == "patchelf" then final.patchelf else input
            ) pmOld.nativeBuildInputs;
          })
        ) old.pmPackages;
      })
    else
      prev.hermes-agent;

  # llm-agents codex builds openssl-sys through AWS-LC's compat openssl.pc,
  # which nixpkgs AWS-LC 5.12.0 installs only with its OpenSSL shim, and
  # openssl-sys's bindgen rejects AWS-LC's default symbol prefix. Applies while
  # the AWS-LC codex receives lacks the shim or has a prefix. llm-agents' own
  # scope passes its codex to t3code, so t3code and t3code-desktop take this
  # one explicitly; see UPSTREAM-WORKAROUNDS.md#llm-agents-codex-aws-lc-openssl-shim.
  llm-agents =
    let
      # Hermes 1.1.1 and 1.1.2 require httptools <0.9 and ship 1.0.6 wheel metadata.
      # Remove when llm-agents passes both checks (UPSTREAM-WORKAROUNDS.md#hermes-python).
      agent = prev.llm-agents.hermes-agent;
      needsHermesPython = lib.elem agent.version [
        "1.1.1"
        "1.1.2"
      ];
      inherit (agent.unwrapped) python;
      hermesPython = python // {
        pkgs = python.pkgs // {
          httptools = python.pkgs.httptools.overridePythonAttrs (
            attrs: _: {
              version = "0.8.0";
              src = final.fetchPypi {
                inherit (attrs) pname version;
                hash = "sha256-ayoy8Y2X4W6Qgn16gZ/6jb2MwkX8Th+p0QlbVO9L2Zk=";
              };
            }
          );
        };
      };
      awsLc = lib.findFirst (input: lib.getName input == "aws-lc") null prev.llm-agents.codex.buildInputs;
      needsShim =
        awsLc != null
        && !(
          lib.elem (lib.cmakeBool "ENABLE_DIST_PKG_OPENSSL_SHIM" true) awsLc.cmakeFlags
          && !lib.any (lib.hasPrefix "-DBORINGSSL_PREFIX:") awsLc.cmakeFlags
        );
    in
    prev.llm-agents
    // {
      hermes-agent =
        if needsHermesPython then
          agent.override {
            hermes-agent-unwrapped =
              (agent.unwrapped.override { python3 = hermesPython; }).overridePythonAttrs
                (old: {
                  pname = "hermes-agent";
                  postPatch = old.postPatch + ''
                    substituteInPlace pyproject.toml \
                      --replace-fail 'version = "1.0.6"' 'version = "${old.version}"'
                  '';
                });
          }
        else
          agent;
      hermes-desktop =
        if needsHermesPython then
          prev.llm-agents.hermes-desktop.override {
            inherit (final.llm-agents) hermes-agent;
          }
        else
          prev.llm-agents.hermes-desktop;
      codex =
        if needsShim then
          prev.llm-agents.codex.override {
            aws-lc = final.aws-lc.override {
              withOpenSSLShim = true;
              symbolPrefix = null;
            };
          }
        else
          prev.llm-agents.codex;
      t3code =
        if needsShim then
          prev.llm-agents.t3code.override { inherit (final.llm-agents) codex; }
        else
          prev.llm-agents.t3code;
      t3code-desktop =
        if needsShim then
          prev.llm-agents.t3code-desktop.override { inherit (final.llm-agents) t3code; }
        else
          prev.llm-agents.t3code-desktop;
    };
}
