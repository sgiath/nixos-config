{ inputs }:
let
  externalOverlays = with inputs; [
    hermes-agent.overlays.default
    llm-agents.overlays.shared-nixpkgs
    prismlauncher.overlays.default
    herdr.overlays.default
  ];
  localOverlays = [
    (import ./sgiath { inherit inputs; })
    (final: _prev: { sgiath = import ../packages final; })
  ];
in
externalOverlays ++ localOverlays
