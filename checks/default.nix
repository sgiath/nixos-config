pkgs: {
  drive-plan-status = pkgs.callPackage ./drive-plan-status { };
  publish-html = pkgs.callPackage ./publish-html { };
  redact-secrets = pkgs.callPackage ./redact-secrets { };
  shell-safety = pkgs.callPackage ./shell-safety { };
  skill-references = pkgs.callPackage ./skill-references { };
}
