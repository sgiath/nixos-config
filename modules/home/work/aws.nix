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
      profile="$(jq -er '
        .profile.info_cache | to_entries | map(select(.value.name == "CrazyEgg"))
        | if length == 1 then .[0].key else empty end
      ' "$local_state")" || { echo "CrazyEgg Chrome profile unavailable." >&2; exit 1; }
      if [[ "$1" == --check ]]; then exit 0; fi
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
      pkgs.coreutils
      pkgs.util-linux
      pkgs.jq
    ];
    text = ''
      usage() {
        printf 'Usage: aws-login [--agent] [--remote] | aws-login --submit ID < code-file\n'
      }

      if [[ "''${1:-}" == --submit ]]; then
        [[ $# == 2 && $2 =~ ^[[:alnum:]]{10}$ ]] || { usage >&2; exit 2; }
        fifo="$XDG_RUNTIME_DIR/aws-login.$2/code"
        [[ -p "$fifo" ]] || { echo "No pending AWS login for this ID." >&2; exit 1; }
        { head -n 1; printf '\nn\n'; } | timeout 5 dd of="$fifo" conv=nocreat,notrunc status=none
        exit
      fi

      agent=false
      remote=${if config.sgiath.roles.desktop.enable then "false" else "true"}
      for arg in "$@"; do
        case "$arg" in
          --agent) agent=true ;;
          --remote) remote=true ;;
          -h|--help) usage; exit 0 ;;
          *) usage >&2; exit 2 ;;
        esac
      done

      unset AWS_PROFILE AWS_DEFAULT_PROFILE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_CREDENTIAL_EXPIRATION
      export AWS_PAGER=""
      check_session() {
        local arn identity
        identity="$(timeout 20 aws --profile default --output json sts get-caller-identity)" || return 1
        arn="$(jq -r '.Arn // empty' <<<"$identity")" || return 1
        if [[ "$arn" != ${lib.escapeShellArg loginSessionArn} ]]; then
          printf 'Unexpected AWS identity via [default]: %s\n' "$arn" >&2
          return 1
        fi
        if ! "$agent"; then printf '%s\n' "$identity"; fi
        timeout 20 aws --profile default iam get-account-summary >/dev/null
      }

      if "$agent"; then
        exec 9>"$XDG_RUNTIME_DIR/aws-login.lock"
        flock -n 9 || { echo "AWS login already in progress on this host." >&2; exit 1; }
        if failure="$(check_session 2>&1)"; then
          echo "CrazyEgg AWS session ready."
          exit 0
        fi
        case "$failure" in
          *"reauthenticate"*"aws login"*|*"ExpiredToken"*|*"AccessDenied"*"no identity-based policy allows"*"iam:GetAccountSummary"*) ;;
          *) echo "''${failure:-AWS session check timed out.}" >&2; exit 1 ;;
        esac
      fi

      ${lib.optionalString config.sgiath.roles.desktop.enable ''
        if ! "$remote"; then
          if [[ -n "''${WAYLAND_DISPLAY:-}" || -n "''${DISPLAY:-}" ]] && \
              ${lib.getExe crazyeggBrowser} --check; then
            export BROWSER=${lib.getExe crazyeggBrowser}
          else
            remote=true
          fi
        fi
      ''}
      extra_args=(--profile crazyegg)
      if "$remote"; then
        extra_args+=(--remote)
      fi

      if "$agent" && "$remote"; then
        dir="$(mktemp -d "$XDG_RUNTIME_DIR/aws-login.XXXXXXXXXX")"
        trap 'rm -f "$dir/code"; rmdir "$dir"' EXIT
        mkfifo -m 600 "$dir/code"
        printf 'Private reply within 5 minutes: aws-login --submit %s < CODE_FILE\n' "''${dir##*.}"
        timeout 300 aws login "''${extra_args[@]}" <>"$dir/code"
      elif "$agent"; then
        timeout 300 aws login "''${extra_args[@]}" </dev/null 9>&-
      else
        aws login "''${extra_args[@]}"
      fi

      if ! result="$(check_session 2>&1)"; then
        echo "''${result:-AWS session check timed out.}" >&2
        if [[ "$result" == *"AccessDenied"*"no identity-based policy allows"*"iam:GetAccountSummary"* ]]; then
          echo "The browser may have reused an AWS session older than 8 hours. Sign out of the AWS Console before retrying." >&2
        fi
        exit 1
      fi
      if "$agent"; then echo "CrazyEgg AWS session renewed and ready."; else echo "$result"; fi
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
