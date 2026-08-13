#!/usr/bin/env python3
"""
PoHC E1 REAL recorded-run (2026-08-12) — mock KMS, real everything else.

Per-component honesty label:
  ETSI-014 KMS ............ MOCK   (Toshiba KMS lives on the KirQ lab LAN, unreachable here;
                                    swap-in point is qkd_client's real mTLS ETSI-014 client)
  CHSH witness physics .... SIMULATED (ideal Bell model; the classical bound S<=2 is the
                                    machine-checked theorem QHProofs/CHSH.lean)
  mix_keys(QKD (+) PQC) ... REAL   (SHA3 combiner, actual key bytes)
  Falcon signature ........ REAL   (Falcon-512 via paraxiom-pqc; RPC contract max 1400 B)
  Chain ................... REAL   (local QuantumHarmony devnet, SPHINCS+ extrinsics,
                                    PQ-BFT/COHR finality actually advancing)
  Submission .............. REAL   (quantumharmony_submitTaskAttestation ->
                                    pallet_axiom_attestation::anchor_attestation)
  Inclusion + finality .... REAL   (extrinsic located in a block by blake2_256 scan;
                                    waits until finalized head >= inclusion block)

On-chain binding: task_hash = SHA-256(key_ID) [dedup], audit_chain_hash = SHA-256(Falcon sig)
(the RPC validates the signature length but stores only its hash on-chain).

Localhost only — the RPC carries the SPHINCS+ secret; NEVER use against a public endpoint.
"""

import hashlib, json, math, random, subprocess, sys, time, urllib.request

RPC = "http://127.0.0.1:9944"
CLI = "<CHAIN-WORKSPACE>/tools/pohc-falcon-attest/target/release/pohc-falcon-attest"
KEYSTORE_DIR = "<DEVNET-WORKDIR>/qh-devnet-local/chains/qh_devnet/keystore"
WORK = "<DEVNET-WORKDIR>/e1-real"
EVIDENCE = "<CHAIN-WORKSPACE>/docs/pohc-e1-real-evidence-2026-08-12.json"
SEED = 20260812

