# Cart staff access release — 2026-10-18

## Authorisation and scope

User approved per-app Users screens, owner-only grants of management authority, tech coverage across apps, no self-assignment, predefined operational roles, and audited access changes. User authorised normal staging then production batches; no hotfixes. User confirmed the exact initial tech roster: bunmi@buybetter.ng, fure@buybetter.ng and temi@buybetter.ng.

This batch implements IAM-01 through IAM-04 in Cart. Other apps are separate batches. Zoho production sign-in needs a separate provider registration; do not reuse the staging client or claim the provider configuration exists.

## Changes and reasons

- Separate owner/access-manager flags from operational roles. Head Ops retains existing business powers but cannot administer staff without an explicit grant.
- Add approved Zoho staff accounts without usable local passwords; preserve the legacy onboarding API for environments/users not yet migrated, under the new management gate.
- Add versioned role/status/management updates, server-side self/protected-account checks, readable audit history and session revocation. Old stateless tokens are rejected after an account enters managed lifecycle so re-enabling cannot revive them.
- Skip deployment bootstrap changes for accounts already managed through Users, preventing accidental reactivation or restoration of removed roles.
- Add an idempotent release step binding the existing approved admin@buybetter.ng account as owner. It refuses a different existing owner. A separately audited one-time grant seeds the three explicitly confirmed tech accounts as access managers with no added business roles. Later deployments never restore a revoked grant. Existing account sign-in methods are preserved; newly prepared accounts require Zoho application assignment.
- Replace the old password-generation Users UI with Zoho staff preparation, role management, pagination and access history. No invitations are sent by this UI.
- Expand postdeployment checks to verify explicit owner binding, protected directory, role catalog and readable audit endpoint. Existing operational checks remain intact.

## Test-change accounting

Only one pre-existing test file is modified: test_settings_workspace.py, _seed_admins fixture. The user explicitly approved giving ops1@buybetter.ng an access-manager grant. All original assertions remain intact. New test files cover denial of ungranted Head Ops, delegation, no self-assignment, stale edits, forged fields, offboarding and bootstrap preservation, migration preservation, owner binding and approved Zoho login. New frontend tests cover permissions, form payloads, protected controls and readable history.

## Release evidence

Staging run 39158281037 passed on 728da7e: 359 API tests, 85 frontend tests, build and postdeployment checks. Production run 39158985264 passed both test suites, then was cancelled before deployment after detecting the newer production integration-copy release ceed5f4. That release is merged here unchanged, including its new regression file; the only conflict was adjacent Users/integrations explanatory text. The combined commit must pass staging again before production. Local frontend baseline with new tests: 85 passed; TypeScript/build passed. First full API run passed; subsequent focused migration/OIDC tests also passed with PostgreSQL deferred to the normal CI service. Final release counts and SHAs will be appended after deployment.

## Operational limits

Each app remains authoritative for its roles. Disabling Zoho alone does not revoke open app sessions. Offboarding must include each app. Existing staff can explicitly be moved to Zoho from Users; this immediately blocks their password sessions and cannot silently fall back to passwords. New staff must also be assigned to the relevant Zoho Directory application. Prepared accounts cannot use Zoho before the environment has a configured provider. This batch does not edit other apps or establish production Zoho credentials.

## Final deployment evidence

The combined release passed staging run 39159506633 at 8bc9279c94ebb8ab88d85a7cf0b095e12a224eda. PR 7 merged it into main, and normal production run 39160340834 passed at db3970b74c191d67b3f5117592517198f554e8c6: 359 API tests, 87 frontend tests, production build and all deployed checks. Public /api/build-info returned that exact production SHA. Owner and initial roster bootstrap, protected directory, role catalog and audit probes passed. Production Zoho remains disabled pending its separate registration; the staging pilot remains the only actual provider login verified by the owner.

- Production: https://github.com/adminbuybetter/cart-titan/actions/runs/39160340834
- Staging: https://github.com/adminbuybetter/cart-titan/actions/runs/39159506633
