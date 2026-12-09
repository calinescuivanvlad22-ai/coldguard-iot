"""ColdGuard SHA-256 Hash Chain Builder & Tamper Detector."""

import csv
import hashlib
import json
import sys
from pathlib import Path


def compute_hash(data: dict) -> str:
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_chain(rows: list[dict], block_size: int = 10) -> list[dict]:
    chain = []
    prev_hash = "0" * 64
    for index, start in enumerate(range(0, len(rows), block_size)):
        readings = rows[start : start + block_size]
        readings_hash = compute_hash({"readings": readings})
        header = {
            "block_index": index,
            "prev_hash": prev_hash,
            "readings_hash": readings_hash,
        }
        block_hash = compute_hash(header)
        chain.append({**header, "readings": readings, "block_hash": block_hash})
        prev_hash = block_hash
    return chain


def verify_chain(chain: list[dict]) -> tuple[bool, str]:
    expected_prev = "0" * 64
    for block in chain:
        if block["prev_hash"] != expected_prev:
            return False, f"Broken link at Block {block['block_index']}: prev_hash mismatch."
        if compute_hash({"readings": block["readings"]}) != block["readings_hash"]:
            return False, f"Tampered readings detected inside Block {block['block_index']}."
        header = {
            "block_index": block["block_index"],
            "prev_hash": block["prev_hash"],
            "readings_hash": block["readings_hash"],
        }
        if compute_hash(header) != block["block_hash"]:
            return False, f"Block {block['block_index']} header hash mismatch."
        expected_prev = block["block_hash"]
    return True, f"Chain intact: {len(chain)} blocks verified."


def main():
    if len(sys.argv) < 2:
        print("Usage: python src/hash_chain_verifier.py <path_to_sparrow_export.csv>")
        sys.exit(1)
    csv_path = Path(sys.argv[1])
    with csv_path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("CSV file is empty.")
        sys.exit(1)
    chain = build_chain(rows, block_size=10)
    ok, msg = verify_chain(chain)
    print(f"[Original] {msg}")
    print(f"[Anchor Hash] Latest fingerprint to publish: {chain[-1]['block_hash']}")
    first_key = next(iter(chain[0]["readings"][0].keys()))
    chain[0]["readings"][0][first_key] = str(chain[0]["readings"][0][first_key]) + "_EDITED"
    ok_tamper, msg_tamper = verify_chain(chain)
    print(f"[Tamper Test] Intact={ok_tamper} -> {msg_tamper}")


if __name__ == "__main__":
    main()
