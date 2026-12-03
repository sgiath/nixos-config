{
  lib,
  stdenvNoCC,
  fetchurl,
  runtimeShell,
}:

let
  version = "1.0.112";

  # Static binaries from the GitHub release that boat.dev's channel download
  # redirects to; `update.sh` reads the current tag from boat's version endpoint.
  targets = {
    x86_64-linux = {
      asset = "boat-linux-x64";
      hash = "sha256-OjmGmB8K5urJEOUREuiQfpdmV2tPkU5tbXDfYknIW0k=";
    };
    aarch64-linux = {
      asset = "boat-linux-arm64";
      hash = "sha256-5xjOiamE4nfL+xzg+ZREsFn2l8SjphS3hnrw8iFpunY=";
    };
  };

  platform =
    targets.${stdenvNoCC.hostPlatform.system}
      or (throw "boat: unsupported system ${stdenvNoCC.hostPlatform.system}");
in
stdenvNoCC.mkDerivation {
  pname = "boat";
  inherit version;

  src = fetchurl {
    url = "https://github.com/ariana-dot-dev/agent-server/releases/download/boat-cli-v${version}/${platform.asset}";
    inherit (platform) hash;
  };

  dontUnpack = true;
  dontBuild = true;
  dontStrip = true;

  installPhase = ''
    runHook preInstall

    install -Dm755 $src $out/libexec/boat/boat
    mkdir -p $out/bin
    substitute ${./wrapper.sh} $out/bin/boat \
      --replace-fail '#!/usr/bin/env bash' '#!${runtimeShell}' \
      --subst-var out
    chmod +x $out/bin/boat

    runHook postInstall
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    runHook preInstallCheck

    test "$(HOME=$TMPDIR $out/bin/boat --version)" = "boat ${version}"
    for args in "self-update" "--json self-update" "--org acme self-update"; do
      if HOME=$TMPDIR $out/bin/boat $args 2>/dev/null; then
        echo "boat $args was not refused" >&2
        exit 1
      fi
    done

    runHook postInstallCheck
  '';

  meta = {
    description = "CLI for boat.dev cloud sandboxes (Ubuntu VMs for coding agents)";
    homepage = "https://boat.dev";
    license = lib.licenses.mit;
    mainProgram = "boat";
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = lib.attrNames targets;
  };
}
