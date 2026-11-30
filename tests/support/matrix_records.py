"""Versioned JSON lines with one record per generated cell."""
import hashlib
import json


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key}")
        result[key] = value
    return result


def parse(line):
    value = json.loads(line, object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def exact_ids(where, want, got):
    missing = set(want) - set(got)
    extra = set(got) - set(want)
    if missing or extra:
        raise ValueError(f"{where}: missing {sorted(missing)}, unexpected {sorted(extra)}")


def record_digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:12]


def read_table(path, version, ids, validate):
    rows = {}
    ids = set(ids)
    with path.open() as f:
        head = parse(f.readline())
        checksum = head.pop("sha256", None)
        if head != version:
            raise ValueError(f"{path}: record version differs from generator")
        digest = hashlib.sha256()
        for num, line in enumerate(f, 2):
            digest.update(line.encode())
            try:
                row = parse(line)
                key = row.pop("id")
                if not isinstance(key, str):
                    raise ValueError("expected a cell id")
                if key not in ids:
                    raise ValueError(f"unknown cell {key}")
                validate(key, row)
            except (KeyError, ValueError) as e:
                raise ValueError(f"{path}:{num}: {e}") from e
            if key in rows:
                raise ValueError(f"{path}: duplicate {key}")
            rows[key] = row
    if digest.hexdigest() != checksum:
        raise ValueError(f"{path}: corrupt record")
    exact_ids(str(path), ids, rows)
    return rows


def write_table(path, version, rows):
    def line(record):
        return json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"

    body = "".join(line({"id": k, **r}) for k, r in sorted(rows.items()))
    head = version | {"sha256": hashlib.sha256(body.encode()).hexdigest()}
    path.write_text(line(head) + body)
