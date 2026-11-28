{
  lib,
  stdenv,
  nodejs,
  pnpm_12,
  fetchPnpmDeps,
  pnpmConfigHook,
  makeWrapper,
}:

stdenv.mkDerivation (finalAttrs: {
  pname = "bird";
  version = "0.8.0";

  # Vendored: upstream github:steipete/bird is no longer available.
  src = ../../vendor/bird;

  pnpmDeps = fetchPnpmDeps {
    inherit (finalAttrs) pname version src;
    pnpm = pnpm_12;
    fetcherVersion = 5;
    hash = "sha256-z4wI2nQocoOB+ucLhnvgYSa7lhhtx4Jrr/0xXB2OaWo=";
  };

  nativeBuildInputs = [
    pnpm_12
    pnpmConfigHook
    makeWrapper
  ];

  buildInputs = [
    nodejs
  ];

  buildPhase = ''
    runHook preBuild

    pnpm run build:dist

    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall

    mkdir -p $out/{bin,lib/bird}
    cp -r dist $out/lib/bird/
    cp -r node_modules $out/lib/bird/
    cp package.json $out/lib/bird/

    makeWrapper ${lib.getExe nodejs} $out/bin/bird \
      --add-flags "$out/lib/bird/dist/cli.js"

    runHook postInstall
  '';

  meta = {
    description = "Fast X/Twitter CLI for tweeting, replying, and reading via GraphQL API";
    homepage = "https://github.com/steipete/bird";
    license = lib.licenses.mit;
    platforms = lib.platforms.unix;
    mainProgram = "bird";
  };
})
