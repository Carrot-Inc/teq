"""Verify each cached scalac product against its own part of the reviewed fixture record."""
import errno
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from threading import Lock, Semaphore

from capture import capture_cross, compile_all, prepare_plugin, producer_views
from fixtures import digest, sources
import program_observation
from observe import (Libraries, SCALAC, check_fixture, cross_record, fixture_inputs, json_text, modules_of,
                     scalac_record)


MAX_SCALAC_JOBS = 6
RECORD_SCALAC_JOBS = 4
# A JVM start that prints its version.
JDK_VERSION_SECONDS = 30


def sha(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def entry_inventory(entry):
    files = {}
    for path in entry.rglob("*"):
        key = path.relative_to(entry).as_posix()
        if path.is_symlink():
            raise ValueError(f"unexpected symbolic link {key}")
        if path.is_dir():
            files[key] = None
        elif not path.is_file():
            raise ValueError(f"unexpected file type {key}")
        elif key != "manifest.json":
            files[key] = sha(path)
    return files


def use_entry(entry, name, record_digest, dest):
    try:
        if entry.is_symlink():
            raise ValueError("unexpected symbolic link")
        shutil.copytree(entry, dest, symlinks=True)
        path = dest / "manifest.json"
        if path.is_symlink() or not path.is_file():
            raise ValueError("missing or invalid manifest.json")
        manifest = json.loads(path.read_text())
        if manifest["key"] != entry.name or manifest["record"] != record_digest:
            raise ValueError("key or recorded observations differ")
        files = entry_inventory(dest)
        saved = manifest["files"]
        for key in sorted(files.keys() | saved.keys()):
            if key not in files or key not in saved or files[key] != saved[key]:
                raise ValueError(f"missing, extra or changed {key}")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ValueError(f"{name}: invalid scalac cache entry {entry.name}: {exc}") from exc


def fingerprint(value):
    return hashlib.sha256(json_text(value).encode()).hexdigest()


class Entry:
    """A recorder's entry has no reviewed rows: what scalac produced becomes the record and the entry's digest."""

    def __init__(self, root, name, inputs, rows, facts, dest):
        self.name = name
        self.path = root / f"{name}-{fingerprint(inputs)}"
        self.rows, self.facts = rows, facts
        self.record = None if rows is None else fingerprint([rows, facts])
        self.captured = None
        self.dest = dest

    def restore(self):
        if self.path.exists() or self.path.is_symlink():
            use_entry(self.path, self.name, self.record, self.dest)
            return True
        return False

    def publish(self, observe):
        with tempfile.TemporaryDirectory(dir=self.path.parent, prefix=f".{self.name}-") as tmp:
            product = Path(tmp) / "product"
            product.mkdir()
            actual, facts = observe(product)
            if self.rows is None:
                self.record = fingerprint([actual, facts])
                self.captured = actual, facts
            else:
                check_fixture(self.name, actual, self.rows, facts, self.facts)
            manifest = {"key": self.path.name, "record": self.record, "files": entry_inventory(product)}
            (product / "manifest.json").write_text(json_text(manifest))
            try:
                product.rename(self.path)
            except OSError as exc:
                # A concurrent capture may already have installed its complete directory.
                if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                    raise
            use_entry(self.path, self.name, self.record, self.dest)


class ProductCache:
    """With `recording`, every named fixture is captured anew by scalac and its rows are kept for its record."""

    def __init__(self, work, library, records, declarations, *, recording=False):
        cache_home = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        self.root = Path(os.environ.get("LIBRARY_MEMBERS_CACHE") or cache_home / "teq/library-members").resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.work, self.library = work, library
        self.records, self.declarations = records, declarations
        self.recording = recording
        status, timed_out, stdout, stderr = program_observation.bounded(program_observation.jvm("java", "-version"), JDK_VERSION_SECONDS)
        if timed_out or status:
            raise ValueError("java -version " + (f"timed out at its bound of {JDK_VERSION_SECONDS} s" if timed_out
                                                 else f"exit {status}"))
        from record import version
        self.common = [SCALAC, fingerprint(version()), sha(library), (stdout + stderr).decode()]
        self.capture = work / "capture"
        self.plugin_ready = False
        self.plugin_lock = Lock()
        self.scalac_limit = RECORD_SCALAC_JOBS if recording else MAX_SCALAC_JOBS
        self.scalac_jobs = Semaphore(self.scalac_limit)

    def scalac_entry(self, name, path):
        inputs = [*self.common, modules_of(path), digest(fixture_inputs(path), path)]
        dest = self.work / "products" / name
        if self.recording:
            return Entry(self.root, name, inputs, None, None, dest)
        rows = [r for r in self.records[name] if "over" not in r and "stages" not in r]
        stages = next(r["stages"] for r in self.records[name] if "stages" in r)
        rows.append({"fixture": name, "stages": {m: result for m, result in stages.items() if m != "over-teq"}})
        facts = {"families.tsv": self.declarations[name]["families.tsv"]}
        return Entry(self.root, name, inputs, rows, facts, dest)

    def prepare_products(self, selected, jobs):
        dest = self.work / "products"
        dest.mkdir(parents=True)
        entries, missing = {}, {}
        for name, path in selected:
            entry = self.scalac_entry(name, path)
            entries[name] = entry
            if self.recording or not entry.restore():
                missing[name] = path
        if missing:
            try:
                compile_all(missing, self.capture, self.library, min(self.scalac_limit, jobs))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                raise ValueError(f"scalac capture for {', '.join(missing)}: {exc}") from exc
            self.plugin_ready = True
            libraries = Libraries(self.library)
            try:
                for name, path in missing.items():
                    entries[name].publish(lambda product: scalac_record(name, path, self.capture, libraries, product))
            finally:
                libraries.close()
        if self.recording:
            for name, entry in entries.items():
                self.records[name], self.declarations[name] = entry.captured
        return {name: entry.path for name, entry in entries.items()}

    def prepare_cross(self, name, path, module, case, parents, error, libraries, dest):
        rows = facts = None
        if not self.recording:
            rows = [r for r in self.records[name] if r.get("over") == "teq"]
            stages = next(r["stages"] for r in self.records[name] if "stages" in r)
            if "over-teq" in stages:
                rows.append({"fixture": name, "stages": {"over-teq": stages["over-teq"]}})
            facts = {"over-teq.tsv": self.declarations[name]["over-teq.tsv"]}
        if error:
            actual, observed = cross_record(name, module, case, [{"producer_refused": error}])
            if not self.recording:
                check_fixture(name, actual, rows, observed, facts)
                return
        else:
            views = producer_views(parents, case)
            products = [(v.name, digest((p for p in v.rglob("*") if p.is_file()), v)) for v in views]
            inputs = [*self.common, products, digest(sources(path, module), path)]
            entry = Entry(self.root, name + "-over-teq", inputs, rows, facts, dest)
            if self.recording or not entry.restore():
                with self.plugin_lock:
                    if not self.plugin_ready:
                        self.capture.mkdir(parents=True, exist_ok=True)
                        prepare_plugin(self.capture)
                        self.plugin_ready = True
                with self.scalac_jobs:
                    captured = capture_cross(path, module, case, self.library, libraries, views, self.capture)
                entry.publish(lambda product: cross_record(name, module, case, captured, product))
            if not self.recording:
                return
            actual, observed = entry.captured
        # The oracle's order (observe.fixture_record): scalac's rows, the cross rows, then one stage inventory.
        inventory = self.records[name].pop()
        if "stages" in actual[-1]:
            inventory["stages"].update(actual[-1]["stages"])
            actual = actual[:-1]
        self.records[name].extend([*actual, inventory])
        self.declarations[name].update(observed)
