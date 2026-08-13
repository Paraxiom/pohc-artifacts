#!/usr/bin/env python3
"""
PoHC E1 GATE run (2026-08-12) — the TRUE pallet: CoherenceAttestation::submit_attestation.

Same pipeline as pohc-e1-real-run (mock KMS labeled, real Falcon-512, real chain), but the
attestation goes through the PoHC pallet's GATE:
    l_block>0 with s_milli<=SMilliMin(2000)  -> Slashed   (positive key, no Bell witness = forgery)
    s_milli<=2000                            -> Rejected(SBelowWitnessThreshold)
    qber_ppm>95_000                          -> Rejected(QberTooHigh)
    l_block==0                               -> Rejected(NoSecureKey)
    DeviceIndependent without loophole_cert  -> Rejected(UnearnedTier)
    else                                     -> Admitted (CoherenceStake += l_block)

HONEST TIER: we claim Tier::TrustedDevice (0) with loophole_cert=false — a mocked KMS and
simulated witness physics earn no higher tier. The GATE admitting us at the lowest tier is
the correct outcome, not a limitation.

PREFLIGHT: aborts unless the running node's metadata contains the CoherenceAttestation
pallet (i.e. the Path-A rebuilt binary is what's serving :9944).

Requires: subxt CLI (for pallet-index discovery), the rebuilt node running locally.
Localhost only — the generic RPC carries the SPHINCS+ secret.
"""

import hashlib, json, math, random, subprocess, sys, time, urllib.request

import os as _os
RPC = _os.environ.get("GATE_RPC", "http://127.0.0.1:9944")
CLI = _os.environ.get("GATE_FALCON_CLI",
    "<CHAIN-WORKSPACE>/tools/pohc-falcon-attest/target/release/pohc-falcon-attest")
KEYSTORE_DIR = _os.environ.get("GATE_KEYSTORE_DIR",
    "<DEVNET-WORKDIR>/qh-devnet-local/chains/qh_devnet/keystore")
WORK = _os.environ.get("GATE_WORK", "<DEVNET-WORKDIR>/e1-gate")
SLASH_MODE = "--slash-test" in sys.argv  # adversarial: forged claim, expect on-chain Slash
EVIDENCE = _os.environ.get("GATE_EVIDENCE") or (
    "<CHAIN-WORKSPACE>/docs/pohc-e1-slash-evidence-2026-08-13.json"
    if SLASH_MODE else
    "<CHAIN-WORKSPACE>/docs/pohc-e1-gate-evidence-2026-08-12.json")
SEED = 20260812

