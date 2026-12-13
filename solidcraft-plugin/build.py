"""Build the SolidCraft plugin: python solidcraft-plugin/build.py [--no-cargo]

src/ (Rust) -> cad4ai/cad4ai.wasm (a WebAssembly component) -> check and tests on SolidCraft's own host -> cad4ai.zip
(plugin.json, component and icons, what SolidCraft installs). Needs Rust with the wasm32-unknown-unknown target and wasm-tools
(RUST_TOOLCHAIN=+1.99.1 picks a toolchain); --no-cargo only checks, tests and packs the committed component."""
import os
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "viewer"))
PKG = os.path.join(HERE, "cad4ai")


def run(*cmd, cwd=HERE):
    print("$", " ".join(os.path.basename(c) if os.path.isabs(c) else c for c in cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def main():
    if "--no-cargo" not in sys.argv:
        tc = [os.environ["RUST_TOOLCHAIN"]] if os.environ.get("RUST_TOOLCHAIN") else []
        # panic messages carry source paths: keep the builder's home folder out of the published component
        os.environ["CARGO_ENCODED_RUSTFLAGS"] = f"--remap-path-prefix={os.path.expanduser('~')}=~"
        run("cargo", *tc, "build", "--release", "--target", "wasm32-unknown-unknown", cwd=os.path.join(HERE, "src"))
        run("wasm-tools", "component", "new",
            os.path.join(HERE, "src", "target", "wasm32-unknown-unknown", "release", "cad4ai_solidcraft.wasm"),
            "-o", os.path.join(PKG, "cad4ai.wasm"))
    from cadtools.sc import client
    cli = client.find_cli()
    if cli:
        run(cli, "plugin", "check", PKG)
        run(cli, "plugin", "test", PKG, "--require-cases")
    else:
        print("SolidCraft is not installed: the package is not checked")
    with zipfile.ZipFile(os.path.join(HERE, "cad4ai.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for n in ("plugin.json", "cad4ai.wasm", *sorted("icons/" + i for i in os.listdir(os.path.join(PKG, "icons")))):
            with open(os.path.join(PKG, n), "rb") as f:
                i = zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0))
                i.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(i, f.read())
    print("packed", os.path.join(HERE, "cad4ai.zip"))


if __name__ == "__main__":
    main()
