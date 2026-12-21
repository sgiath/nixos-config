{
  lib,
  buildGoModule,
  fetchFromGitHub,
}:

buildGoModule (finalAttrs: {
  pname = "gh-pr-artifact";
  version = "0.5.1";

  src = fetchFromGitHub {
    owner = "github";
    repo = "gh-pr-artifact";
    rev = "v${finalAttrs.version}";
    hash = "sha256-dhGbMOHe7HMd13Tw+r9sNnRVd/uQ0Awl8AHurOLXfho=";
  };

  vendorHash = "sha256-LBa/sMpbPbgMGct6BkKrjWm6QEHM/9PDikChx+ZNSKs=";

  subPackages = [ "." ];

  ldflags = [
    "-s"
    "-w"
    "-X main.version=v${finalAttrs.version}"
  ];

  meta = {
    description = "GitHub CLI extension for managing pull request artifacts";
    homepage = "https://github.com/github/gh-pr-artifact";
    license = lib.licenses.mit;
    mainProgram = "gh-pr-artifact";
    platforms = lib.platforms.unix;
  };
})
