{
  lib,
  buildGoModule,
  fetchFromGitHub,
}:

# Barben360's fork: upstream cheeseandcereal/proton-cal plus read/write calendar
# allowlists, whole-calendar export and credentials from the environment.
buildGoModule {
  pname = "proton-cal";
  version = "0.1.3-unstable-2026-11-10";

  src = fetchFromGitHub {
    owner = "Barben360";
    repo = "proton-cal";
    rev = "bf71f0f1fcf12fb93e7176697d5546b6d47b25ea";
    hash = "sha256-emlEhWiNFDhaweIi3pLow1IAu0ae/wQzaCr6A246hOw=";
  };

  vendorHash = "sha256-HhxjlctVq+wmlWYMzYNiTvg5/fBoUe/6jTIwrpWgExs=";

  subPackages = [ "cmd/proton-cal" ];

  ldflags = [
    "-s"
    "-w"
    "-X github.com/cheeseandcereal/proton-cal/pkg/cli.version=0.1.3-unstable-2026-11-10"
  ];

  meta = {
    description = "Unofficial CLI and MCP server for Proton Calendar";
    homepage = "https://github.com/Barben360/proton-cal";
    license = lib.licenses.unlicense;
    mainProgram = "proton-cal";
  };
}
