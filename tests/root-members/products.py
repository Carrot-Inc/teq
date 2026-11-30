import base64
import json
from pathlib import Path

from measure import Failure, HERE, failure, load, loads, run, workers_section

PRODUCTS = HERE / "products"
LIB_SOURCE = PRODUCTS / "RootCalls.scala"
CLIENTS = ("product-hash", "product-controls")
PRODUCERS = ("old", "scalac", "new")


def compile_library(directory, js):
    classes = directory / "oracle-library"
    args = ["scala-cli", "--power", "compile", "-S", "3.8.4", "--server=false", "--offline",
            "--workspace", directory / "library-work", "--compilation-output", classes, "-sourceroot", PRODUCTS]
    if js:
        args += ["--js", "--js-version", "1.22.0"]
    p = run(args + [LIB_SOURCE], directory)
    if p.returncode or not (classes / "RootCalls.tasty").is_file():
        failure(p)
    return classes


def pickle_fixture(classes):
    return {p.name: base64.b64encode(p.read_bytes()).decode() for p in sorted(classes.iterdir()) if p.is_file()}


def manifest_text(fields):
    # products::Manifest::to_json prefixes write::hash of the remaining JSON.
    body = json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()
    mask = (1 << 64) - 1
    h = len(body)
    for offset in range(0, len(body) + 1, 8):
        word = int.from_bytes(body[offset:offset + 8], "little")
        rotated = ((h << 27) | (h >> 37)) & mask
        h = ((rotated ^ word) * 0x9e3779b97f4a7c15) & mask
    identity = h ^ (h >> 32)
    return '{"identity":"%016x",' % identity + body[1:].decode() + "\n"


def portable_manifest(path):
    text = path.read_text()
    fields = loads(text)
    del fields["identity"]
    if text != manifest_text(fields):
        raise Failure(f"{path.name}: inconsistent identity")
    if Path(fields["root"]) != PRODUCTS:
        raise Failure(f"{path.name}: unexpected source root")
    return dict(fields, root=".")


def restore(path, dest):
    files = load(path)
    manifest = files.pop("manifest", None)
    files.pop("analysis", None)
    if "RootCalls.tasty" not in files:
        raise Failure(f"missing pickle in {path}")
    for name, value in files.items():
        if Path(name).name != name:
            raise Failure(f"invalid product name {name}")
        (dest / name).write_bytes(base64.b64decode(value, validate=True))
    if manifest:
        fields = loads(manifest)
        fields["root"] = str(PRODUCTS)
        (dest / "teq-products.json").write_text(manifest_text(fields))


def produce(teq, directory, workers):
    dest = directory / "new"
    cmd = [teq, "compiler", "check", LIB_SOURCE.name, "--sourceroot", ".", "--products", dest,
           "--diagnostics", directory / "diags", "--threads", str(workers), "--time"]
    p = run(cmd, directory, cwd=PRODUCTS)
    if p.returncode:
        failure(p)
    diagnostics = (directory / "diags").read_text().splitlines()
    if any(json.loads(line)["severity"] == "error" for line in diagnostics):
        failure(p)
    workers_section(p, workers, "producer")
    manifest = dest / "teq-products.json"
    if not manifest.is_file():
        raise Failure("producer --products: missing product manifest")
    fields = portable_manifest(manifest)
    if not any(item["source"] == LIB_SOURCE.name and item["tasty"] == "RootCalls.tasty"
               and (dest / item["tasty"]).is_file() for item in fields["products"]):
        raise Failure("producer manifest lacks RootCalls.tasty")


def prepare(teq, directory, workers):
    directory.mkdir()
    produce(teq, directory, workers)
    for producer in ("old", "scalac"):
        dest = directory / producer
        dest.mkdir()
        restore(PRODUCTS / f"{producer}.json", dest)
