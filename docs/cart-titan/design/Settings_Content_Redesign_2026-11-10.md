# Settings content redesign — 10 November 2026

The owner approved the native [Settings designs](https://app.paper.design/file/01M6YFCA1QAYD19HEPG96MZCCT/p-7-0) and requested implementation through the normal release process. The existing application shell, route header, Settings layout and ten tab names/order remain. Changes are limited to the content rendered by those tabs and their forms.

## Reuse and minimum scope

Reuse existing queries, API endpoints, role checks, approval boundaries and histories. The shared JSON editor discarded typed changes; replace it with scoped labelled fields rather than adding a form framework or new backend contracts. New delivery-rule creation remains outside the existing edit-only API. No global styles, workflow executor, quote calculations, schema, access definitions or deployment guards change.

| Tab | Delivered content and controls |
|---|---|
| Pickup / locker prices | Clear charge directory, direct amount edit, saved history; zero collection charge remains valid |
| Interstate prices | Customer charge distinct from carrier cost, whole-naira edit, higher combined-charge explanation |
| Delivery partners | Draft identity/contact/services/coverage/fulfilment fields, readiness separate from approval, optional contract upload/remove and existing maker/checker actions |
| Coverage | Visibility/support/reference distinctions, mapping to an existing same-store/state area, JSON file/paste preview and existing reference import |
| Delivery rules | Guided amount/availability/note edit, existing priority, preserved area identity/effective dates and price history |
| Free delivery | Active/history directories, guided create/edit, explicit Off default, Lagos dates, original policy ID/untouched date precision, replacement warning |
| Fallbacks | Metadata-driven state/zone creation, scoped charge edits and fixed unresolved-area guard |
| Same-day policy | Numeric weekday controls, local cutoff and notes with existing timezone/identity retained |
| Users | Staff directory/pagination, Zoho identity creation, separate operational roles/access management, protected self/owner access and available history |
| Integrations | Guided connection records and review, recorded status distinguished from live health; no secret entry or runtime activation |

Forms retain entries on rejected requests, prevent duplicate pending saves and close after successful campaign/import responses. Save failures remain visible. Unsaved drawer/tab exits request discard confirmation; pending drawer actions block tab switching. Drawers use a portal and viewport-bounded scrolling so the route's existing animation cannot hide save controls; keyboard focus is contained and returned on close.

## Verification

- Full local frontend suite: **223 passing checks** (37 files); TypeScript/production build passed.
- Added fourteen behavioural checks for draft retention, pending/error handling, fallback guards, immutable rule fields, numeric weekdays, generated integration references, maker approval, read-only controls, geography validation and Lagos date precision, explicit optional-field clearing, modal mount isolation and inactive-partner preservation.
- Existing tests retain their payload/permission/identity assertions; selectors and valid creation inputs follow the intentionally changed interface.
- Chromium walkthrough exercises ten directories and ten forms using actual application code and intercepted API fixtures, plus failed provider-save recovery, staff access and a 390px campaign drawer. No live business writes.
- Source comparison separately confirms identical shell/global styles/API/release files, route-header markup, tab definitions and access map. Scoped styles and exact Paper JSX/style exports informed implementation.

Local browser/functional checks do not establish a deployment or universal absence of regression. Normal PR, API, Woo, build, staging and production checks must pass and deployed source/assets must be verified. The new November Free policy was not changed by this implementation. Production policy verification before redesign is recorded in the workspace audit; no real price, campaign, stock or staff save is needed to qualify the presentation.
