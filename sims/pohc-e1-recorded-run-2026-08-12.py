#!/usr/bin/env python3
"""
PoHC E1 recorded-run simulation (2026-08-12).

Extends the CHSH witness sim into the full E1 pipeline, producing a REPRODUCIBLE
evidence pack -- the "recorded run" the E1 provenance gap was missing.

Pipeline (per eval-spec E1):
  ETSI-014 KMS       -> master SAE + slave SAE hold the SAME key (by key_ID)   [E3 seed]
  mix_keys(qkd, pqc) -> QKD (+) PQC combiner
  coherence witness  -> CHSH S is the physical attestation payload
  PQTG signs         -> Falcon-1024 in prod; hash-based stand-in here (labeled)
  N validators co-sign -> finalize iff votes >= ceil(2N/3)
  -> tx_hash + finalized height, logged to a JSON evidence pack

Scenario A: healthy link (witness present)  -> attest + finalize
Scenario B: QKD/witness OUTAGE (no key/S)    -> block STILL finalizes
            (witness is a monitoring SIDECAR, not a consensus gate) [E5]

Honest scope: mock KMS, hash-based signature stand-in, simulated votes. Demonstrates
INTEGRATION / FEASIBILITY + the recorded-evidence discipline. NOT a security proof, and
NOT proof the key is physically quantum -- that is the provenance frontier.

Reproducible, seed-pinned. Run: python3 pohc-e1-recorded-run-2026-08-12.py
"""
import hashlib, hmac, json, math, random

SEED = 20260812
BASE_HEIGHT = 1_048_576            # fixed logical height (reproducibility)
BASE_TS = "2026-08-12T15:00:00Z"   # fixed logical clock (a live run stamps wall-clock)
N_VALIDATORS = 4                   # devnet N=4
QUORUM = math.ceil(2 * N_VALIDATORS / 3)   # = 3

def h(*parts):
    m = hashlib.sha3_256()
    for p in parts:
        m.update(p if isinstance(p, bytes) else str(p).encode())
    return m.hexdigest()

# ---------- mock ETSI GS QKD 014 KMS (deterministic stand-in for a real Toshiba KMS) ----------
class MockETSI014KMS:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.store = {}
    def get_enc_key(self, master_sae, size_bytes=32):
        key = bytes(self.rng.getrandbits(8) for _ in range(size_bytes))
        key_ID = h("key_ID", master_sae, key)[:32]     # ETSI-014 "key_ID" field
        self.store[key_ID] = key
        return key_ID, key, {"latency_ms": round(self.rng.uniform(3.0, 12.0), 2)}
    def get_dec_key(self, slave_sae, key_ID):
        return self.store.get(key_ID), {"latency_ms": round(self.rng.uniform(3.0, 12.0), 2)}

# ---------- QKD (+) PQC combiner ----------
def mix_keys(qkd_key, pqc_key):
    return hashlib.sha3_256(b"QH-mix_keys-v1" + qkd_key + pqc_key).digest()

# ---------- coherence witness (light CHSH estimate) ----------
def witness_chsh(rng, n=50_000):
    a = [0.0, math.pi/4]; b = [math.pi/8, 3*math.pi/8]; signs = [+1, -1, +1, +1]
    settings = [(a[0], b[0]), (a[0], b[1]), (a[1], b[0]), (a[1], b[1])]
    def E(av, bv):
        p = math.cos(av-bv)**2
        return sum(1 if rng.random() < p else -1 for _ in range(n)) / n
    return round(sum(s*E(av, bv) for s, (av, bv) in zip(signs, settings)), 4)

# ---------- PQTG signature (stand-in; PROD = Falcon-1024) ----------
def pqtg_sign(sk, msg):
    return hmac.new(sk, msg.encode(), hashlib.sha3_256).hexdigest()

