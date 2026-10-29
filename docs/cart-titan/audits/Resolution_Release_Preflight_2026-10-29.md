# Resolution release preflight — 29 October 2026

Status: full resolution release remains incomplete and is **not deployed live**.
The focused Odoo staging reconnection prerequisite was merged through
[Ymir PR #208](https://github.com/Buybetterltd/ymir/pull/208); its staging
[deployment run](https://github.com/Buybetterltd/ymir/actions/runs/40884985888)
completed successfully. All eight backend containers, including a separately
refreshed stock-history collector, now authenticate to the restored neutralized
Odoo build; public health/readiness checks passed. Backend/native checkpoints
were committed and pushed on feature branches, not merged for a Cart deployment.

## Authorised scope and confirmed decisions

The user requested staging integration and live deployment, then explicitly chose
to complete the full refund/swap workflow before live. Earlier local-only notes
describe the historical boundary; this request authorises the release after the
full workflow and verification are complete. It does not authorise initiating
actual customer transfers during tests.

- Finance chooses the actual native Odoo business journal for each manual refund
  or additional customer payment. A sender/provider label is not that account.
- Where Odoo says delivery is done but Cart has not handed goods to the customer,
  Warehouse must confirm goods physically present before they return to sellable
  stock. Reported missing goods remain unavailable until an authorised count.

## Simplicity and reuse review

Kaizen and Karpathy Guidelines were read and applied. Reuse Cart decisions,
effects, Finance access and receipts; native company/currency/payment-method
definitions; existing Odoo reversal, payment, reservation and recount operations;
and existing storefront connections and publication guards. Add only missing
native corrections, their explicit physical evidence and the chosen journal.
Preserve posted/done records, payment identities, source-replay protections and
existing protected tests. No new stock/accounting ledger, bank-transfer connector,
historical outcome guesses or unrelated refactoring.

Success requires actual native cash/accounting/order/stock acknowledgements for
refunds, cancellation and cheaper/equal/dearer/mixed swaps, including posted cases;
retries cannot duplicate transfers or stock changes. Connected staging journeys
and regression checks precede live. Contract or simulator tests alone cannot
establish release readiness. Functional tests and reuse/visual checks are reported
separately. Keep order-workflow, finance/native and layout PRs atomic.

## Preserved source and release candidates

Original dirty worktrees remain untouched:

- Cart: `.deploy-worktrees/cart-titan-shopify-parity-20261024`.
- Earlier Ymir bridge: `.deploy-worktrees/shopify-woo-parity-20261024`.
- Newer Ymir native adapters: `.deploy-worktrees/cart-native-resolution-20261025`.

New isolated candidates include the newer adapters and current main:

- Cart: `.deploy-worktrees/cart-resolution-release-20261029`,
  `codex/cart-resolution-release-20261029`, base `0ce4601`.
- Ymir: `.deploy-worktrees/ymir-cart-resolution-release-20261029`,
  `codex/ymir-cart-resolution-release-20261029`, refreshed base `648cc0e7` (includes staging reconnection).

Both tracked patches applied cleanly with a three-way application. Task source,
tests and documentation were copied; environments/build outputs were excluded.
Native addon commits `01cb1efd` (reservations) and `29e33372` (Finance/physical
evidence) are saved on the Ymir feature branch. Ymir adapter checkpoint `07cb004b` and Cart API checkpoint `08c0555` plus Woo
plugin checkpoint `7315fe3` are also pushed on their respective feature branches.
The frontend candidate and inherited visual prototype remain local. Separate staging PRs require deliberate file/hunk review;
visual prototype changes must be separated before any release.

## Branch history versus running releases

After fetching origin:

| Repository | Branch comparison | Meaning |
| --- | --- | --- |
| Cart | staging-only 0; main-only 107 | The staging branch is stale, not a current environment manifest. |
| Cart local feature | feature-only 0; main-only 7 | Seven main commits were preserved in the new candidate. |
| Ymir | devlop-only 24; main-only 135 | Do not overwrite or blindly merge devlop; inspect unique commits and equivalent changes first. |

Cart's latest successful [production run](https://github.com/Buybetterltd/cart-titan/actions/runs/40684151288)
used `0ce4601`; [staging](https://github.com/Buybetterltd/cart-titan/actions/runs/40682467227)
used its provider-filter source commit `bad2263`. Their complete Git trees were compared and are identical
(`08671497fa7faabcb67644fca82628ec4ea51d6a`). Different merge hashes do not
establish code drift. The separate live Cart host was subsequently inspected read-only through staging.
Its API image is `prod-0ce46012136b57bdaa868658c48c8824fe80dd5e` and web image
has that same release tag. All 159 API/migration Python source files match the
main baseline and the running staging container exactly. Both databases are at
migration `20261024_0039`. Image digests differ between environments as expected
for their separate builds; no frontend-bundle, data or configuration equivalence
is inferred. See `cart-staging-production-comparison.json` and
`cart-production-baseline-comparison.json` in the evidence directory.
Historical Ymir backend production/staging runs both used
`b330618cf19753fb2c96dfb4438943c7fa8649fe`:
[production](https://github.com/Buybetterltd/ymir/actions/runs/40660332063),
[staging](https://github.com/Buybetterltd/ymir/actions/runs/40656001379).
Those workflow records are historical evidence. The actual read-only runtime
inventory found both Ymir environments at source tag `836ec550`; selected source
hashes matched, while image digests differed. Staging's actual Odoo target was the
retired build `40127016`, which resolved to `0.0.0.0` and refused connections.

Actual public Cart `/api/build-info` checks, repeated with a cache-busting query:

- Staging reports `bad22634ed0f642337507375733d484d10877c4b` and an October 28 build.
- Live reports `git_sha=unknown` and `build_timestamp_utc=unknown`. Both `/health`
  endpoints report healthy. The metadata gap was bypassed for diagnosis using
  actual image identities and complete API source hashes; metadata itself was
  not changed.
- Direct SSH from this workstation to `10.20.0.2`/`.3` timed out; the runner-only
  `~/.ssh/ymir_internal` key is absent locally. Use the existing hosted runner
  inventory path rather than inventing runtime identity from branch names.
  Later, existing workstation credentials authenticated to the staging public
  host and the live Cart host through a jump connection, enabling exact read-only
  runtime comparisons. No private key was copied or exposed.

## Release sequence

1. Verify current containers/images, migrations, connections and flags in each
   environment. Establish current live as the baseline and review staging-only
   Ymir changes separately.
2. Complete native financial/posted corrections and Warehouse confirmation. Old
   evidence retains its history; no journal or physical outcome is backfilled by
   assumption. Keep unsupported execution paused until proved.
3. Prepare focused dependent PRs against the reconciled baseline. Update Cart's
   staging branch without discarding any unique work; preserve intentional
   environment configuration differences and isolated databases.
4. Test the combined release on staging with its real connected services and
   isolated fixtures. Prove concurrency, retries, refunds, payments, cancellation,
   native corrections and existing checkout/printing/fulfilment behaviour.
5. Back up each live database, record rollback image digests, and promote the
   tested code/images through existing deployment mechanisms. Verify migrations,
   all workers, build identity and scoped regressions. A source rollback must
   preserve financial/decision evidence and must never reverse cash automatically.

## Work in this session

- Added native journal discovery scoped to the exact order/company/currency and
  manual payment direction, with no native writes or invented accounts.
- Added Finance-only selection/validation and nullable receipt account provenance
  through additive migration `20261029_0044`. Historical receipts remain unassigned.
- Added conditional journal selection to the existing Finance form for native
  cases, preserving the simulator's existing form contract.
- Started a private native missing-item credit operation using Odoo reversals.
  It preserves original invoice and sale invoicing history and suppresses a
  fictitious stock-value return. It is not yet part of complete execution.

## Verification completed and exact limits

| Check | Actual result | Scope |
| --- | --- | --- |
| Cart backend | 679 passed, 1 intentional SQLite-only skip; PostgreSQL variant passed | Full candidate suite with isolated PostgreSQL and Redis. |
| Cart frontend | 158 passed across 29 files; build passed | Candidate UI unit/regression suite. |
| Ymir resolution and existing callers | 148 passed | Cart adapters plus existing checkout holds and Shopify order recovery/completion/stock workflows. |
| Existing Ymir ingestion/Odoo callers | 147 passed | Existing processing and Odoo-client suites, on a fresh isolated database with the repository CI webhook secrets. |
| Native Odoo addons | 33 passed, zero failures/errors | Real isolated Odoo 19 transactions, existing reservation/recount tests plus Finance credits/transfers and physical returns. |
| Journal browser inspection | Passed desktop/mobile, no overflow or page errors | Explicit journal selection including historical receipt; request intercepted, source case unchanged. |
| Warehouse browser inspection | Passed desktop/mobile, no overflow or page errors | Explicit quantities, missing-goods cap and execution gate; request intercepted, source case unchanged. |
| Reconnection migration | 23 focused checks and 49 stock-history/migration regressions passed | Original protected tests unchanged; main self-hosted CI also passed. |

Evidence files are under `/Users/kamsi/Downloads/odoo1/outputs/cart_resolution_release_20261029/`:
`cart-backend-full.xml`, `cart-web-full.xml`, `ymir-resolution-regression.xml`,
`ymir-existing-callers.xml`, `odoo-native-regression.log`, `journal-browser-proof.json`,
`warehouse-browser-proof.json`, and `staging-reconnect-regression.xml`.
Browser screenshots were visually inspected. These UI checks use synthetic
responses and intercepted writes; they are not connected storefront proof.

Reuse/consistency was checked separately: the journal form uses the existing
Finance receipt component and shared drawer styles; Warehouse uses existing
`stock_resolution.recover` permissions and execution effects. Native stock
returns use Odoo's own return wizard, preserve the original done moves and return
only confirmed goods to their original serving pool. Native missing-item credits
use invoice reversal and preserve tax/discount and original invoicing history;
missing goods never produce a stock-value return. Those operations are private
building blocks and are not yet a complete execution coordinator.

The expanded existing-caller run initially lacked the Odoo test webhook secret,
then encountered fixed fixture identities in a reused test database. It passed
unchanged after using the repository CI secret values and a fresh isolated database.
No production change or test alteration was needed for those environment failures.

No existing Ymir tests or deployment guards were modified. New native/additional
backend tests were added. The inherited Cart candidate includes earlier changes
to existing workflow/UI tests; no new test weakening was made in this session.

## Actual Odoo staging and deployment prerequisite

The completed, neutralized Odoo staging build is
`adminbuybetter-odoo-develop-40771636.dev.odoo.com`, with matching database name.
Direct authenticated read-only discovery verified neutralization and native
company/journal/payment-method fields. Native Cart addons are not installed there.

The merged reconnection commit `648cc0e7b4a19f12b3f2779fa101efc8cf41bffa`
recognizes only the known retired staging endpoints and replaces them with this
verified build. It preserves existing credentials, file ownership/modes, backups,
neutralization and production exclusion guards. The existing staging-scoped
recovery secret was refreshed without exposing credentials. The backend-only
staging workflow was dispatched with both optional Strapi flags false.
The deployment completed successfully. Its stock publication test created and
deleted only its own isolated Woo draft product. Native access was then checked
inside every affected container, rather than inferred from a successful build.

The backend-only script deliberately refreshes six roles and omitted the
stock-history collector. Read-only inspection confirmed the collector retained
the retired Odoo binding. It was explicitly recreated with the same tested
`648cc0e7` backend image, after verifying staging identity and neutralization.
The final check covered eight containers (two general workers plus six other
roles): all running, all on the exact release tag, all authenticating to build
`40771636`, all confirming native neutralization. The existing deployment scripts
and guards were not modified; future Odoo binding changes must also refresh the
collector. Evidence: `staging-reconnection-verified.json`,
`staging-odoo-roles-before.json`, `staging-odoo-roles-after.json`,
`staging-collector-refresh.log` and `staging-public-health.json`.

Both the main staging deployment and collector refresh are recorded as one
verified reconnection outcome in the shared management work log.

GitHub-hosted PR CI could not start because of the account billing/spending limit;
its annotation was verified. Existing self-hosted main CI passed after merge.
No test or runner security policy was weakened.

## Outstanding release requirements

- The Ymir execution coordinator still returns `needs_review` for financial,
  cancellation and posted/done corrections. Private native operations do not
  establish end-to-end completion or permit automatic unpausing.
- WooCommerce/Shopify need native financial/order correction contracts proven
  without sending an already-paid refund again or reducing order totals twice.
  Original payment identity and posted/done history must remain intact.
- Native adapters retain their non-loopback write guards; no real customer cash
  or live storefront order was modified in these tests.
- An existing Woo staging store was discovered and verified at
  `wordpress-538548-5704622.cloudwaysapps.com`; the deployment's isolated stock
  canary passed and deleted its own fixture. Anonymous route discovery confirms
  Cart fulfilment is installed but the new stock-resolution route is absent.
  The reviewed plugin update still needs deployment to this test store.
- Staging has a stored Shopify connection for `ydydzn-pd.myshopify.com` on API
  `2026-07`, but its actual API request returned HTTP 401 and no primary stock
  location is configured. A database `connected` status did not establish access.
  The user is obtaining the isolated Shopify test connection. Real connected
  orders/refunds/swaps, retry and concurrency proof require it.
- Finish native coordination and sandbox configuration, prepare
  atomic dependent PRs, test connected staging and only then promote to live.

The user explicitly requested the full workflow before live. No partial refund/
swap release is being presented as ready, merged or deployed.
