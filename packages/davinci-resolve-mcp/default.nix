{
  lib,
  callPackage,
  fetchFromGitHub,
  python3,
  runCommand,
  makeWrapper,
  ffmpeg,
}:
let
  version = "11.18.13";
  src = fetchFromGitHub {
    owner = "samuelgursky";
    repo = "davinci-resolve-mcp";
    tag = "v${version}";
    hash = "sha256-1cRpfPJZ88Xib6Q5e7qjRMG0J0qyskngh+cUbWenLVc=";
  };

  mcp = callPackage ../mcp-sdk-1.nix { };
  python = python3.withPackages (ps: [
    mcp
    ps.numpy
    ps.pyyaml
  ]);
in
runCommand "davinci-resolve-mcp-${version}"
  {
    pname = "davinci-resolve-mcp";
    inherit version;
    nativeBuildInputs = [ makeWrapper ];
    passthru = { inherit python; };
    meta = {
      description = "MCP server for DaVinci Resolve's scripting API";
      homepage = "https://github.com/samuelgursky/davinci-resolve-mcp";
      license = lib.licenses.mit;
      mainProgram = "davinci-resolve-mcp";
      platforms = lib.platforms.unix;
    };
  }
  ''
    ${python3.withPackages (ps: [ ps.packaging ])}/bin/python3 ${./check-sdk.py} \
      ${src}/requirements.txt ${mcp.version} ${python3.pkgs.mcp.version}
    mkdir -p $out/share $out/bin
    cp -r ${src} $out/share/davinci-resolve-mcp
    chmod u+w $out/share/davinci-resolve-mcp
    mkdir -p $out/share/davinci-resolve-mcp/logs
    # Upstream's empty log setting installs a NullHandler. Configure stderr
    # before running it so systemd captures startup and connection failures.
    cat > $out/share/davinci-resolve-mcp/launch.py <<'PY'
    import logging
    import os
    import runpy
    from pathlib import Path

    if not os.environ.get("RESOLVE_MCP_LOG_FILE"):
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
        logging.getLogger("mcp").setLevel(logging.WARNING)
    runpy.run_path(str(Path(__file__).parent / "src/server.py"), run_name="__main__")
    PY
    makeWrapper ${python}/bin/python $out/bin/davinci-resolve-mcp \
      --add-flags "$out/share/davinci-resolve-mcp/launch.py" \
      --set PYTHONDONTWRITEBYTECODE 1 \
      --set DAVINCI_RESOLVE_MCP_UPDATE_MODE never \
      --prefix PATH : ${lib.makeBinPath [ ffmpeg ]} \
      --set-default RESOLVE_MCP_LOG_FILE ""
  ''
