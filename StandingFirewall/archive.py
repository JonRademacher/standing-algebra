"""Index and verify the RICA integrated-state bundle the console ships with.

The console's gate is one artifact in a long chain: replay 059 sits on top of
nine earlier checkpoints, each of which preserves the one before it byte for
byte, and those preserve the original module archives and the genesis chain.
The whole bundle is committed unchanged at
``data/RICA_Full_Integrated_State_059.zip`` and is never unpacked to disk. This
module walks it in place - through every nested archive - and checks each
digest the bundle publishes about itself.

It decides nothing about the policy. It reports what the bundle claims, whether
the bytes still match the claim, and where they do not.
"""

from __future__ import annotations

import hashlib
import io
import json
import threading
import zipfile
from pathlib import Path
from typing import Any

BUNDLE = Path(__file__).resolve().parent / "data" / "RICA_Full_Integrated_State_059.zip"

MAX_DEPTH = 16          # the bundle nests thirteen deep; stop before anything pathological
MAX_CONTENT = 400_000   # characters served for a single file view
TEXT_SUFFIXES = frozenset({
    ".json", ".md", ".csv", ".py", ".txt", ".lean", ".v", ".smt2", ".sh",
    ".html", ".js", ".css", ".yml", ".yaml", ".bat", ".cfg", ".toml", ".cff",
})
PRESERVED_DIRS = frozenset({"original_archives", "supplemental_checkpoints"})
PRIOR_ART_LABELS = {
    "NIST_SP_800_207": "NIST SP 800-207 · zero trust architecture",
    "NIST_SP_800_193": "NIST SP 800-193 · platform firmware resiliency",
    "SLSA_provenance": "SLSA provenance",
    "OPA_policy": "Open Policy Agent · policy evaluation",
    "OPA_decisions": "Open Policy Agent · decision logs",
    "OPA_decision_logs": "Open Policy Agent · decision logs",
}

_lock = threading.Lock()
_index: "Bundle | None" = None


# ---------------------------------------------------------------------------
# small readers
# ---------------------------------------------------------------------------


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest_pairs(name: str, raw: bytes) -> list[tuple[str, str]]:
    """(path, digest) pairs published by a manifest, in either format."""
    text = raw.decode("utf-8", "replace")
    if name.endswith(".json"):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return []
        if isinstance(payload, dict):
            return [(str(key), str(value)) for key, value in payload.items()]
        return []
    pairs = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        digest, _, path = line.partition("  ")
        if path:
            pairs.append((path.strip(), digest.strip()))
    return pairs


def _tally_rows(raw: bytes) -> list[dict[str, str]]:
    """Rows of a REMAINING_TALLY.csv, without a CSV dependency."""
    lines = [line for line in raw.decode("utf-8", "replace").splitlines() if line.strip()]
    if not lines:
        return []
    header = lines[0].split(",")
    rows = []
    for line in lines[1:]:
        cells = line.split(",", len(header) - 1)
        rows.append(dict(zip(header, cells)))
    return rows


# ---------------------------------------------------------------------------
# the bundle index
# ---------------------------------------------------------------------------