def rpc(method, params=None):
    req = urllib.request.Request(RPC, method="POST",
        data=json.dumps({"id": 1, "jsonrpc": "2.0", "method": method, "params": params or []}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        out = json.load(r)
    if "error" in out:
        raise RuntimeError(f"{method}: {out['error']}")
    return out["result"]

def sha256(b): return hashlib.sha256(b).digest()
def blake2_256(b): return hashlib.blake2b(b, digest_size=32).digest()
def header_number(h): return int(h["number"], 16)

def best_number(): return header_number(rpc("chain_getHeader"))
def finalized_number(): return header_number(rpc("chain_getHeader", [rpc("chain_getFinalizedHead")]))

# -- twox128 (xxhash64 x2, LE) for Substrate storage prefixes; self-tested below --
_M = (1 << 64) - 1
def _rotl(x, r): return ((x << r) | (x >> (64 - r))) & _M
def _xxh64(d, seed):
    P1, P2, P3, P4, P5 = (0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F,
                          0x165667B19E3779F9, 0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5)
    n = len(d); i = 0
    if n >= 32:
        v = [(seed + P1 + P2) & _M, (seed + P2) & _M, seed & _M, (seed - P1) & _M]
        while i <= n - 32:
            for j in range(4):
                k = int.from_bytes(d[i:i+8], "little")
                v[j] = (v[j] + k * P2) & _M; v[j] = _rotl(v[j], 31); v[j] = (v[j] * P1) & _M; i += 8
        h = (_rotl(v[0], 1) + _rotl(v[1], 7) + _rotl(v[2], 12) + _rotl(v[3], 18)) & _M
        for j in range(4):
            k = (v[j] * P2) & _M; k = _rotl(k, 31); k = (k * P1) & _M
            h ^= k; h = (h * P1 + P4) & _M
    else:
        h = (seed + P5) & _M
    h = (h + n) & _M
    while i <= n - 8:
        k = int.from_bytes(d[i:i+8], "little"); k = (k * P2) & _M; k = _rotl(k, 31); k = (k * P1) & _M
        h ^= k; h = _rotl(h, 27); h = (h * P1 + P4) & _M; i += 8
    if i <= n - 4:
        h ^= (int.from_bytes(d[i:i+4], "little") * P1) & _M; h = _rotl(h, 23); h = (h * P2 + P3) & _M; i += 4
    while i < n:
        h ^= (d[i] * P5) & _M; h = _rotl(h, 11); h = (h * P1) & _M; i += 1
    h ^= h >> 33; h = (h * P2) & _M; h ^= h >> 29; h = (h * P3) & _M; h ^= h >> 32
    return h
def twox128(s):
    b = s.encode()
    return _xxh64(b, 0).to_bytes(8, "little").hex() + _xxh64(b, 1).to_bytes(8, "little").hex()
assert twox128("System") == "26aa394eea5630e07c48ae0c9558cef7", "twox128 self-test failed"

def run_cli(*args):
    p = subprocess.run([CLI, *args], capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()

def witness_chsh(rng, n=50_000):
    a = [0.0, math.pi / 4]; b = [math.pi / 8, 3 * math.pi / 8]
    settings = [(a[0], b[0], +1), (a[0], b[1], -1), (a[1], b[0], +1), (a[1], b[1], +1)]
    S = 0.0
    for (av, bv, sgn) in settings:
        p = math.cos(av - bv) ** 2
        S += sgn * (sum(1 if rng.random() < p else -1 for _ in range(n)) / n)
    return round(S, 4)

def main():
    ev = {"run": "pohc-e1-real-2026-08-12", "seed": SEED, "labels": {
        "kms": "MOCK", "witness_physics": "SIMULATED", "mix_keys": "REAL",
        "falcon_signature": "REAL (Falcon-512)", "chain": "REAL (local devnet)",
        "submission": "REAL (anchor_attestation)", "finality": "REAL (PQ-BFT/COHR)"}}

    # 0. chain context (also salts the mock key so re-runs don't collide with dedup)
    chain = rpc("system_chain"); b0 = best_number(); f0 = finalized_number()
    print(f"chain: {chain}   best #{b0}   finalized #{f0}")
    ev["chain_name"], ev["best_at_start"], ev["finalized_at_start"] = chain, b0, f0

    # 1. MOCK ETSI-014 KMS — both SAEs receive the same key by key_ID
    rng = random.Random(SEED + b0)
    qkd_key = bytes(rng.getrandbits(8) for _ in range(32))
    key_ID = sha256(b"key_ID|pqtg-master-alice|" + qkd_key + str(b0).encode()).hex()[:32]
    slave_key = qkd_key  # mock KMS: dec_keys?key_ID returns the same bytes
    agree = qkd_key == slave_key
    print(f"[MOCK KMS] key_ID={key_ID}  endpoint-agreement={agree}")
    ev["etsi014_key_ID"], ev["endpoint_key_agreement"] = key_ID, agree

    # 2. REAL mix_keys
    pqc_key = bytes(rng.getrandbits(8) for _ in range(32))
    mixed = hashlib.sha3_256(b"QH-mix_keys-v1" + qkd_key + pqc_key).digest()
    ev["mixed_key_digest"] = mixed.hex()[:16]

    # 3. SIMULATED-physics CHSH witness
    S = witness_chsh(rng)
    verdict = "PASS" if S > 2.03 else "REJECT"
    print(f"[witness] CHSH S = {S} -> {verdict}   (classical ceiling 2 is Lean-proven)")
    ev["witness_chsh_S"], ev["witness_verdict"] = S, verdict

    # 4. REAL Falcon-512 sign over the canonical attestation core
    core = json.dumps({"key_ID": key_ID, "agree": agree, "mixed": mixed.hex(),
                       "S_milli": int(S * 1000), "chain": chain, "salt_block": b0},
                      separators=(",", ":"), sort_keys=True).encode()
    import os; os.makedirs(WORK, exist_ok=True)
    msg_path = f"{WORK}/attestation-core.json"
    open(msg_path, "wb").write(core)
    rc, out, err = run_cli("keygen", "--out-dir", WORK, "--algo", "falcon512")
    assert rc == 0, f"keygen failed: {err}"
    pk_hex = json.loads(out)["pk_hex"]
    rc, out, err = run_cli("sign", "--sk", f"{WORK}/falcon512.sk", "--msg-file", msg_path, "--algo", "falcon512")
    assert rc == 0, f"sign failed: {err}"
    sig = json.loads(out); sig_hex, sig_len = sig["sig_hex"], sig["sig_len"]
    rc, _, _ = run_cli("verify", "--pk", f"{WORK}/falcon512.pk", "--msg-file", msg_path,
                       "--sig-hex", sig_hex, "--algo", "falcon512")
    assert rc == 0, "self-verify failed"
    print(f"[Falcon-512 REAL] sig_len={sig_len}B  self-verify exit=0")
    ev["falcon"] = {"algo": "Falcon-512", "sig_len": sig_len,
                    "pk_digest": sha256(bytes.fromhex(pk_hex)).hex()[:16],
                    "self_verify_exit": 0}

    # 5. REAL submission via the node's purpose-built RPC
    with open(f"{KEYSTORE_DIR}/{sorted(__import__('os').listdir(KEYSTORE_DIR))[0]}") as f:
        secret = f.read().strip().strip('"')
    task_hash = sha256(bytes.fromhex(key_ID)).hex()
    description_hash = sha256(core).hex()
    audit_chain_hash = sha256(bytes.fromhex(sig_hex)).hex()
    fingerprint = "falcon512:" + sha256(bytes.fromhex(pk_hex)).hex()[:32]
    step_count = int(S * 1000)  # CHSH S in milli-units
    tx_hash = rpc("quantumharmony_submitTaskAttestation",
                  [task_hash, description_hash, step_count, fingerprint,
                   sig_hex, audit_chain_hash, "pqtg-etsi014", secret, ""])
    print(f"[REAL submit] tx_hash = {tx_hash}")
    ev["onchain"] = {"task_hash": task_hash, "description_hash": description_hash,
                     "audit_chain_hash": audit_chain_hash, "signer_fingerprint": fingerprint,
                     "step_count_milliS": step_count, "provider": "pqtg-etsi014",
                     "tx_hash": tx_hash}

    # 6. REAL inclusion: find the block whose extrinsic CONTAINS our payload.
    #    (The custom RPC's returned tx hash uses its own convention, observed != blake2(raw
    #     extrinsic) on 2026-08-12 — payload containment is the robust match. A SPHINCS+
    #     envelope is ~50KB, so the attestation extrinsic is unmistakable.)
    incl = None; xt_hash = None; scanned = b0
    deadline = time.time() + 60
    while incl is None and time.time() < deadline:
        head = best_number()
        while scanned <= head and incl is None:
            bh = rpc("chain_getBlockHash", [scanned])
            for xt in rpc("chain_getBlock", [bh])["block"]["extrinsics"]:
                if task_hash in xt and fingerprint.encode().hex() in xt:
                    incl = (scanned, bh)
                    xt_hash = blake2_256(bytes.fromhex(xt[2:])).hex()
                    break
            scanned += 1
        if incl is None: time.sleep(1)
    assert incl, "extrinsic not found in any block within 60s"
    print(f"[REAL inclusion] block #{incl[0]}  {incl[1][:18]}...  blake2(xt)=0x{xt_hash[:16]}...")
    ev["onchain"]["inclusion_xt_blake2"] = "0x" + xt_hash

    # 7. REAL finality: wait until finalized head >= inclusion block
    deadline = time.time() + 60
    while (fin := finalized_number()) < incl[0] and time.time() < deadline:
        time.sleep(1)
    finalized = fin >= incl[0]
    print(f"[REAL finality] finalized head #{fin} >= inclusion #{incl[0]} : {finalized}")
    ev["onchain"].update({"inclusion_block": incl[0], "inclusion_block_hash": incl[1],
                          "finalized_head_at_check": fin, "FINALIZED": finalized})

    # 8. REAL storage proof: the pallet row exists at the FINALIZED head.
    #    AttestationByTaskHash[task_hash] -> attestation id (u64), under prefix
    #    twox128("AxiomAttestation"). Dispatch success, not just inclusion.
    fin_hash = rpc("chain_getFinalizedHead")
    keys = rpc("state_getKeysPaged", ["0x" + twox128("AxiomAttestation"), 100, None, fin_hash])
    row = next((k for k in keys if task_hash in k), None)
    row_val = rpc("state_getStorage", [row, fin_hash]) if row else None
    if row:
        print(f"[REAL storage] AttestationByTaskHash row at finalized head: FOUND, value {row_val}")
    else:
        print("[REAL storage] row NOT FOUND — dispatch failed (inclusion != success)")
    ev["onchain"]["storage_row_key"] = row
    ev["onchain"]["storage_row_value"] = row_val
    ok = finalized and row is not None

    json.dump(ev, open(EVIDENCE, "w"), indent=2)
    print("-" * 72)
    print(f"evidence pack -> {EVIDENCE}")
    print("RESULT:", "E1 REAL RUN COMPLETE — real Falcon-512 attestation anchored, "
          "FINALIZED, and present in pallet storage on a real PQ-BFT chain "
          "(KMS mocked, labeled)." if ok
          else "INCOMPLETE — see fields above; do not claim success.")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
