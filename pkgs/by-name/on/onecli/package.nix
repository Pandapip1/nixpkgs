{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,
  makeWrapper,
  libndctl,
  libxcrypt-legacy,
  sysfsutils,
}:

stdenv.mkDerivation (finalAttrs: {
  pname = "onecli";
  version = "5.3.0";

  src = fetchurl {
    url = "https://download.lenovo.com/servers/mig/2025/08/06/62881/lnvgy_utl_lxce_onecli02d-${finalAttrs.version}_linux_indiv.tgz";
    hash = "sha256-FCIRQgzJRBRGwA2O7SOtJMX2q7y+97TFeKJra4ofOyk=";
  };

  sourceRoot = ".";

  nativeBuildInputs = [
    autoPatchelfHook
    makeWrapper
  ];

  buildInputs = [
    stdenv.cc.cc.lib
    libndctl
    libxcrypt-legacy
    sysfsutils
  ];

  dontConfigure = true;
  dontBuild = true;

  installPhase = ''
    runHook preInstall

    mkdir -p $out/opt/onecli $out/bin
    cp -r . $out/opt/onecli
    rm -f $out/opt/onecli/env-vars $out/opt/onecli/install_completion.sh

    addAutoPatchelfSearchPath $out/opt/onecli/libs

    makeWrapper $out/opt/onecli/OneCli $out/bin/onecli

    runHook postInstall
  '';

  meta = {
    description = "Lenovo XClarity Essentials OneCLI, command line tool for managing Lenovo servers";
    homepage = "https://support.lenovo.com/solutions/ht116433";
    license = lib.licenses.unfree;
    sourceProvenance = [ lib.sourceTypes.binaryNativeCode ];
    platforms = [ "x86_64-linux" ];
    mainProgram = "onecli";
    maintainers = [ ];
  };
})