# ---------- one E1 run ----------
def e1_run(scenario, kms, rng, height, witness_ok=True):
    master_sae, slave_sae = "pqtg-master-alice", "pqtg-slave-bob"
    log = {"scenario": scenario, "height": height, "timestamp": BASE_TS,
           "master_sae": master_sae, "slave_sae": slave_sae,
           "n_validators": N_VALIDATORS, "quorum": QUORUM}

    if witness_ok:
        key_ID, key_m, meta_m = kms.get_enc_key(master_sae)
        key_s, meta_s = kms.get_dec_key(slave_sae, key_ID)
        agree = (key_m == key_s)                         # both ends hold same key [E3]
        pqc_key = bytes(rng.getrandbits(8) for _ in range(32))
        mixed = mix_keys(key_m, pqc_key)
        S = witness_chsh(rng)
        log.update({
            "etsi014_key_ID": key_ID,
            "endpoint_key_agreement": agree,
            "qkd_key_digest": h(key_m)[:16],
            "pqc_key_digest": h(pqc_key)[:16],
            "mixed_key_digest": h(mixed)[:16],
            "witness_chsh_S": S,
            "witness_verdict": "PASS" if S > 2.03 else "REJECT",
            "kms_latency_ms": {"master": meta_m["latency_ms"], "slave": meta_s["latency_ms"]},
        })
    else:
        log.update({
            "etsi014_key_ID": None, "endpoint_key_agreement": None,
            "witness_chsh_S": None, "witness_verdict": "UNAVAILABLE (link outage)",
        })

    att_core = json.dumps({k: log[k] for k in sorted(log)}, separators=(",", ":"))
    log["pqtg_attestation_sig"] = pqtg_sign(b"pqtg-demo-signing-key", att_core)[:32] + "..(Falcon-1024 prod)"

    votes = [hmac.new(f"validator-{i}-key".encode(), att_core.encode(), hashlib.sha3_256).hexdigest()[:12]
             for i in range(N_VALIDATORS)]                 # finality INDEPENDENT of witness
    log["validator_votes"] = len(votes)
    log["finalized"] = len(votes) >= QUORUM
    log["tx_hash"] = h("tx", att_core)
    log["finalized_height"] = height if log["finalized"] else None
    return log

def main():
    rng = random.Random(SEED)
    kms = MockETSI014KMS(SEED)
    runs = [
        e1_run("A: healthy link (witness present)", kms, rng, BASE_HEIGHT, witness_ok=True),
        e1_run("B: QKD/witness OUTAGE (sidecar test)", kms, rng, BASE_HEIGHT+1, witness_ok=False),
    ]

    print(f"PoHC E1 recorded-run   seed={SEED}   N_validators={N_VALIDATORS}   quorum={QUORUM}")
    print("=" * 76)
    for r in runs:
        print(f"[{r['scenario']}]")
        print(f"  ETSI-014 key_ID        : {r['etsi014_key_ID']}")
        print(f"  endpoint key agreement : {r['endpoint_key_agreement']}")
        print(f"  witness CHSH S         : {r['witness_chsh_S']}   -> {r['witness_verdict']}")
        if r.get('mixed_key_digest'):
            print(f"  mixed(QKD(+)PQC) digest: {r['mixed_key_digest']}")
        print(f"  PQTG attestation sig   : {r['pqtg_attestation_sig']}")
        print(f"  validator votes        : {r['validator_votes']}/{r['n_validators']}  (need {r['quorum']})")
        print(f"  FINALIZED              : {r['finalized']}   height={r['finalized_height']}")
        print(f"  tx_hash                : {r['tx_hash']}")
        print("-" * 76)

    with open("pohc-e1-evidence-2026-08-12.json", "w") as f:
        json.dump({"seed": SEED, "runs": runs}, f, indent=2)
    print("evidence pack written -> pohc-e1-evidence-2026-08-12.json")
    print("\nKEY POINT: scenario B has NO key and NO witness, yet FINALIZED = True.")
    print("The coherence witness is a monitoring SIDECAR; L3 finality does not depend on it. [E5]")

if __name__ == "__main__":
    main()