class Bundle:
    """A read-only index over the nested archives of one bundle file."""

    def __init__(self, path: Path = BUNDLE) -> None:
        self.path = path
        self.nodes: list[dict[str, Any]] = []
        self.root = self._add(path.name, "bundle", None, (), 0)
        with zipfile.ZipFile(path) as handle:
            self._walk(handle, self.root, (), 0)
        self._measure(self.root)
        self._describe()

    # -- construction ---------------------------------------------------

    def _add(self, name: str, kind: str, parent: int | None, chain: tuple[str, ...],
             depth: int, size: int | None = None, digest: str | None = None,
             text: bool = False) -> int:
        node = {
            "id": len(self.nodes),
            "name": name,
            "kind": kind,
            "size": size,
            "sha256": digest,
            "text": text,
            "parent": parent,
            "children": [],
            "depth": depth,
            "chain": chain,
            "members": {},
            "describe": {},
            "files": 0,
            "bytes": 0,
            "broken": None,
        }
        self.nodes.append(node)
        if parent is not None:
            self.nodes[parent]["children"].append(node["id"])
        return node["id"]

    def _walk(self, handle: zipfile.ZipFile, parent: int, chain: tuple[str, ...],
              depth: int) -> None:
        dirs: dict[tuple[str, ...], int] = {}
        members: dict[str, str] = {}
        for info in handle.infolist():
            if info.is_dir():
                continue
            parts = [part for part in info.filename.split("/") if part]
            if not parts:
                continue
            cursor = parent
            key: list[str] = []
            for part in parts[:-1]:
                key.append(part)
                marker = tuple(key)
                if marker not in dirs:
                    dirs[marker] = self._add(part, "dir", cursor, chain, depth)
                cursor = dirs[marker]
            name = parts[-1]
            try:
                data = handle.read(info.filename)
            except (zipfile.BadZipFile, RuntimeError, OSError):
                self._add(name, "file", cursor, chain + (info.filename,), depth,
                          size=info.file_size, text=False)
                continue
            digest = _digest(data)
            members[info.filename] = digest
            if name.lower().endswith(".zip") and depth < MAX_DEPTH:
                node_id = self._add(name, "archive", cursor, chain + (info.filename,),
                                    depth, size=len(data), digest=digest)
                try:
                    inner = zipfile.ZipFile(io.BytesIO(data))
                except zipfile.BadZipFile:
                    self.nodes[node_id]["broken"] = "archive cannot be opened"
                else:
                    self._walk(inner, node_id, chain + (info.filename,), depth + 1)
            else:
                self._add(name, "file", cursor, chain + (info.filename,), depth,
                          size=len(data), digest=digest,
                          text=Path(name).suffix.lower() in TEXT_SUFFIXES)
        self.nodes[parent]["members"] = members

    def _measure(self, node_id: int) -> tuple[int, int]:
        node = self.nodes[node_id]
        if node["kind"] == "file":
            node["files"], node["bytes"] = 1, int(node["size"] or 0)
            return node["files"], node["bytes"]
        files = size = 0
        for child in node["children"]:
            child_files, child_bytes = self._measure(child)
            files += child_files
            size += child_bytes
        node["files"], node["bytes"] = files, size
        return files, size

    # -- reading --------------------------------------------------------

    def read(self, chain: tuple[str, ...]) -> bytes:
        with zipfile.ZipFile(self.path) as handle:
            current: zipfile.ZipFile = handle
            data = b""
            for position, member in enumerate(chain):
                data = current.read(member)
                if position < len(chain) - 1:
                    current = zipfile.ZipFile(io.BytesIO(data))
            return data

    def logical_path(self, node_id: int) -> str:
        names = []
        cursor: int | None = node_id
        while cursor is not None:
            node = self.nodes[cursor]
            if node["parent"] is not None:
                names.append(node["name"])
            cursor = node["parent"]
        return "/".join(reversed(names))

    # -- what each archive says about itself ----------------------------

    def _manifests(self, node: dict[str, Any]) -> list[dict[str, Any]]:
        """Every digest list this archive publishes, checked against its bytes.

        A path in a manifest is resolved against the manifest's own directory,
        the archive root, and the archive's single top-level folder in turn:
        the older checkpoints write all three conventions.
        """
        members = node["members"]
        tops = {name.split("/")[0] + "/" for name in members}
        top = next(iter(tops)) if len(tops) == 1 else ""
        found = []
        for name in members:
            short = name.rsplit("/", 1)[-1]
            if short not in ("SHA256_MANIFEST.json", "SHA256SUMS.txt"):
                continue
            base = name.rsplit("/", 1)[0] + "/" if "/" in name else ""
            pairs = _manifest_pairs(short, self.read(node["chain"] + (name,)))
            failures = []
            for entry, published in pairs:
                actual = None
                for candidate in (base + entry, entry, top + entry):
                    if candidate in members:
                        actual = members[candidate]
                        break
                if actual is None:
                    failures.append({"entry": entry, "problem": "not in archive"})
                elif actual != published:
                    failures.append({"entry": entry, "problem": "digest differs"})
            found.append({"path": name, "file": short, "checked": len(pairs),
                          "failures": failures})
        return found

    def _registry(self, node: dict[str, Any]) -> dict[str, Any] | None:
        members = node["members"]
        name = next((n for n in members if n.rsplit("/", 1)[-1] == "RELEASE_REGISTRY.json"), None)
        if name is None:
            return None
        try:
            payload = json.loads(self.read(node["chain"] + (name,)))
        except (json.JSONDecodeError, zipfile.BadZipFile):
            return {"file": "RELEASE_REGISTRY.json", "checks": [], "failures": 1}
        if not isinstance(payload, dict):
            return {"file": "RELEASE_REGISTRY.json", "checks": [], "failures": 1}
        checks, failures = [], 0
        for key, value in payload.items():
            if not key.endswith("_sha256"):
                continue
            target = self._registry_target(key, members)
            ok = target is not None and members[target] == value
            if not ok:
                failures += 1
            checks.append({
                "key": key,
                "target": target.rsplit("/", 1)[-1] if target else None,
                "ok": ok,
            })
        return {
            "file": "RELEASE_REGISTRY.json",
            "checks": checks,
            "failures": failures,
            "status": payload.get("status"),
        }

    @staticmethod
    def _registry_target(key: str, members: dict[str, str]) -> str | None:
        """Which member a registry digest is supposed to describe."""
        names = list(members)
        if "parent" in key:
            nested = [n for n in names if n.lower().endswith(".zip")]
            preferred = [n for n in nested
                         if "previous" in n.lower() or "ancestors" in n.lower()]
            return (preferred or nested or [None])[0]
        if "patent" in key:
            return next((n for n in names if n.lower().endswith(".docx")), None)
        return next((n for n in names
                     if n.rsplit("/", 1)[-1].startswith("receipt_")
                     and n.lower().endswith(".json")), None)

    def _describe(self) -> None:
        for node in self.nodes:
            if node["kind"] not in ("archive", "bundle") or node["broken"]:
                continue
            members = node["members"]
            info: dict[str, Any] = {
                "manifests": self._manifests(node),
                "registry": self._registry(node),
                "cycle": None,
                "status": None,
                "claim": None,
                "tests": None,
                "limitations": [],
                "tally": None,
                "receipt": None,
            }
            receipt_name = next(
                (n for n in members
                 if n.rsplit("/", 1)[-1].startswith("receipt_") and n.lower().endswith(".json")),
                None,
            )
            if receipt_name:
                try:
                    receipt = json.loads(self.read(node["chain"] + (receipt_name,)))
                except (json.JSONDecodeError, zipfile.BadZipFile):
                    receipt = None
                if isinstance(receipt, dict):
                    info["receipt"] = receipt_name.rsplit("/", 1)[-1]
                    info["cycle"] = receipt.get("cycle")
                    info["status"] = receipt.get("status")
                    outcome = receipt.get("comparative_outcome")
                    if isinstance(outcome, dict):
                        info["claim"] = outcome.get("claim")
                    if isinstance(receipt.get("tests"), dict):
                        info["tests"] = receipt["tests"]
                    limits = receipt.get("limitations") or receipt.get("limits")
                    if isinstance(limits, list):
                        info["limitations"] = [str(item) for item in limits]
            registry = info["registry"]
            if info["status"] is None and registry and registry.get("status"):
                info["status"] = registry["status"]
            tally_name = next(
                (n for n in members if n.rsplit("/", 1)[-1] == "REMAINING_TALLY.csv"), None
            )
            if tally_name:
                info["tally"] = _tally_rows(self.read(node["chain"] + (tally_name,)))
            node["describe"] = info

    # -- roles ----------------------------------------------------------

    def _parts(self, node_id: int) -> list[str]:
        return self.logical_path(node_id).split("/")

    def checkpoints(self) -> list[int]:
        """The linear spine: newest first, each preserving the one before it."""
        out = []
        for node in self.nodes:
            if node["kind"] not in ("archive", "bundle") or node["broken"]:
                continue
            if PRESERVED_DIRS & set(self._parts(node["id"])):
                continue
            describe = node["describe"]
            if (describe.get("registry") or describe.get("manifests")
                    or describe.get("receipt") or describe.get("tally")):
                out.append(node["id"])
        return out

    def preserved(self) -> list[int]:
        out = []
        for node in self.nodes:
            if node["kind"] != "archive":
                continue
            if PRESERVED_DIRS & set(self._parts(node["id"])):
                out.append(node["id"])
        return out

    # -- payloads -------------------------------------------------------

    def tree(self, node_id: int) -> dict[str, Any]:
        node = self.nodes[node_id]
        out: dict[str, Any] = {
            "id": node["id"],
            "name": node["name"],
            "kind": node["kind"],
        }
        if node["kind"] == "file":
            out["size"] = node["size"]
            out["text"] = node["text"]
        else:
            out["files"] = node["files"]
            out["bytes"] = node["bytes"]
        if node["children"]:
            out["children"] = [self.tree(child) for child in node["children"]]
        return out

    def summary(self) -> dict[str, Any]:
        archives = [node for node in self.nodes if node["kind"] == "archive"]
        checked = failures = 0
        discrepancies: list[dict[str, Any]] = []
        for node in self.nodes:
            if node["kind"] not in ("archive", "bundle"):
                continue
            if node["broken"]:
                failures += 1
                discrepancies.append({
                    "archive": self.logical_path(node["id"]),
                    "manifest": "—",
                    "entry": node["name"],
                    "problem": node["broken"],
                })
                continue
            for manifest in node["describe"].get("manifests") or []:
                checked += manifest["checked"]
                for failure in manifest["failures"]:
                    failures += 1
                    discrepancies.append({
                        "archive": self.logical_path(node["id"]),
                        "manifest": manifest["path"],
                        "entry": failure["entry"],
                        "problem": failure["problem"],
                    })
            registry = node["describe"].get("registry")
            if registry:
                for check in registry["checks"]:
                    checked += 1
                    if not check["ok"]:
                        failures += 1
                        discrepancies.append({
                            "archive": self.logical_path(node["id"]),
                            "manifest": registry["file"],
                            "entry": check["key"],
                            "problem": "digest differs",
                        })

        spine = []
        for node_id in self.checkpoints():
            node = self.nodes[node_id]
            describe = node["describe"]
            manifests = describe.get("manifests") or []
            registry = describe.get("registry") or {}
            spine.append({
                "id": node_id,
                "name": node["name"],
                "cycle": describe.get("cycle"),
                "status": describe.get("status"),
                "claim": describe.get("claim"),
                "receipt": describe.get("receipt"),
                "files": node["files"],
                "bytes": node["bytes"],
                "checked": sum(item["checked"] for item in manifests)
                + len(registry.get("checks") or []),
                "failures": sum(len(item["failures"]) for item in manifests)
                + int(registry.get("failures") or 0),
                "tally_rows": len(describe.get("tally") or []),
            })

        preserved = []
        for node_id in self.preserved():
            node = self.nodes[node_id]
            describe = node["describe"]
            manifests = describe.get("manifests") or []
            preserved.append({
                "id": node_id,
                "name": node["name"],
                "path": self.logical_path(node_id),
                "files": node["files"],
                "bytes": node["bytes"],
                "cycle": describe.get("cycle"),
                "checked": sum(item["checked"] for item in manifests),
                "failures": sum(len(item["failures"]) for item in manifests),
            })

        return {
            "bundle": {
                "name": self.path.name,
                "bytes": self.path.stat().st_size,
                "sha256": _digest(self.path.read_bytes()),
                "archives": len(archives),
                "files": self.nodes[self.root]["files"],
                "unpacked_bytes": self.nodes[self.root]["bytes"],
                "depth": max(node["depth"] for node in self.nodes) + 1,
            },
            "verification": {
                "verified": failures == 0,
                "checked": checked,
                "failures": failures,
                "discrepancies": discrepancies,
            },
            "checkpoints": spine,
            "preserved": preserved,
            **self._highlights(spine),
            "tree": self.tree(self.root),
        }

    def _newest_with(self, suffix: str) -> tuple[int, str] | None:
        for node_id in self.checkpoints():
            node = self.nodes[node_id]
            match = next((n for n in node["members"] if n.rsplit("/", 1)[-1] == suffix), None)
            if match:
                return node_id, match
        return None

    def _read_member(self, node_id: int, member: str) -> Any:
        try:
            return json.loads(self.read(self.nodes[node_id]["chain"] + (member,)))
        except (json.JSONDecodeError, zipfile.BadZipFile):
            return None

    def _highlights(self, spine: list[dict[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {
            "obligations": [],
            "obligation_counts": {},
            "prior_art": [],
            "patent": None,
            "translator": [],
            "comparator": None,
        }

        newest = self.checkpoints()[0] if self.checkpoints() else None
        if newest is not None:
            tally = self.nodes[newest]["describe"].get("tally") or []
            out["obligations"] = [
                {
                    "obligation": row.get("obligation", ""),
                    "status": row.get("status", ""),
                    "closure": row.get("closure", ""),
                }
                for row in tally
            ]
            counts: dict[str, int] = {}
            for row in out["obligations"]:
                counts[row["status"]] = counts.get(row["status"], 0) + 1
            out["obligation_counts"] = counts

        found = self._newest_with("PRIOR_ART_REFERENCES.json")
        if found:
            references = self._read_member(*found) or {}
            if isinstance(references, dict):
                out["prior_art"] = [
                    {"key": key, "label": PRIOR_ART_LABELS.get(key, key), "url": url}
                    for key, url in references.items()
                ]

        found = self._newest_with("PATENT_SOURCE_EXCERPTS.json")
        if found:
            excerpts = self._read_member(*found) or []
            if isinstance(excerpts, list):
                out["patent"] = {
                    "excerpts": [
                        {"paragraph": item.get("paragraph_index"), "text": item.get("text", "")}
                        for item in excerpts if isinstance(item, dict)
                    ]
                }

        found = self._newest_with("TRANSLATOR_REMAINING.json")
        if found:
            rows = self._read_member(*found) or []
            if isinstance(rows, list):
                out["translator"] = [
                    {"id": row.get("id"), "name": row.get("name"), "status": row.get("status")}
                    for row in rows if isinstance(row, dict)
                ]

        newest = self.checkpoints()[0] if self.checkpoints() else None
        if newest is not None:
            node = self.nodes[newest]
            receipt_name = node["describe"].get("receipt")
            if receipt_name:
                receipt = self._read_member(newest, next(
                    n for n in node["members"] if n.rsplit("/", 1)[-1] == receipt_name
                )) or {}
                if isinstance(receipt, dict):
                    outcome = receipt.get("comparative_outcome") or {}
                    cases = []
                    for case_id, case in (receipt.get("cases") or {}).items():
                        arm = (case or {}).get("GEGA_RICA") or {}
                        cases.append({
                            "id": case_id,
                            "decision": arm.get("decision"),
                            "reasons": arm.get("reasons") or [],
                            "differs": bool((case or {}).get("decision_difference")),
                        })
                    out["comparator"] = {
                        "cycle": receipt.get("cycle"),
                        "status": receipt.get("status"),
                        "utc": receipt.get("utc"),
                        "case_count": receipt.get("case_count"),
                        "cases": cases,
                        "outcome": {
                            "same": outcome.get("same_admission_decisions"),
                            "different": outcome.get("different_admission_decisions"),
                            "claim": outcome.get("claim"),
                            "transition_traces": outcome.get("additional_reconstructible_transition_trace"),
                        },
                        "tests": receipt.get("tests") or {},
                        "limitations": receipt.get("limitations") or receipt.get("limits") or [],
                    }
        return out


# ---------------------------------------------------------------------------
# module surface
# ---------------------------------------------------------------------------


def index() -> Bundle:
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                if not BUNDLE.is_file():
                    raise ValueError(f"bundle not found at {BUNDLE.name}")
                _index = Bundle()
    return _index


def summary() -> dict[str, Any]:
    return index().summary()


def content(node_id: int) -> dict[str, Any]:
    bundle = index()
    if not 0 <= node_id < len(bundle.nodes):
        raise ValueError("no such entry")
    node = bundle.nodes[node_id]
    if node["kind"] in ("dir", "bundle"):
        raise ValueError("that entry is a directory")
    payload: dict[str, Any] = {
        "id": node_id,
        "name": node["name"],
        "path": bundle.logical_path(node_id),
        "kind": node["kind"],
        "size": node["size"],
        "sha256": node["sha256"],
        "text": node["text"],
        "content": None,
    }
    if node["kind"] == "archive":
        payload["entries"] = len(node["members"])
        payload["note"] = "an archive — expand it in the tree to read its entries"
        return payload
    data = bundle.read(node["chain"])
    if not node["text"]:
        payload["note"] = f"{len(data)} bytes; not a text artifact, so only its digest is shown"
        return payload
    text = data.decode("utf-8", "replace")
    payload["truncated"] = len(text) > MAX_CONTENT
    payload["content"] = text[:MAX_CONTENT]
    return payload
