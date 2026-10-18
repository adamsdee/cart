# IAM-01: Cart: owner delegates access administration

Type: AFK

#### What to build

Owner can appoint tech staff without giving them operational powers.

User story covered: Owner can appoint tech staff without giving them operational powers.

#### Acceptance criteria

- [ ] Add a separate access-management capability and owner-only grant/revoke controls to the Users screen, with protected identity binding.
- [ ] An access manager can open the directory; an ordinary user, including Head Ops without an explicit grant, cannot administer users.
- [ ] Head Ops no longer inherits protected authority through a grant-all-permissions rule. Preserve agreed operational powers and explicitly review migration of existing admins.
- [ ] Block indirect changes to owner or management authority through legacy admin permissions, profile/identity edits, deactivation, deletion, bootstrap and arbitrary API fields.
- [ ] Revoked management authority stops working on the next protected request; record grants/revocations in audit history.

#### Blocked by

None — can start immediately after breakdown approval.

Status: approved for implementation; release evidence is tracked in the staff-access implementation record.
