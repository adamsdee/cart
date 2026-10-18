# IAM-04: Cart: remove staff access and end sessions

Type: AFK

#### What to build

Access manager offboards ordinary staff from Cart and can verify they no longer have access.

User story covered: Access manager offboards ordinary staff from Cart and can verify they no longer have access.

#### Acceptance criteria

- [ ] Disable an ordinary staff account from Users and revoke its application sessions. Preserve order and audit attribution.
- [ ] Existing sessions, copied tokens and new Zoho login attempts cannot access the disabled account after commit.
- [ ] Only the owner can revoke protected management authority or deactivate an access manager; tech members cannot target the owner or themselves.
- [ ] Re-enabling an account requires an explicit audited action; it does not revive old sessions or add roles.
- [ ] Clearly state that this action affects Cart. Document the manual Zoho plus per-app offboarding steps; do not claim global logout.

#### Blocked by

IAM-03

Status: approved for implementation; release evidence is tracked in the staff-access implementation record.
