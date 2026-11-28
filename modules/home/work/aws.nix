{
  config,
  lib,
  pkgs,
  ...
}:
let
  awscli = pkgs.awscli2;
  awsDir = "${config.home.homeDirectory}/.aws";
  awsConfigFile = "${awsDir}/config";
  legacyCredFile = "${config.home.homeDirectory}/.aws-cred";
  loginSessionArn = "arn:aws:iam::173509387151:user/filip";
  readonlyRoleArn = "arn:aws:iam::173509387151:role/agents-readonly";

  # AWS CLI's `aws login` unconditionally rewrites `~/.aws/config` even when
  # `login_session` already matches, so the config file must be writable rather
  # than a read-only Home Manager store symlink. `[default]` bridges through
  # `credential_process` so tools that do not natively read `login_session`
  # (such as Terraform's S3 backend and older SDKs) keep working transparently.
  awsConfig = pkgs.writeText "aws-config" ''
    [default]
    region = us-east-1
    output = json
    credential_process = ${lib.getExe awscli} configure export-credentials --profile crazyegg --format process

    [profile crazyegg]
    region = us-east-1
    output = json
    login_session = ${loginSessionArn}

    [profile crazyegg-agent]
    region = us-east-1
    output = json
    role_arn = ${readonlyRoleArn}
    source_profile = crazyegg
  '';

  # Updates only the managed profile sections in `~/.aws/config` using the same
  # section-header and profile-name rules as botocore's configloader, so extra
  # profiles and comments survive rebuilds while managed store paths stay fresh
  # and alternate spellings (e.g. `[profile default]`) cannot shadow them.
  updateAwsConfig = pkgs.writers.writePython3 "update-aws-config" { } ''
    import configparser
    import os
    import shlex
    import sys
    import tempfile

    SECTCRE = configparser.RawConfigParser.SECTCRE


    def profile_key(header: str):
        if header == "default":
            return "default"
        if header.startswith("profile"):
            try:
                parts = shlex.split(header)
            except ValueError:
                return None
            if len(parts) == 2 and parts[0] == "profile":
                return parts[1]
        return None


    def split_sections(text: str):
        preamble = []
        sections = []
        current_key = None
        current_lines = []
        for line in text.splitlines(keepends=True):
            stripped = line.strip()
            is_comment = stripped.startswith(("#", ";"))
            is_indented = bool(line) and line[0].isspace()
            match = (
                SECTCRE.match(stripped)
                if not is_comment and (current_key is None or not is_indented)
                else None
            )
            if match:
                if current_key is not None:
                    sections.append((current_key, "".join(current_lines)))
                header = match.group("header")
                pkey = profile_key(header)
                current_key = (
                    ("profile", pkey) if pkey is not None else ("raw", header)
                )
                current_lines = [line]
            elif current_key is None:
                preamble.append(line)
            else:
                current_lines.append(line)
        if current_key is not None:
            sections.append((current_key, "".join(current_lines)))
        return "".join(preamble), sections


    def main():
        src_path, dst_path = sys.argv[1], sys.argv[2]
        with open(src_path, encoding="utf-8") as f:
            _, managed_list = split_sections(f.read())
        managed = {k: v.strip() + "\n" for k, v in managed_list}

        preamble = ""
        existing = []
        if os.path.exists(dst_path) and not os.path.islink(dst_path):
            with open(dst_path, encoding="utf-8") as f:
                preamble, existing = split_sections(f.read())

        seen = set()
        out_blocks = []
        for key, block in existing:
            if key in managed:
                if key not in seen:
                    out_blocks.append(managed[key])
                    seen.add(key)
            else:
                out_blocks.append(block.strip() + "\n")

        for key, _ in managed_list:
            if key not in seen:
                out_blocks.append(managed[key])
                seen.add(key)

        result = ""
        if preamble.strip():
            result = preamble.rstrip() + "\n\n"
        result += "\n".join(out_blocks)

        dst_dir = os.path.dirname(dst_path)
        os.makedirs(dst_dir, mode=0o700, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=".config.", dir=dst_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(result)
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, dst_path)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise


    if __name__ == "__main__":
        main()
  '';

  crazyeggBrowser = pkgs.writeShellApplication {
    name = "crazyegg-aws-browser";
    runtimeInputs = [ pkgs.jq ];
    text = ''
      local_state="$HOME/.config/google-chrome/Local State"
      profile="Default"
      if [[ -r "$local_state" ]]; then
        resolved="$(jq -r '
          .profile.info_cache // {}
          | to_entries
          | (map(select(.value.name == "CrazyEgg" or ((.value.user_name // "") | endswith("@crazyegg.com")))) | .[0].key)
            // empty
        ' "$local_state" 2>/dev/null || true)"
        if [[ -n "$resolved" ]]; then
          profile="$resolved"
        fi
      fi
      # Detach so Python's webbrowser.GenericBrowser.open() returns immediately
      # and `aws login` can enter its localhost callback handler even if Chrome
      # was not already running.
      ${lib.getExe pkgs.google-chrome} --profile-directory="$profile" "$@" </dev/null >/dev/null 2>&1 &
    '';
  };

  awsLogin = pkgs.writeShellApplication {
    name = "aws-login";
    runtimeInputs = [
      awscli
      pkgs.jq
    ];
    text = ''
      remote=${if config.sgiath.roles.desktop.enable then "false" else "true"}
      while [[ $# -gt 0 ]]; do
        case "$1" in
          --remote)
            remote=true
            shift
            ;;
          -h|--help)
            printf 'Usage: aws-login [--remote]\n'
            exit 0
            ;;
          *)
            printf 'Usage: aws-login [--remote]\n' >&2
            printf "For other profiles or flags, run 'aws login' directly.\n" >&2
            exit 2
            ;;
        esac
      done

      extra_args=(--profile crazyegg)
      if [[ "$remote" == true ]]; then
        extra_args+=(--remote)
      ${lib.optionalString config.sgiath.roles.desktop.enable ''
        elif [[ -n "''${WAYLAND_DISPLAY:-}" || -n "''${DISPLAY:-}" ]]; then
          export BROWSER=${lib.getExe crazyeggBrowser}
        else
          extra_args+=(--remote)
      ''}fi

      aws login "''${extra_args[@]}"

      clean_aws=(
        env
        -u AWS_PROFILE
        -u AWS_DEFAULT_PROFILE
        -u AWS_ACCESS_KEY_ID
        -u AWS_SECRET_ACCESS_KEY
        -u AWS_SESSION_TOKEN
        -u AWS_CREDENTIAL_EXPIRATION
        aws --profile default --output json
      )
      identity="$("''${clean_aws[@]}" sts get-caller-identity)"
      printf '%s\n' "$identity"
      actual_arn="$(printf '%s\n' "$identity" | jq -r '.Arn // empty')"
      if [[ "$actual_arn" != ${lib.escapeShellArg loginSessionArn} ]]; then
        printf 'Error: expected %s via [default], got %s\n' \
          ${lib.escapeShellArg loginSessionArn} "''${actual_arn:-<none>}" >&2
        exit 1
      fi
      if ! "''${clean_aws[@]}" iam get-account-summary >/dev/null; then
        printf '%s\n' \
          "Error: signed in as $actual_arn, but AdminMFA denied iam:GetAccountSummary." \
          "Your browser may have reused an AWS Console session older than 8 hours; sign out in Chrome and run aws-login again." >&2
        exit 1
      fi
    '';
  };
in
{
  config = lib.mkIf config.sgiath.work.crazyegg.enable {
    programs.awscli = {
      enable = true;
      package = awscli;
    };

    # Write `~/.aws/config` as a real 0600 file rather than a Nix store symlink
    # so `aws login` can update it in place, while keeping managed sections fresh
    # on every switch and preserving any extra profiles.
    home.activation.awsConfig = config.lib.dag.entryAfter [ "writeBoundary" ] ''
      run ${updateAwsConfig} ${awsConfig} ${lib.escapeShellArg awsConfigFile}
      run ${pkgs.coreutils}/bin/rm -f ${lib.escapeShellArg legacyCredFile}
    '';

    home = {
      packages = with pkgs; [
        awsLogin
        jq
      ];

      # Only the CrazyEgg clusters by default. remotectl reads and writes only ~/.kube/config
      # (Remote's production-eu-01), and Neo's .envrc points KUBECONFIG there. Merging both
      # let ~/.kube/config's current-context send CrazyEgg kubectl commands to Remote's cluster.
      sessionVariables.KUBECONFIG = "${config.home.homeDirectory}/.kube/crazyegg";

      file = {
        ".kube/crazyegg".text = ''
          apiVersion: v1
          clusters:
            - cluster:
                certificate-authority-data: LS0tLS1CRUdJTiBDRVJUSUZJQ0FURS0tLS0tCk1JSUMvakNDQWVhZ0F3SUJBZ0lCQURBTkJna3Foa2lHOXcwQkFRc0ZBREFWTVJNd0VRWURWUVFERXdwcmRXSmwKY201bGRHVnpNQjRYRFRJeU1USXhOakUyTXpjeE1Wb1hEVE15TVRJeE16RTJNemN4TVZvd0ZURVRNQkVHQTFVRQpBeE1LYTNWaVpYSnVaWFJsY3pDQ0FTSXdEUVlKS29aSWh2Y05BUUVCQlFBRGdnRVBBRENDQVFvQ2dnRUJBTVNsCmwyWWl3blZWeDhFTmh6VkNrSUZBWUkyOG00NjEzbjEyOVNmeVFhMjVFMTNVT1VweUlKNTUzUUNBRzEwV0hEM1oKbzhXbTIvL3VUc1B5SUZHOVFaNkwzenNTMGdwQW1ibnBVSk1jMmJ5TlNsbWVuM0JWYmVTZkc0MEduZTltekxYTApTQTc2MWR1Y3R3MkJyTXhWM3ZPSEhhR0drUGRoeHBiVW9zU0VJVnhNYlNDZGk2SXlHMFhNcGxUSmxkZTFGdDlrCkxKdjlkMVlBRjlDYlRsYWNkdm81eVJDWWw4c0xnY0hzSkpHbVg3WUpsY2V3RDM3UW9hbXRNL0ZlS1BsL00rWVcKSEhnNVBjbCtKWjZVTVVQcG1DNm43TFZqK3VwZmZjdXhxcHl3d1dkeEM3emZ0MzFESW1SQVZ1K3AzbjI4eldINwpUc1VCbnVqbVJTa2xBRU9iWGFNQ0F3RUFBYU5aTUZjd0RnWURWUjBQQVFIL0JBUURBZ0trTUE4R0ExVWRFd0VCCi93UUZNQU1CQWY4d0hRWURWUjBPQkJZRUZMTkFoYmwyQW1HWmZsZ0xRZHQ2dkNyWmN2ZDRNQlVHQTFVZEVRUU8KTUF5Q0NtdDFZbVZ5Ym1WMFpYTXdEUVlKS29aSWh2Y05BUUVMQlFBRGdnRUJBQWJpMDcwYVFNSkw2bjJuNlZ4Uwo4ZlRCcmtxeU9LRFg0TmM2UEdMelFRcHh4cW92dzZISkNEeUNpcE5ENWFXU0tkU21hNWxKWUpqZHRoUU5RVWdjCjljcFlRdjhiWmF6OUNSR0dFWTJ6bi9NczR3U1pMMTY0SXZvZ3ZkRVVyRWgvSHN1VDE4Z1lDNFFMa3hJR2lYb3MKTkpEZkxHaVlrbWwxQjVYdEY0ZCtOZTFORjhCQk9mRk9UcjZLT3AvNEVBdC9Gam5MMDVDaElDalBIQnV2ckpoNApvenFtaXMwclBBc04rMm9LbFU0SWhKdzZBMmRPV2NxMmxnd1JaNXRxQU1VR01aa3YrYkdDY3ZNWjczWDZrZUVGCktJSU55R2JidS9SZFNHUFdJWjFIYzNCblJMeEtZclk4K0ltUnExdzdOMlhMOU5kakljRTNMSlRnMjNoK1dsVTcKZmdjPQotLS0tLUVORCBDRVJUSUZJQ0FURS0tLS0tCg==
                server: https://58E9D056E514C66B03932D888C2D4718.gr7.us-east-1.eks.amazonaws.com
              name: arn:aws:eks:us-east-1:173509387151:cluster/crazyegg-prod
            - cluster:
                certificate-authority-data: LS0tLS1CRUdJTiBDRVJUSUZJQ0FURS0tLS0tCk1JSUMvakNDQWVhZ0F3SUJBZ0lCQURBTkJna3Foa2lHOXcwQkFRc0ZBREFWTVJNd0VRWURWUVFERXdwcmRXSmwKY201bGRHVnpNQjRYRFRJeU1USXdPREU0TlRRd00xb1hEVE15TVRJd05URTROVFF3TTFvd0ZURVRNQkVHQTFVRQpBeE1LYTNWaVpYSnVaWFJsY3pDQ0FTSXdEUVlKS29aSWh2Y05BUUVCQlFBRGdnRVBBRENDQVFvQ2dnRUJBSzlyCnI4UHE2UktiOHBhR1cvNlhwWHRYSDAwMVJpdnNZTFlYSjZmclB2YlVMamwrVmFNQXF2bTNPWFppUlJFamVLR0gKR280V2tvUHNFUG5ScWs2ZjZnNHRqRHAvTHRiaDBYeE9iK3dtU2ZmbWlwRjd5RytaV015bzdTUWVQQ2gvdm9peAptSFVJYUZwN0pSWWNFc3BHUWpjVzgyYjhpbzNXM3NyS3pZM0V0em5ldkN1RE1NalBFakNrV250UWtTZHVDNmNOCkpyVmV5RUZxVFFNeUUrTzFtZkhwRjZJUzc0R042ZytMVnVhcXByRWV5OWo5QU1VblZDVDZEM0hqdFBFNDh1NDAKNGp3T0N5NDhIZHZRNS96R3ZDWFArNjh3ZCtaNzEwakxqa0oxa1lQbmJjSmVKbWVuODRxOU5aR1lrYTFpelgvNgpUYjhPeUJ6dDVLWER1MDlqSEdNQ0F3RUFBYU5aTUZjd0RnWURWUjBQQVFIL0JBUURBZ0trTUE4R0ExVWRFd0VCCi93UUZNQU1CQWY4d0hRWURWUjBPQkJZRUZMMkY0ZDk3eGhXVWk5NzJwY0N1NklXbjh5b2NNQlVHQTFVZEVRUU8KTUF5Q0NtdDFZbVZ5Ym1WMFpYTXdEUVlKS29aSWh2Y05BUUVMQlFBRGdnRUJBRTdpcWxJZXhHRkc4UGJ6SGp1MAovS2pCcHBJZDc5N0tpTnM5aTR5eVNLR2phQThOLzBud2ZSTmx2UDh5QXRTV1RBU2RTbFpVMXlJOHE5bzlvc3JOCkV4VzVQZXA4RFRLcnBLS2U5QWJwdEhjTzBrNjYvQUw3MGk0Q3ZWRFl5VjJVR0E1a01ZSVVlYmtDWTlaa3JhYjkKU1NWVmRaL0VVeWpoM3NOODhoK2t3bnVpRWFqWi9HbG1zb052MVlVQ2pxanZBQ3VWcG1hdDdvZXJ5c1gvWHBBcAo0Smk5R1VTMzI3MFZ2aXR1azhKY2pyWGQ3ejBJV2F1MW9VQnNSZUMwcTRqMjF4bmY5T1BIcmhVS2Z0YWRxRDZTCmpPV1hJNm41eXhLV1NacHd0ZDIxK3pWZkhqKzUwcHJ3VzVKTkhqciticlM0VmppbUhFL1ViN0hYUjNyWFBqRWIKaWpNPQotLS0tLUVORCBDRVJUSUZJQ0FURS0tLS0tCg==
                server: https://92A0ECA0544FDE239D1F13AD96C822EB.gr7.us-west-2.eks.amazonaws.com
              name: arn:aws:eks:us-west-2:173509387151:cluster/crazyegg-staging
          contexts:
            - context:
                cluster: arn:aws:eks:us-east-1:173509387151:cluster/crazyegg-prod
                user: arn:aws:eks:us-east-1:173509387151:cluster/crazyegg-prod
                namespace: prod
              name: arn:aws:eks:us-east-1:173509387151:cluster/crazyegg-prod
            - context:
                cluster: arn:aws:eks:us-west-2:173509387151:cluster/crazyegg-staging
                user: arn:aws:eks:us-west-2:173509387151:cluster/crazyegg-staging
                namespace: staging
              name: arn:aws:eks:us-west-2:173509387151:cluster/crazyegg-staging
          current-context: arn:aws:eks:us-east-1:173509387151:cluster/crazyegg-prod
          kind: Config
          preferences: {}
          users:
            - name: arn:aws:eks:us-east-1:173509387151:cluster/crazyegg-prod
              user:
                exec:
                  apiVersion: client.authentication.k8s.io/v1beta1
                  args:
                    - --region
                    - us-east-1
                    - eks
                    - get-token
                    - --cluster-name
                    - crazyegg-prod
                    - --output
                    - json
                  command: ${lib.getExe awscli}
            - name: arn:aws:eks:us-west-2:173509387151:cluster/crazyegg-staging
              user:
                exec:
                  apiVersion: client.authentication.k8s.io/v1beta1
                  args:
                    - --region
                    - us-west-2
                    - eks
                    - get-token
                    - --cluster-name
                    - crazyegg-staging
                    - --output
                    - json
                  command: ${lib.getExe awscli}
        '';
      };
    };
  };
}
