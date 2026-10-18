# IAM-03: Cart: change staff roles without self-escalation

Type: AFK

#### What to build

Another access manager or the owner changes a staff member’s operational permissions.

User story covered: Another access manager or the owner changes a staff member’s operational permissions.

#### Acceptance criteria

- [ ] Users screen allows selecting existing operational roles for another account and explains each role’s permissions.
- [ ] Access managers cannot change their own assignments or protected management authority; server rejects the same operations through direct API calls.
- [ ] No user-created role definitions or permission editing. Remove all implicit management authority from ordinary assignable roles.
- [ ] Updated permissions apply on the next protected request, including open sessions, and the UI refreshes to match.
- [ ] Record readable old/new role lists and actor in audit history; concurrent changes must not silently overwrite a newer decision.

#### Blocked by

IAM-02

Status: approved for implementation; release evidence is tracked in the staff-access implementation record.
