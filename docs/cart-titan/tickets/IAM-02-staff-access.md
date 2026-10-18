# IAM-02: Cart: onboard approved staff through Zoho

Type: AFK

#### What to build

Access manager creates a staff account with predefined roles before first sign-in.

User story covered: Access manager creates a staff account with predefined roles before first sign-in.

#### Acceptance criteria

- [ ] Create an approved Zoho staff account from Users with predefined operational roles; no generated application password or password draft for that account.
- [ ] An access-only manager need not also hold an operational role. A normal staff account requires approved role assignment to use business functions.
- [ ] First login links verified Zoho issuer/subject to the prepared active account. Unapproved, unassigned, unverified or inactive identities cannot enter.
- [ ] Replace the one-email pilot restriction with explicit approved staff eligibility without opening access to the whole company domain.
- [ ] Any invitation content directs the person to Zoho sign-in and contains no password. Validate without sending real mail; log onboarding and preserve existing account/data ownership.

#### Blocked by

IAM-01

Status: approved for implementation; release evidence is tracked in the staff-access implementation record.
