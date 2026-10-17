# x402-replay-lab

A 402 payment lab where the same signed payment is replayed against two
different gates.

The first gate verifies the signature and the amount. The second one also binds
the payment to the resource, checks expiry, and consumes the nonce. The diff
between them is about forty lines, and it is the difference between a payment
and a donation.

```
$ x402-lab demo

=== legacy gate ===
scenario                     status  code
honest payment                  200  ok
replay the same header          200  ok
pay with an expired quote       200  ok
cheap quote on /api/expensive   200  ok
retry with idempotency key      200  cached

=== bound gate ===
scenario                     status  code
honest payment                  200  ok
replay the same header          409  payment.replayed
pay with an expired quote       402  challenge.expired
cheap quote on /api/expensive   402  resource.mismatch
retry with idempotency key      200  cached
```

## What this is

[x402](https://github.com/coinbase/x402) turns an HTTP 402 response into a
payment request. The server says what it wants, the client signs a payment
payload, and the server settles it. That is a clean design, and it moves the
hard part into verification.

This repo is a local, offline model of that handshake. It uses HMAC-SHA256 over
canonical JSON instead of EIP-712 and EIP-3009, because I wanted to study the
verification order without running a chain. The order is the same.

It is project 2 of a five-part ladder that ends in a mandate firewall:

1. **agent-wallet-101**: a wallet with static limits.
2. **x402-replay-lab** (this repo): why a signed payment needs a nonce, an
   expiry, and a resource binding.
3. **mandate-spec**: a typed language for what an agent is allowed to do.
4. **authority-closure**: enumerate what a payment object actually authorizes.
5. **mandate-firewall**: the pre-signature gate that ties it together.

## The three failures

I reproduced the ones that fit in a weekend, from the x402 free-riding paper
([arXiv:2605.30998](https://arxiv.org/abs/2605.30998)) and the five-attack
analysis ([arXiv:2605.11781](https://arxiv.org/abs/2605.11781)).

| Failure | What the server checks | What it misses |
|---|---|---|
| Replay | signature, amount | the nonce was already spent |
| Free ride | signature, amount, payee | the payment was quoted for another resource |
| Late settlement | signature, amount | the quote expired hours ago |

The legacy gate is not strawman code. It verifies everything it knows how to
verify. It just never learned that a payment is a tuple of (nonce, resource,
amount, payee, deadline), not a pair of (amount, payee).

There is a fourth failure that is not an attack: a network retry. If the
response is lost after the server settles, the client sends the same header
again. Under the bound gate that looks exactly like a replay, so the client
cannot tell "already paid" from "someone is replaying me". The fix is an
idempotency key, which returns the first result instead of settling again.

## Try it

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"

x402-lab demo
x402-lab serve --mode bound --port 8402
```

Then, in another shell:

```bash
curl -i http://127.0.0.1:8402/api/cheap
```

You get a 402 with an `accepts` array. The demo client knows how to answer it;
`curl` alone does not, which is the correct amount of friction for a payment
protocol.

## Design

| File | What is in it |
|---|---|
| `challenge.py` | `Challenge`, `PaymentEnvelope`, quote creation |
| `signing.py` | canonical JSON, `LEGACY_FIELDS` vs `BOUND_FIELDS` |
| `gate.py` | `PaymentGate.settle`, the verification order |
| `server.py` | `http.server` app with `/api/cheap` and `/api/expensive` |
| `client.py` | quote, sign, retry, and keep the header for replay |
| `demo.py` | the two-mode comparison above |

The gate keeps issued challenges, consumed nonces, and idempotent results in
memory. That is fine for a lab and wrong for a server with more than one
process. A real deployment needs the nonce set in a database with a unique
constraint, because check-then-insert is a race.

## Tests

```bash
pytest
```

The suite covers replay, expiry, resource mismatch, amount tampering, unknown
nonces, wrong payee, underpayment, and the idempotent retry. The replay test
asserts that the legacy gate returns 200 twice. That assertion is the point of
the repo.

## What I took from it

- A signature proves who signed, not what the signature is for. The resource
  has to be inside the signed message, and the server has to compare it to the
  request it is serving.
- Nonces are state. Verifying a nonce means writing it down atomically, not
  reading a set and hoping no one else read it at the same time.
- Expiry is part of authorization. A payment that was valid yesterday is not
  valid today, even if every signature checks out.
- Idempotency is not replay protection. It is the thing that lets you turn
  replay protection on without breaking retries.

## License

MIT. See [LICENSE](LICENSE).
