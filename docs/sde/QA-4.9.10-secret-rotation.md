<a id="topic-4-9-10"></a>
# 4.9.10 Secret rotation

Acme replaces a signing secret on one worker. That worker starts issuing new credentials while another verifier still knows only the old key. Legitimate requests fail. Keeping the old secret accepted forever avoids the outage but defeats retirement, especially if the old value was exposed.

This hypothetical rollout develops [4.9.10](README.md#topic-4-9-10). Secret rotation changes a credential's lifecycle across its producers, consumers, and recovery paths. Use [4.9.9](QA-4.9.9-token-expiry-and-revocation.md#topic-4-9-9) for withdrawal guarantees and [4.7.6](QA-4.7.6-schema-compatibility.md#topic-4-7-6) for mixed-version rollout reasoning.

## 4.9.10.1 Inventory who uses the secret before replacing it

A signing key has issuers and verifiers; an API credential has clients and a provider that accepts or revokes it; an encryption key also has stored ciphertext that may require long-term decryption. These lifetimes differ. Deleting an encryption key before re-encryption or supported archival recovery can destroy access to retained data. An old signing key might remain verification-only during a bounded validity horizon without allowing new issuance.

Locate web processes, background workers, scheduled jobs, warm serverless instances, local caches, and emergency rollback configurations. Version secret references and access policies without putting secret values into Git, logs, build artifacts, or operational tickets. A secret manager can distribute versions and audit access; the application still needs a tested reload/rollout contract.

## 4.9.10.2 Separate issuance cutover from verification overlap

For planned signing-key rotation, provision the new key to verifiers before issuing with it. Then change issuance to the new active ID while the previous ID remains verification-only for an explicitly bounded overlap. Finally retire the old key after the applicable credential/delivery and propagation horizon. Providers' overlapping credential capabilities differ; do not assume every external API permits two active secrets.

The fixture uses three named states: active permits issuance and verification, verify_only permits verification, and revoked permits neither. Its public key ID selects only a configured local record. An unknown ID fails; it cannot select an arbitrary URL, secret-manager path, algorithm, or file.

```python
key=ring.get(kid)
if key is None or key.state not in {'active','verify_only'}:
    return False
```

This partial branch precedes HMAC comparison. Metadata is not proof of validity: only the MAC under an accepted configured key authenticates the message. The demonstration fixes SHA-256 and binds its protocol context and key ID into the MAC input. It illustrates key lifecycle using standard HMAC; it is not a replacement for a provider's webhook SDK, JWT protocol, or production token format.

## 4.9.10.3 Observe retirement at every verifier

Initially old is active and new is verification-only. After cutover, new issues while both verify. After old becomes revoked, the updated verifier rejects the old message and accepts the new one. The test also retains a stale verifier snapshot: it still accepts old. This is expected evidence of incomplete propagation, not a defect that a central state change can magically repair.

Define the retirement deadline, maximum cache/reload delay, and failure policy for nodes that cannot refresh. Measure which key versions are used without logging key material or complete credentials. A rollback must not silently restore a compromised/revoked value. The signer refuses an inactive issuance key rather than falling back to “whatever old key still works.”

Emergency response can require immediate old-key refusal, invalidating still-legitimate old messages or tokens. That differs from a routine overlap rollout. Investigate exposure, revoke at the true authority, redistribute replacement credentials, and reconcile delayed operations under their retained business identities. Re-signing an old operation does not authorize repeating its business effect, as [4.9.8](QA-4.9.8-webhook-replay.md#topic-4-9-8) demonstrates.

## 4.9.10.4 Try rotating a client credential instead

**Exercise:** Every application instance reloads its API credential, but the provider still accepts the exposed old value. Is retirement complete? **Solution:** No. The provider is the authority for that credential's acceptance. Revoke/disable the old version there and test that it is refused, while keeping incident evidence and recovery procedures appropriately restricted.

**Variation:** A worker cannot load the new secret. **Worked solution:** Decide whether it must stop issuing/calling or may continue within a declared planned-overlap window. Do not add an unbounded fallback to a retired secret. Test startup failure, stale caches, reload failure, and rollback using synthetic credentials. For encryption, separately test that historical ciphertext remains decryptable under the approved archival/migration policy; signing tests do not establish that property.

## 4.9.10.5 Simulate overlap and verifier retirement

Save `rotation.py` and run `python rotation.py`. This example was executed with CPython 3.13.11. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=rotation.py
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import hmac
import re


@dataclass
class Key:
    secret: bytes
    state: str


def message_for(kid, body):
    return b'acme-demo-v1\0' + kid.encode('ascii') + b'\0' + body


def sign(ring, active, body):
    key=ring[active]
    if key.state!='active':
        raise ValueError('issuance key inactive; no fallback')
    return active,hmac.new(key.secret,message_for(active,body),hashlib.sha256).hexdigest()


def verify(ring, kid, body, signature):
    if (type(kid) is not str or re.fullmatch(r'[a-z][a-z0-9_-]{0,31}',kid) is None
            or type(signature) is not str or re.fullmatch('[0-9a-f]{64}',signature) is None):
        return False
    key=ring.get(kid)
    if key is None or key.state not in {'active','verify_only'}:
        return False
    expected=hmac.new(key.secret,message_for(kid,body),hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected,signature)


def main():
    # Synthetic HMAC keys only; no secret manager or provider is contacted.
    ring={'old':Key(b'old-fixture-'*4,'active'),'new':Key(b'new-fixture-'*4,'verify_only')}
    body=b'accepted job 7'
    old=sign(ring,'old',body)
    assert verify(ring,old[0],body,old[1])
    ring['old'].state='verify_only'; ring['new'].state='active'
    new=sign(ring,'new',body)
    assert verify(ring,new[0],body,new[1]) and verify(ring,old[0],body,old[1])
    stale=deepcopy(ring)
    ring['old'].state='revoked'
    assert not verify(ring,old[0],body,old[1])
    assert verify(ring,new[0],body,new[1])
    assert verify(stale,old[0],body,old[1])  # stale verifier demonstrates propagation risk
    assert not verify(ring,'unknown',body,new[1])
    assert not verify(ring,new[0],body+b'changed',new[1])
    assert not verify(ring,'old',body,new[1])
    try:
        sign(ring,'old',body)
    except ValueError:
        pass
    else:
        raise AssertionError('revoked-key fallback')
    print('PASS: overlap, issuance cutover, retirement, unknown-key refusal, stale-verifier risk')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: overlap, issuance cutover, retirement, unknown-key refusal, stale-verifier risk`. Only the standard library is needed. Keys are synthetic fixture bytes. Real secret-manager access controls, provider revocation, cache propagation times, JWT verification, encryption migration, and fleet rollout remain unverified.

Rotation is complete when the intended participants use the new authority and the old authority is actually withdrawn. A new value in one configuration file is only the beginning of that transition.

## Sources

- [OWASP: Secrets Management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html) — secret lifecycle, distribution, rotation, revocation, and auditing.
- [Python 3.13: hmac](https://docs.python.org/3.13/library/hmac.html) — standard HMAC construction and constant-time comparison interface used in the demonstration.
- [RFC 8725: JWT Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725.html) — trusted key/algorithm selection and verification boundaries; no JWT implementation is provided here.

Verified on: 2026-12-13
