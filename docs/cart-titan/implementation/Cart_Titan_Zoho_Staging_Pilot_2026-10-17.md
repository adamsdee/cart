# Cart Zoho staging pilot

Scope: `admin@buybetter.ng` only, at `https://orders-staging.buybetter.ng`.
No production rollout or second user is included. Existing Cart roles remain authoritative.

## Zoho Directory setup

Use Directory → App Management → Applications → Add Application → Create Custom App.
Name: **Cart Staging**. Sign-in type: **OIDC**. Application type: **Web**.

| Field | Value |
|---|---|
| Sign-in URL | `https://orders-staging.buybetter.ng/api/auth/zoho/login` |
| Callback URL | `https://orders-staging.buybetter.ng/api/auth/zoho/callback` |
| Sign-out URL | `https://orders-staging.buybetter.ng/api/auth/zoho/logout` |

Assign only `admin@buybetter.ng`. Enable MFA for that Zoho account and verify it in the real login trial.
The Sign-out URL asks for confirmation before ending the Cart session. It is not a back-channel logout receiver.

Copy the app's actual **Discovery endpoint**, Client ID and Client Secret from Zoho's Single Sign-on page.
Do not substitute a general Zoho Accounts issuer for the Directory app's issuer. Confirm discovery matches
that app's Authorization, Token and UserInfo endpoints and contains a JWKS URL. Never send a secret in chat,
a PR, a tracked file or a screenshot. Use a private local credential file or GitHub's secret UI.

Primary setup reference: https://help.zoho.com/portal/en/kb/directory/admin-guide/applications/add-applications/articles/adding-a-custom-oidc-app

## Normal deployment configuration

In the GitHub environment **cart-titan-staging**:

- Secrets: `CART_TITAN_ZOHO_CLIENT_ID`, `CART_TITAN_ZOHO_CLIENT_SECRET`.
- Variables: `CART_TITAN_ZOHO_SERVER_METADATA_URL` (actual Directory discovery URL), `CART_TITAN_ZOHO_ENABLED=true`.

Leave enabled unset/false until the app assignment, discovery, credentials and MFA are ready.
The normal staging workflow merges these settings into staging backend.env before restarting the release.
Its configuration helper fixes the callback, app URL and pilot allowlist to staging and the one approved user.
Missing credentials fail the deployment configuration step. Values travel over SSH stdin, never shell arguments.
No direct production environment edits are needed.

## Authentication behavior

Authlib handles OIDC authorization-code exchange, PKCE S256, state, nonce, signature, issuer, audience and expiry.
A signed, HttpOnly, SameSite=Lax cookie holds only a ten-minute handshake. Provider access and refresh tokens are
not persisted. Verified email must match the allowlist and an existing active Cart account. The first successful
sign-in links the stable issuer and subject; a later token cannot replace that identity just by matching email.
Where email is supplied through UserInfo, its subject must match the validated ID token.

New browser logins receive opaque sessions with only token/CSRF hashes stored in the database. Defaults are
12-hour maximum lifetime and 60-minute idle timeout. Logout revokes the session. A password change, inactive
Cart account, expired session or removal from the pilot rejects the session. Roles are loaded from Cart on
requests. The pilot cannot use local password login or old stateless tokens. Once linked, disabling Zoho does
not silently reopen password authentication for that account.

Other staff retain password login during this pilot. Their pre-release stateless tokens remain compatible until
expiry; those legacy tokens cannot be individually revoked by logout. This pilot does not claim to remove every
finding in the wider auth review. Zoho account disablement does not instantly revoke an already-issued Cart
session: revoke Cart sessions/deactivate Cart as part of offboarding. SCIM, back-channel logout and Zoho-wide
sign-out are outside this pilot. MFA is a Zoho policy, not something the presence of an OIDC token alone proves.

## Verification and release gates

The existing staging pipeline runs the full API suite, PostgreSQL concurrency/migration tests, frontend tests
and TypeScript/build checks before deployment. New tests exercise real Authlib verification using mock HTTP,
signed test tokens and JWKS: successful existing-account login, invalid signature/issuer/audience/expiry/nonce,
state binding, expired handshake, unverified email, wrong account, stable identity binding, password/token bypass,
logout replay, CSRF binding and session expiry/account changes. Migration tests preserve an old account and role
assignment on SQLite and PostgreSQL. No emails, customer orders or provider bookings are created by these tests.

Postdeployment checks confirm auth configuration, reject missing/malformed credentials and validate authenticated
API access alongside existing queue/pricing guards. The trusted host-side healthcheck creates a `deployment_probe`
session with a maximum 15-minute lifetime, then revokes it on exit, including guard failure. No HTTP route can issue
that session type. This is an operational probe, **not proof of a successful Zoho login or MFA challenge**.

Before declaring the pilot complete, verify in a real browser:

1. Zoho sign-in prompts as configured, including MFA, and returns the existing admin account and roles.
2. A different/unassigned Zoho account cannot enter Cart.
3. Cart sign-out invalidates that session and the Sign-out URL confirmation works.
4. Local password login for the pilot is blocked; other staff login remains usable.

## Rollback and support

Disabling the environment variable hides Zoho sign-in and invalidates pilot Zoho sessions on the next request.
It deliberately does not unlink the identity or re-enable the pilot's password. Other active nonpilot admins can
continue operating. A deliberate recovery to password auth requires trusted administrator action to revoke all
sessions and clear that user's linked identity after disabling the pilot. Keep the additive migration in place
when rolling application code back; do not drop session/identity data as a routine rollback.

Status at preparation: real Zoho credentials, discovery URL, tenant MFA settings and browser sign-in are pending.
