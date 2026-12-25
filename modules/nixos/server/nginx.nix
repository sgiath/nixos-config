{
  config,
  lib,
  ...
}:
{
  config = lib.mkIf config.sgiath.roles.server.enable {
    users.users.sgiath.extraGroups = [ "nginx" ];

    security.acme = {
      acceptTerms = true;
      defaults = {
        email = "server@sgiath.dev";
        keyType = "ec384";
        dnsProvider = "cloudflare";
        dnsResolver = "1.1.1.1:53";
        credentialFiles = {
          CLOUDFLARE_EMAIL_FILE = "/data/secrets/cloudflare-email";
          CLOUDFLARE_DNS_API_TOKEN_FILE = "/data/secrets/cloudflare-token";
        };
      };
    };

    services.nginx = {
      enable = true;
      prependConfig = "worker_rlimit_nofile 65536;";
      eventsConfig = ''
        multi_accept on;
        worker_connections 2048;
      '';

      clientMaxBodySize = "2048M";
      enableQuicBPF = true;
      mapHashBucketSize = 128;
      mapHashMaxSize = 4096;
      serverNamesHashBucketSize = 128;
      serverNamesHashMaxSize = 2048;
      statusPage = true;

      recommendedBrotliSettings = true;
      recommendedGzipSettings = true;
      recommendedOptimisation = true;
      recommendedTlsSettings = true;
      sslProtocols = "TLSv1.3";
      recommendedProxySettings = true;
      commonHttpConfig = ''
        # Content negotiation helper used by sgiath.dev: default to HTML,
        # choose Markdown when the client Accept header includes text/markdown.
        map $http_accept $page_ext {
          default ".html";
          "~*text/markdown" ".md";
        }

        charset utf-8;
        log_not_found off;
        aio threads;
        directio 4m;

        client_body_buffer_size 1K;
        client_header_buffer_size 1k;

        proxy_headers_hash_max_size 1024;
        proxy_headers_hash_bucket_size 128;

        # allow the server to close connection on non responding client, this will free up memory
        reset_timedout_connection on;

        # if client stop responding, free up memory -- default 60
        send_timeout 20;
      '';
    };
  };
}
