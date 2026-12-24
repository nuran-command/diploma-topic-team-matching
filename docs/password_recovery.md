# Active account password recovery

This extends FR-01/NFR-01 using the existing administrator identity-check procedure. It supports active STUDENT, SUPERVISOR and DEPARTMENT_ADMIN accounts. Imported accounts awaiting initial activation continue to use the separate activation flow. Account deactivation clears outstanding recovery tokens and blocks issuance. [Account deactivation](../README.md#account-deactivation). SMTP and AITU SSO are not configured. A lost administrator account requires another authenticated administrator; the API supplies no unauthenticated administrator bootstrap or recovery bypass.

## API and delivery

| Request | Access and result |
|---|---|
| `POST /api/v1/admin/users/{user_id}/password-reset` with `{"identity_confirmed": true}` | Current department administrator; 200 with `user_id`, `reset_token`, `expires_at`. Verify the owner's identity and delivery channel first, then privately deliver the token. |
| `POST /api/v1/auth/reset-password` with `{"token": "<reset_token>", "password": "<new_password>"}` | Token holder, without a JWT; 204 after atomic replacement and token consumption. Log in normally afterwards. |

Both successful responses carry `Cache-Control: no-store`. Use HTTPS outside the localhost demonstration. Never place recovery tokens in URLs, logs, repository fixtures or shared screenshots. Issuance is an administrator attestation, not automated identity/mailbox verification. There is no public forgot-password email lookup or token-return endpoint. Automated delivery requires a separate configured mail integration.

Tokens contain 256 random bits and expire after 30 minutes. The database stores only their unique SHA-256 digest. Reissuing replaces the previous digest. Each target account has a persistent 60-second issuance cooldown, including immediately after token consumption; a rejected reissue preserves the current token and returns 429 with `Retry-After`. Issuance also has a limit of 20 requests per administrator in 60 seconds. Completion is limited to 30 requests per client address in 60 seconds. Unrecognized tokens cause no password hashing. [Authentication rate limits](../README.md#authentication-rate-limits).

Only the password and token are accepted for completion. Password rules match registration: 8–72 characters and at most 72 UTF-8 bytes, stored with salted bcrypt. Recovery cannot set a role, email or account identifier. Activation tokens cannot reset active accounts and reset tokens cannot activate imports. Profiles, programs, quotas, teams and applications remain untouched.

| Error | Meaning |
|---|---|
| 401 / 403 on issuance | Missing credentials / insufficient or revoked administrator rights. |
| 404 on issuance | Account does not exist; this lookup is administrator-only. |
| 409 on issuance | Imported account requires activation first, or the account has been deactivated. |
| 429 on issuance or completion | Issuance cooldown or request limit reached. Wait for the integer `Retry-After` seconds. |
| 400 on completion | One generic response for unknown, expired, replaced or consumed token. |
| 422 | Invalid identifier, password/token format, missing identity confirmation or unsupported fields. |
| 503 | Database failure; transaction is rolled back. |

## Transactions and JWT revocation

Issuance takes the existing role-management advisory lock, rechecks the administrator, then locks the target user row. Role edits use the same order and clear outstanding recovery digests/expiry on an actual role change; a same-role no-op preserves the token. Completion locks the matching user row, rechecks expiry/activation state, hashes the new password, clears recovery and activation token pairs and increments `auth_version` before committing. A database failure preserves the old password, token and version together.

New JWTs contain integer `ver`, compared against the account's current version on every authenticated request. Legacy JWTs without `ver` count as version zero and remain valid only until that account's first reset. A reset invalidates all earlier JWTs even if issuance and reset happen within the same second. Other accounts remain signed in. No login token is returned by recovery.

The user-row lock serializes redemption and reissuance: one token can be consumed once; an earlier reissue makes the old token invalid. If completion precedes a later authorized reissue after cooldown, the new token represents a distinct recovery request and remains usable. Concurrent login may have verified the old password before reset; any JWT it subsequently emits carries the old version and is rejected. A request already authorized before reset is not retroactively cancelled.

## Migration and verification

Migration `0009` adds nullable `password_reset_token_hash`, `password_reset_expires_at`, `password_reset_issued_at` and nonnegative integer `auth_version` with default zero. Digest/expiry must be paired; a live digest requires issuance time and later expiry. Consumed tokens clear digest/expiry while keeping the last issuance time for cooldown. Existing account identifiers, password hashes and roles are preserved.

Downgrade removes recovery state only when every version is zero. It refuses after any password reset has incremented the version, preventing an accidental return to authentication code that accepts revoked JWTs. Outstanding reset tokens on an otherwise permitted downgrade are discarded and must be reissued after upgrade.

`tests/test_password_reset.py` covers all roles, legacy/current JWTs, private-field filtering, cooldown/rotation, expiration, activation separation, validation, role changes, unrelated sessions, profile preservation, rollback and schema integrity. `tests/test_password_reset_concurrency.py` uses independent PostgreSQL connections for competing redemptions, reissue/consume ordering, role-change ordering, administrator revocation, concurrent cooldown and login/reset races. Actual results are recorded in the [verification matrix](verification_matrix.md).
