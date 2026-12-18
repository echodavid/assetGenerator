"""Embed the audited game scripts into the one-shot Studio setup program."""
from pathlib import Path
import argparse

ROOT = Path(__file__).resolve().parent


def long_bracket(value: str) -> str:
    equals = "="
    while "]" + equals + "]" in value:
        equals += "="
    return "[" + equals + "[\n" + value.rstrip() + "\n]" + equals + "]"


def build(output: Path) -> Path:
    template = (ROOT / "install_template.luau").read_text(encoding="utf-8")
    declarations = "\n".join((
        "local SERVER_SOURCE = " + long_bracket((ROOT / "ServerScript.server.luau").read_text(encoding="utf-8")),
        "local CLIENT_SOURCE = " + long_bracket((ROOT / "ClientScript.client.luau").read_text(encoding="utf-8")),
    ))
    if "__SOURCE_DECLARATIONS__" not in template:
        raise ValueError("Falta el marcador __SOURCE_DECLARATIONS__ en install_template.luau")
    output.write_text(template.replace("__SOURCE_DECLARATIONS__", declarations), encoding="utf-8")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(build(args.output.resolve()))