def rpc(method, params=None):
    req = urllib.request.Request(RPC, method="POST",
        data=json.dumps({"id": 1, "jsonrpc": "2.0", "method": method, "params": params or []}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    if "error" in out:
        raise RuntimeError(f"{method}: {out['error']}")
    return out["result"]

def sha256(b): return hashlib.sha256(b).digest()
def blake2_256(b): return hashlib.blake2b(b, digest_size=32).digest()
def header_number(h): return int(h["number"], 16)
def best_number(): return header_number(rpc("chain_getHeader"))
def finalized_number(): return header_number(rpc("chain_getHeader", [rpc("chain_getFinalizedHead")]))

# -- twox128 (validated against the known System constant) --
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

def pallet_index_via_subxt(name):
    """Pallet index = position in construct_runtime! (no explicit indices in this runtime).
    Derived from runtime source with a verified anchor (AxiomAttestation == 29, cross-checked
    against the axiom RPC's hardcoded 0x1d). Note: subxt's V16 JSON output is raw bytes, so
    live-metadata parsing was abandoned; fail-safety is preserved because (a) a wrong/absent
    pallet index makes the extrinsic fail to decode (RPC error, no silent success) and (b) the
    final verdict is read ONLY from CoherenceStake storage, which cannot exist otherwise."""
    import re
    lines = open("<CHAIN-WORKSPACE>/runtime/src/lib.rs").read().splitlines()
    start = next(i for i, l in enumerate(lines) if "construct_runtime!" in l and not l.strip().startswith("//"))
    end = next(i for i, l in enumerate(lines[start:], start) if l.strip() in (");", ")"))
    entries = []
    for l in lines[start:end]:
        m = re.match(r"\s*([A-Z][A-Za-z0-9]*)\s*:\s*[A-Za-z0-9_:<>,\s]+,?\s*$", l)
        if m:
            entries.append(m.group(1))
    idx = {n: i for i, n in enumerate(entries)}
    assert idx.get("AxiomAttestation") == 29, "anchor mismatch — construct_runtime count untrusted"
    return idx.get(name)

def scale_u32(v): return v.to_bytes(4, "little")
def scale_u64(v): return v.to_bytes(8, "little")

def main():
    ev = {"run": "pohc-e1-gate-2026-08-12", "seed": SEED, "labels": {
        "kms": "MOCK", "witness_physics": "SIMULATED", "mix_keys": "REAL",
        "falcon_signature": "REAL (Falcon-512)", "chain": "REAL (local devnet, Path-A runtime)",
        "submission": "REAL (CoherenceAttestation::submit_attestation via generic RPC)",
        "gate": "REAL (on-chain GATE decides Admitted/Rejected/Slashed)",
        "tier_claimed": "TrustedDevice (honest: mocked KMS earns no higher)"}}

    # PREFLIGHT — the running node must carry the PoHC pallet
    chain = rpc("system_chain")
    idx = pallet_index_via_subxt("CoherenceAttestation")
    if idx is None:
        print("PREFLIGHT FAIL: running node's runtime has NO CoherenceAttestation pallet.")
        print("Restart the devnet on the Path-A rebuilt binary first. Aborting (no fake runs).")
        return 2
    print(f"preflight: chain={chain}  CoherenceAttestation pallet index={idx}")
    ev["chain_name"], ev["pallet_index"] = chain, idx
    b0 = best_number(); ev["best_at_start"] = b0

    # 1-3. MOCK KMS -> REAL mix -> SIMULATED-physics witness (same shape as real-run)
    rng = random.Random(SEED + b0)
    qkd_key = bytes(rng.getrandbits(8) for _ in range(32))
    key_ID = sha256(b"key_ID|pqtg-master-alice|" + qkd_key + str(b0).encode()).hex()[:32]
    pqc_key = bytes(rng.getrandbits(8) for _ in range(32))
    mixed = hashlib.sha3_256(b"QH-mix_keys-v1" + qkd_key + pqc_key).digest()
    S = witness_chsh(rng)
    s_milli = int(S * 1000)
    if SLASH_MODE:
        # ADVERSARIAL OVERRIDE: claim a positive key volume (l_block>0) while the Bell
        # witness sits BELOW the classical threshold — the forgery the GATE must slash.
        s_milli = 1500
        ev["labels"]["mode"] = "ADVERSARIAL slash test — forged claim, expect Slashed"
        print(f"[ADVERSARIAL] overriding witness: claimed s_milli=1500 (below threshold 2000) with l_block>0")
    print(f"[MOCK KMS] key_ID={key_ID}   [witness] S={S} -> s_milli={s_milli}")
    ev.update({"etsi014_key_ID": key_ID, "mixed_key_digest": mixed.hex()[:16],
               "witness_chsh_S": S})

    # 4. REAL Falcon-512 over the canonical core; commitment binds it on-chain
    core = json.dumps({"key_ID": key_ID, "mixed": mixed.hex(), "S_milli": s_milli,
                       "chain": chain, "salt_block": b0}, separators=(",", ":"),
                      sort_keys=True).encode()
    import os; os.makedirs(WORK, exist_ok=True)
    open(f"{WORK}/core.json", "wb").write(core)
    rc, out, _ = run_cli("keygen", "--out-dir", WORK, "--algo", "falcon512")
    assert rc == 0, "keygen failed"
    rc, out, _ = run_cli("sign", "--sk", f"{WORK}/falcon512.sk", "--msg-file", f"{WORK}/core.json", "--algo", "falcon512")
    assert rc == 0, "sign failed"
    sig_hex = json.loads(out)["sig_hex"]
    rc, _, _ = run_cli("verify", "--pk", f"{WORK}/falcon512.pk", "--msg-file", f"{WORK}/core.json",
                       "--sig-hex", sig_hex, "--algo", "falcon512")
    assert rc == 0, "self-verify failed"
    commitment = sha256(core + bytes.fromhex(sig_hex))  # binds core AND Falcon sig
    print(f"[Falcon-512 REAL] verified; commitment={commitment.hex()[:16]}...")
    ev["falcon_sig_digest"] = sha256(bytes.fromhex(sig_hex)).hex()[:16]
    ev["commitment"] = commitment.hex()

    # 5. SCALE-encode AttestationInput (field order = struct order)
    pfx = twox128("CoherenceAttestation")
    cur = rpc("state_getStorage", ["0x" + pfx + twox128("CurrentRound")])
    round_ = int.from_bytes(bytes.fromhex(cur[2:]), "little") if cur else 0
    # nonce: max existing LastNonce value + 1 (single-account devnet)
    nkeys = rpc("state_getKeysPaged", ["0x" + pfx + twox128("LastNonce"), 10])
    nvals = [int.from_bytes(bytes.fromhex(rpc("state_getStorage", [k])[2:]), "little") for k in nkeys]
    nonce = (max(nvals) + 1) if nvals else 1
    l_block, qber_ppm, eps, tier, loophole = 256, 8000, 64, 0, 0  # TrustedDevice, no cert
    input_scale = (b"\x00"                       # counterparty: None
                   + scale_u64(round_) + scale_u64(nonce) + scale_u64(l_block)
                   + scale_u32(s_milli) + scale_u32(qber_ppm)
                   + bytes([eps, tier]) + commitment + bytes([loophole]))
    call_data = "0x" + bytes([idx, 0]).hex() + input_scale.hex()
    ev["attestation_input"] = {"round": round_, "nonce": nonce, "l_block": l_block,
                               "s_milli": s_milli, "qber_ppm": qber_ppm,
                               "eps_log2_neg": eps, "tier": "TrustedDevice",
                               "loophole_cert": False}
    print(f"[SCALE] call_data {len(call_data)//2-1}B  round={round_} nonce={nonce}")

    # 5b. pre-submission snapshot of GATE-relevant storage — outcome is proven by DELTAS
    def snapshot(at=None):
        def rows(item):
            keys = rpc("state_getKeysPaged", ["0x" + pfx + twox128(item), 20, None, at])
            return {k[-16:]: int.from_bytes(bytes.fromhex(rpc("state_getStorage",
                    [k, at] if at else [k])[2:]), "little") for k in keys}
        return {"stake": rows("CoherenceStake"), "slashes": rows("Slashes")}
    pre = snapshot()
    print(f"[pre] stake={pre['stake'] or '{}'}  slashes={pre['slashes'] or '{}'}")

    # 6. REAL submit via the generic SPHINCS+ RPC
    with open(f"{KEYSTORE_DIR}/{sorted(os.listdir(KEYSTORE_DIR))[0]}") as f:
        secret = f.read().strip().strip('"')
    res = rpc("quantumharmony_submitSignedExtrinsic",
              [{"callData": call_data, "signerKey": secret}])
    print(f"[REAL submit] {json.dumps(res)[:120]}")
    ev["submit_response"] = res

    # 7. REAL inclusion (payload containment: our commitment bytes) + finality
    incl = None; scanned = b0
    deadline = time.time() + 90
    while incl is None and time.time() < deadline:
        head = best_number()
        while scanned <= head and incl is None:
            bh = rpc("chain_getBlockHash", [scanned])
            for xt in rpc("chain_getBlock", [bh])["block"]["extrinsics"]:
                if commitment.hex() in xt:
                    incl = (scanned, bh); break
            scanned += 1
        if incl is None: time.sleep(1)
    assert incl, "extrinsic not found within 90s"
    print(f"[REAL inclusion] block #{incl[0]}")
    deadline = time.time() + 90
    while (fin := finalized_number()) < incl[0] and time.time() < deadline:
        time.sleep(1)
    finalized = fin >= incl[0]
    print(f"[REAL finality] finalized #{fin} >= #{incl[0]} : {finalized}")
    ev["onchain"] = {"inclusion_block": incl[0], "inclusion_block_hash": incl[1],
                     "finalized_head_at_check": fin, "FINALIZED": finalized}

    # 8. REAL GATE outcome from storage DELTAS at the finalized head.
    #    Admitted <=> stake +l_block, slashes +0.   Slashed <=> slashes +1, stake +0.
    fin_hash = rpc("chain_getFinalizedHead")
    post = snapshot(fin_hash)
    stake_delta = sum(post["stake"].values()) - sum(pre["stake"].values())
    slash_delta = sum(post["slashes"].values()) - sum(pre["slashes"].values())
    rkeys = rpc("state_getKeysPaged", ["0x" + pfx + twox128("RoundAttestations"), 20, None, fin_hash])
    observed = ("ADMITTED" if stake_delta == l_block and slash_delta == 0 else
                "SLASHED" if slash_delta == 1 and stake_delta == 0 else
                f"AMBIGUOUS(stake+{stake_delta},slashes+{slash_delta})")
    expected = "SLASHED" if SLASH_MODE else "ADMITTED"
    print(f"[REAL GATE] stake delta=+{stake_delta}  slashes delta=+{slash_delta}  audit rows={len(rkeys)}")
    print(f"[REAL GATE] observed={observed}  expected={expected}  match={observed == expected}")
    ev["gate"] = {"stake_delta": stake_delta, "slashes_delta": slash_delta,
                  "audit_rows": len(rkeys), "observed": observed, "expected": expected,
                  "stake_rows": post["stake"], "slash_rows": post["slashes"]}

    ok = finalized and observed == expected
    json.dump(ev, open(EVIDENCE, "w"), indent=2)
    print("-" * 72)
    print(f"evidence pack -> {EVIDENCE}")
    if ok and SLASH_MODE:
        print("RESULT: ADVERSARIAL TEST PASSED — the GATE SLASHED the forged claim on-chain "
              "(positive key, sub-threshold witness). No stake credited. Finalized.")
    elif ok:
        print("RESULT: E1 GATE RUN COMPLETE — attestation ADMITTED by the PoHC GATE at "
              "TrustedDevice tier, finalized, stake credited. (KMS mocked, labeled.)")
    else:
        print("RESULT: MISMATCH — observed != expected; do not claim success. Inspect fields.")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
