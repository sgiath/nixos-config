{ inputs }:
let
  externalOverlays = with inputs; [
    hyprland.overlays.default
    hermes-agent.overlays.default
    llm-agents.overlays.shared-nixpkgs
    prismlauncher.overlays.default
    comfyui.overlays.default
    herdr.overlays.default
  ];
  localOverlays = [
    (import ./sgiath { inherit inputs; })
    (import ./comfyui { inherit inputs; })
    (final: _prev: { sgiath = import ../packages final; })
  ];
in
externalOverlays ++ localOverlays
