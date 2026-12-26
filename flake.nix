{
  description = "Darkmatter Mono, a variable monospace for code";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = {
    self,
    nixpkgs,
  }: let
    inherit (nixpkgs) lib;
    perSystem = make:
      lib.genAttrs ["aarch64-darwin" "aarch64-linux" "x86_64-linux"]
      (system: make nixpkgs.legacyPackages.${system});
  in {
    # The fonts, for `fonts.packages` in a NixOS or nix-darwin configuration.
    packages = perSystem (pkgs: {
      default = pkgs.runCommand "darkmatter-mono" {
        meta = {
          description = "Variable monospace for code";
          license = lib.licenses.ofl;
          platforms = lib.platforms.all;
        };
      } ''
        install -Dm 644 -t $out/share/fonts/truetype ${./fonts}/*.ttf
      '';
    });

    # `nix run` installs them for the current user.
    apps = perSystem (pkgs: let
      fonts = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
      home =
        if pkgs.stdenv.hostPlatform.isDarwin
        then "$HOME/Library/Fonts"
        else "\${XDG_DATA_HOME:-$HOME/.local/share}/fonts";
    in {
      default = {
        type = "app";
        meta.description = "Install Darkmatter Mono for the current user";
        program = lib.getExe (pkgs.writeShellApplication {
          name = "install-darkmatter-mono";
          runtimeInputs = [pkgs.coreutils] ++ lib.optional pkgs.stdenv.hostPlatform.isLinux pkgs.fontconfig;
          text =
            ''
              fonts="${home}"
              install -Dm 644 -t "$fonts" ${fonts}/share/fonts/truetype/*.ttf
              echo "Installed Darkmatter Mono in $fonts"
            ''
            + lib.optionalString pkgs.stdenv.hostPlatform.isLinux ''
              fc-cache "$fonts"
            '';
        });
      };
    });

    # uv fetches the Python packages that build.py names.
    devShells = perSystem (pkgs: {
      default = pkgs.mkShellNoCC {packages = [pkgs.uv];};
    });

    checks = self.packages;
  };
}
