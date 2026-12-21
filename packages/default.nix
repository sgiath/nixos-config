pkgs: {
  auto-review = pkgs.callPackage ./auto-review { };
  bird = pkgs.callPackage ./bird { };
  blender-mcp = pkgs.callPackage ./blender-mcp { };
  boat = pkgs.callPackage ./boat { };
  browse = pkgs.callPackage ./browse { };
  burn-iso = pkgs.callPackage ./burn-iso { };
  clear-cache = pkgs.callPackage ./clear-cache { };
  davinci-resolve-mcp = pkgs.callPackage ./davinci-resolve-mcp { };
  dnd5etools = pkgs.callPackage ./dnd5etools { };
  fix-images = pkgs.callPackage ./fix-images { };
  fix-video = pkgs.callPackage ./fix-video { };
  gh-pr-artifact = pkgs.callPackage ./gh-pr-artifact { };
  hokum = pkgs.callPackage ./hokum { };
  katrain = pkgs.callPackage ./katrain { };
  live-install = pkgs.callPackage ./live-install { };
  nak = pkgs.callPackage ./nak { };
  proton-cal = pkgs.callPackage ./proton-cal { };
  nebula-jetkvm = pkgs.callPackage ./nebula-jetkvm { };
  quickshell = pkgs.callPackage ./quickshell { };
  relay-tester = pkgs.callPackage ./relay-tester { };
  sq-pq = pkgs.callPackage ./sq-pq { };
  t3code-nightly = pkgs.callPackage ./t3code-nightly { };
  t3code-nightly-desktop = pkgs.callPackage ./t3code-nightly-desktop { };
  t3code-nightly-device-tools = pkgs.callPackage ./t3code-nightly-device-tools { };
  update = pkgs.callPackage ./update { };
  whiteboard = pkgs.callPackage ./whiteboard { };
}
