# The handshake, and where it breaks

## Message flow

```
client                                   server
  |                                        |
  |  GET /api/expensive                    |
  |--------------------------------------->|
  |                                        |
  |  402 { accepts: [challenge] }          |
  |<---------------------------------------|
  |                                        |
  |  GET /api/expensive                    |
  |  X-PAYMENT: base64(envelope)           |
  |--------------------------------------->|
  |                                        |  verify signature
  |                                        |  look up nonce
  |                                        |  check payee
  |                                        |  check amount
  |                                        |  check expiry
  |                                        |  compare resource
  |                                        |  consume nonce
  |  200 { ok: true }                      |
  |<---------------------------------------|
```

The challenge is a quote, not a token. It carries the nonce, the resource, the
payee, the amount, the asset, the network, and the deadline. The client signs a
payload that repeats those fields. The server verifies the signature, then
checks the payload against the quote it issued.

## The verification order matters

The gate checks in this order:

1. **Signature.** Cheap, stateless, and rejects random garbage before any
   storage lookup.
2. **Nonce exists.** The nonce has to be one this gate issued. Otherwise a
   client can invent a nonce and sign it with its own key.
3. **Payee matches the quote.** A payment to someone else is not a payment.
4. **Amount covers the quote.** Underpayment is a partial payment, which is a
   different product.
5. **Expiry.** Bound mode only.
6. **Resource matches the request.** Bound mode only.
7. **Nonce is unused, then consume it.** Bound mode only.

Steps 5 and 6 are the ones people skip because the signature already covers
the fields. Covering a field and checking it are different operations. The
free-riding attack lives in that gap: the signature is valid, the amount is
correct, and the resource was never compared.

Step 7 is the one that has to be atomic. `if nonce not in consumed: consumed.add(nonce)`
is two operations. Two workers can both pass the check. A real gate needs
`INSERT ... ON CONFLICT DO NOTHING` and a row count, or a conditional write.

## Failure table

| Code | Status | Meaning | Retryable |
|---|---|---|---|
| `signature.invalid` | 402 | payload changed after signing | no |
| `challenge.unknown` | 402 | nonce was not issued here | no |
| `payee.mismatch` | 402 | signed for a different payee | no |
| `amount.short` | 402 | less than the quoted price | no |
| `amount.invalid` | 402 | amount is not an integer | no |
| `challenge.expired` | 402 | deadline passed | no, request a new quote |
| `resource.mismatch` | 402 | paid for another resource | no |
| `payment.replayed` | 409 | nonce already settled | only with an idempotency key |
| `payment_malformed` | 400 | header is not base64 JSON | no |

The 409 for replay is deliberate. A replay is a conflict with recorded state,
not a malformed payment. It also makes the failure easy to spot in logs.

## What the lab does not model

- **Real signatures.** EIP-712 typed data and EIP-3009
  `transferWithAuthorization` are the production path. The field layout differs;
  the verification questions do not.
- **Settlement.** No chain, no facilitator, no gas. The gate marks the nonce
  consumed and returns 200.
- **Multi-process state.** The nonce set is a Python `set` in one process.
- **Facilitator trust.** In x402 the facilitator verifies and broadcasts. A
  malicious facilitator can censor or reorder. That is out of scope here and
  very much in scope for the capstone.

## References

- x402 free-riding, arXiv:2605.30998
- Five attacks on x402, arXiv:2605.11781
- x402 specification, https://github.com/coinbase/x402
