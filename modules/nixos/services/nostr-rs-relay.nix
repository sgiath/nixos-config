{
  config,
  lib,
  pkgs,
  ...
}:
{
  config = lib.mkIf (config.sgiath.roles.server.enable && config.services.nostr-rs-relay.enable) {
    services = {
      nostr-rs-relay = {
        # Rust 1.100 no longer infers () for discarded SQLx 0.6.3 replies.
        # Remove when the relay builds unpatched (UPSTREAM-WORKAROUNDS.md#nostr-sqlx).
        package = pkgs.nostr-rs-relay.overrideAttrs (
          old:
          lib.optionalAttrs (old.version == "0.10.0") {
            postPatch = (old.postPatch or "") + ''
              postgres="$cargoDepsCopy"/source-registry-0/sqlx-core-0.6.3/src/postgres
              substituteInPlace "$postgres/connection/executor.rs" \
                --replace-fail 'recv_expect(MessageFormat::ParseComplete)' 'recv_expect::<()>(MessageFormat::ParseComplete)'
              substituteInPlace "$postgres/copy.rs" \
                --replace-fail 'recv_expect(MessageFormat::ReadyForQuery)' 'recv_expect::<()>(MessageFormat::ReadyForQuery)' \
                --replace-fail 'recv_expect(MessageFormat::CommandComplete).await' 'recv_expect::<()>(MessageFormat::CommandComplete).await'
            '';
          }
        );

        settings = {
          info = {
            relay_url = "wss://nostr.sgiath.dev/";
            name = "sgiath";
            description = "A nostr relay owned by sgiath";
            pubkey = "0000002855ad7906a7568bf4d971d82056994aa67af3cf0048a825415ac90672";
            contact = "mailto:nostr@sgiath.dev";
          };

          network = {
            port = 12849;
            host = "127.0.0.1";
            remote_ip_header = "x-forwarded-for";
          };

          authorization = {
            pubkey_whitelist = [
              # sgiath
              "0000002855ad7906a7568bf4d971d82056994aa67af3cf0048a825415ac90672"
              # niamh
              "000000923dde9c287d0ac418785da8f66603225362bc59025fdb3c5cc5b93ce8"
            ];
            nip42_auth = false;
            nip42_dms = false;
          };

          verified_users = {
            mode = "disabled";
            domain_whitelist = [ "sgiath.dev" ];
            verify_expiration = "1 week";
            verify_update_frequency = "24 hours";
            max_consecutive_failures = 5;
          };
        };
      };

      nginx.virtualHosts = {
        "nostr.sgiath.dev" = {
          # SSL
          onlySSL = true;
          kTLS = true;

          # ACME
          enableACME = true;
          acmeRoot = null;

          locations = {
            "/" = {
              proxyWebsockets = true;
              proxyPass = "http://127.0.0.1:12849";
            };
          };
        };
        # /.well-known/nostr.json on sgiath.dev is served by Cloudflare Workers
        # from the sgiath.dev site repo.
      };
    };
  };
}
