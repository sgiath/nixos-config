{
  lib,
  stdenv,
  # KaTrain 1.21 requires Python <3.14. Use the default interpreter when
  # pyproject.toml allows it (UPSTREAM-WORKAROUNDS.md#katrain-kivy-python-api).
  python313Packages,
  fetchFromGitHub,
  fetchPypi,
  appimageTools,
  autoPatchelfHook,
  copyDesktopItems,
  makeDesktopItem,
  imagemagick,
  bzip2,
  ocl-icd,
  openssl,
  zlib,
}:

let
  pysgf = python313Packages.buildPythonPackage rec {
    pname = "pysgf";
    version = "1.1.0";
    pyproject = true;

    src = fetchPypi {
      inherit pname version;
      hash = "sha256-8PaRzU9Fj+ozR/mWUY2SZvI3bEX8J4t+n2rQZRjGlUk=";
    };

    build-system = [ python313Packages.hatchling ];
    dependencies = [ python313Packages.chardet ];

    pythonImportsCheck = [ "pysgf" ];

    meta = {
      description = "Simple parser for Go game records (SGF, NGF, GIB)";
      homepage = "https://github.com/sanderland/pysgf";
      license = lib.licenses.mit;
    };
  };

  src = fetchFromGitHub {
    owner = "sanderland";
    repo = "katrain";
    rev = "v${version}";
    hash = "sha256-kUUR4QYlK7tC6HLDWWBevb1CYIgNtlfLL1UQZUtdCJk=";
  };

  version = "1.21.0";

  # Upstream bundles KataGo for Linux as an AppImage (OpenCL backend, newer
  # than nixpkgs' katago). FUSE mounting does not work in the sandbox and the
  # AppRun shim hardcodes its own LD_LIBRARY_PATH, so unpack it and ship the
  # inner ELF, patched against nixpkgs libraries. Only libzip.so.4 is kept from
  # the AppImage: nixpkgs' libzip is soname 5.
  katagoAppImage = appimageTools.extract {
    pname = "katago";
    version = "bundled-${version}";
    src = "${src}/katrain/KataGo/katago";
  };
in
python313Packages.buildPythonApplication {
  pname = "katrain";
  inherit version src;
  pyproject = true;

  postPatch = ''
    rm katrain/KataGo/katago.exe katrain/KataGo/*.dll
    install -m755 ${katagoAppImage}/usr/bin/katago katrain/KataGo/katago
    install -m644 ${katagoAppImage}/usr/lib/libzip.so.4 katrain/KataGo/libzip.so.4
  '';

  pythonRelaxDeps = [ "chardet" ];

  build-system = [ python313Packages.hatchling ];

  dependencies = with python313Packages; [
    certifi
    chardet
    docutils
    ffpyplayer
    kivy
    pysgf
    screeninfo
    urllib3
    websocket-client
  ];

  nativeBuildInputs = [
    autoPatchelfHook
    copyDesktopItems
    imagemagick
  ];

  # Runtime libraries of the bundled katago binary and its libzip.so.4.
  buildInputs = [
    bzip2
    ocl-icd
    openssl
    stdenv.cc.cc.lib
    zlib
  ];

  # Kivy writes its config under $HOME on import.
  preCheck = ''
    export HOME=$(mktemp -d)
  '';

  nativeCheckInputs = [ python313Packages.pytestCheckHook ];

  # KaTrain 1.21 runs a real OpenCL engine here. Re-enable with a fast
  # sandbox backend (UPSTREAM-WORKAROUNDS.md#katrain-opencl-test-exclusion).
  disabledTests = [ "test_ai_strategies" ];

  desktopItems = [
    (makeDesktopItem {
      name = "katrain";
      desktopName = "KaTrain";
      comment = "Go/Baduk/Weiqi playing and teaching app with a variety of AIs";
      exec = "katrain";
      icon = "katrain";
      categories = [
        "Game"
        "BoardGame"
      ];
    })
  ];

  # Upstream only ships a multi-frame .ico; frame 2 is the 256x256 PNG.
  postInstall = ''
    mkdir -p $out/share/icons/hicolor/256x256/apps
    magick 'katrain/img/icon.ico[2]' $out/share/icons/hicolor/256x256/apps/katrain.png
  '';

  meta = {
    description = "Go/Baduk/Weiqi playing and teaching app with a variety of AIs";
    homepage = "https://github.com/sanderland/katrain";
    changelog = "https://github.com/sanderland/katrain/releases/tag/v${version}";
    license = lib.licenses.mit;
    mainProgram = "katrain";
    platforms = [ "x86_64-linux" ];
  };
}
