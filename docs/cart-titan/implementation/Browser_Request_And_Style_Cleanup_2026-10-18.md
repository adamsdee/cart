# Browser request and obsolete-style cleanup

The staff JSON/download clients and provider/pickup clients repeated cookie and CSRF header handling. They now share a small `sessionRequest` function. Each surface retains its existing API base, response parsing, error presentation, session-expiry behavior and permissions. No request retries, new access controls or endpoints are added.

Removed 28 selectors for the unused `dub-shell`, `dub-sidebar` and `dub-sidebar-*` layout classes, including responsive variants. No current application source references these classes. Shared selector groups retain their active selectors. The CSS cleanup removes 157 lines; compiled CSS falls from 126.99 kB to 125.05 kB in this build.

## Blast radius and validation

This affects browser request construction and styles on internal staff, provider and pickup surfaces. Woo checkout, Cart business rules, Ymir and Odoo are unchanged. No stock, price, payment, booking or customer-notification action is performed by the cleanup.

Four new tests exercise staff JSON and PDF mutations, CSRF protection, expired sessions, no automatic retry, and provider/pickup login from each surface's own origin. Together with the category-count regression below, all 94 frontend tests and the production build pass. Existing tests are unchanged. The full API/Redis/PostgreSQL and Woo gates passed before release, as recorded below.

Built the baseline and candidate and compared six screenshots using identical API fixtures: staff settings, provider workspace and pickup desk, each on desktop and mobile. Every before/after PNG is byte-identical and all six renders have no browser errors. These are controlled visual comparisons; deployed settings are also checked through the authenticated read-only browser verification workflow.

Visual review of the subsequently released interstate screen caught a category-count error: its table showed the correct 20 rates, but the navigation badge counted all 29 pricing records. The browser batch now shares the category-filtered rows between the table and badge, before search filtering. This deliberately changes that badge; the six byte-identical comparisons above apply to the earlier request/style-only candidate. A new test reproduces the previous wrong count and verifies both pricing categories and search behavior. No charge, price-save operation or API response changes. Existing tests stay unchanged; rerun full CI and staging for this revised candidate.

## Recovery

Revert through the normal release pipeline. There are no schema or data changes in this batch. Preserve the latest staff-access and pricing releases when constructing a rollback.

Release evidence: revised PR #13, `b37792174689824c657453ad5c24b41921f9a196`. All 394 API tests, 94 frontend tests/build and Woo scripts passed. Staging `39169763375`, authenticated browser verification `39171296195`, and production `39171394117` passed. The final staging table and badge both showed 20 interstate rates, with zero mutating requests and browser errors.
