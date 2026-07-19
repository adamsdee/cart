# Cart Titan Provider Setup First Slice Plan

Date: `2026-07-13`

## Purpose

This document locks the first real `provider setup` slice for `Cart Titan` before implementation.

It answers:

- what the logistics workbook tells us today
- which providers we can confidently seed now
- which provider fields should exist in the product
- how approval should work
- what should stay blocked until approval
- what I will implement first if approved

This plan now also locks the approval and audit behavior for provider setup inside the broader settings workspace.

## Source Reviewed

Workbook reviewed:

- `/Users/kamsi/Downloads/Buybetter Logistics Partners Tracksheet 2026.xlsx`

Sheets that matter for provider discovery:

- `CATENA SAME DAY DELIEVERY`
- `Believe Logistics`
- `freightliner logistics`
- `KIAKIA ISLAND`
- `TRIPS LOGISTICS`
- `MR JOE`
- `DELLYMAN`
- `FEZ LOGISTICS`
- `FEZ INTERSTATE`
- `ABC`
- `GIG`
- `SENDBOX`
- `DLE INTER STATE`
- `DLE LOGISTICS`
- `JOPAZ`

Sheets that are operational history, not provider-master data:

- `SMART LOCKER`
- `RETURNS`
- `PICKED UP ORDERS`
- `SURULERE PU ORDERS`

## What The Workbook Proves

The workbook is not a clean provider master.

It is an operations-history workbook.

That means:

- it proves which providers exist in active use
- it gives route/city/coverage clues
- it does **not** give enough contact/master/contract data to treat it as the final provider directory

So the right move is:

- seed real provider records from workbook evidence
- mark incomplete records as needing completion / approval
- let ops or admin complete the missing details inside `Cart Titan`

## Providers We Can Confidently Seed Now

These providers appear clearly enough in the workbook to create real records now:

| Seed Code | Display Name | Inferred Service Type | Inferred Coverage | Confidence |
| --- | --- | --- | --- | --- |
| `catena` | Catena | same-day + Lagos standard | Lagos mainland | high |
| `believe` | Believe Logistics | Lagos standard | Lagos mainland | medium |
| `freightliner` | Freightliner Logistics | Lagos standard | Lagos island / Lekki axis | high |
| `kiakia` | KiaKia | Lagos standard | Lagos island / Lekki axis | high |
| `trips` | Trips Logistics | Lagos standard | Lagos mainland | high |
| `mr_joe` | Mr Joe | Lagos standard | Lagos mainland | high |
| `dellyman` | Dellyman | Lagos standard | Lagos mainland | high |
| `fez` | Fez Logistics | Lagos standard | Lagos mainland | medium |
| `fez_interstate` | Fez Interstate | interstate | national | high |
| `abc` | ABC | interstate | national | high |
| `gig` | GIG | interstate | national | high |
| `sendbox` | Sendbox | interstate | national | high |
| `dle_interstate` | DLE Interstate | interstate | national | high |
| `dle_logistics` | DLE Logistics | Lagos standard | Lagos mainland | high |
| `jopaz` | Jopaz | Lagos standard | Lagos mainland | high |

## Ambiguities To Preserve In Notes

These should be captured in seeded notes instead of guessed away:

- `Believe`
  - appears to still be used
  - user uncertainty remains
  - should seed as active but flagged for operational confirmation

- `Fez Logistics`
  - likely the provider you referred to as `Afest Logistics`
  - should be seeded with a note that naming needs confirmation

- `Catena`
  - clearly same-day sheet exists
  - user also expects mainland standard use
  - should be seeded with both capabilities, with note that standard-lane usage should still be confirmed

## What Should Exist On A Provider Record

Phase 1 provider master fields should be:

### Identity

- `provider_code`
- `provider_name`
- `provider_mode`
  - example: `sheet_update`, `manual_update`, `api`, `provider_form`
- `created_by`
- `last_edited_by`
- `last_edited_at`

### Service Capability

I recommend flexible coded lists instead of hardcoded one-column booleans:

- `service_codes`
  - example values:
    - `same_day`
    - `lagos_standard`
    - `interstate`

- `coverage_codes`
  - example values:
    - `lagos_mainland`
    - `lagos_island`
    - `national`

This is better than separate columns like:

- `is_same_day_provider`
- `is_mainland_provider`
- `is_interstate_provider`

because providers may expand over time.

### Fulfillment Method Capability

This should be modeled separately from service coverage.

A provider may support more than one fulfillment method.

Recommended field:

- `fulfillment_method_codes`
  - example values:
    - `provider_delivery`
    - `provider_pickup`
    - `customer_store_pickup`

Important distinction:

- `service_codes`
  - describe commercial/operational lane type
  - example: same-day, lagos-standard, interstate

- `fulfillment_method_codes`
  - describe how the customer physically receives the order
  - example: delivered by provider, picked up from provider point, picked up from BuyBetter store

This matters because a provider like `Fez` may later support both:

- delivery
- provider-hosted pickup

So we should not force a provider into a single “delivery only” shape.

### Integration Capability Boundary

Provider capability and provider integration configuration are related, but they are not the same thing.

Example:

- `Fez` may support:
  - `provider_delivery`
  - `provider_pickup`

But that does **not** mean the operational API integration is already configured.

So the model should distinguish:

- what the provider is capable of in principle
- what has actually been provisioned on the backend

Recommended integration-status fields on the provider record:

- `pickup_integration_mode`
  - example:
    - `none`
    - `manual`
    - `sheet_update`
    - `api`

- `delivery_integration_mode`
  - example:
    - `none`
    - `manual`
    - `sheet_update`
    - `api`

- `pickup_integration_configured`
- `delivery_integration_configured`
- `integration_enabled`
- `integration_last_checked_at`
- `integration_status_note`

These are status-level fields only.

They are safe to expose in the admin UI.

## Secret Handling Boundary

I recommend we **do not** manage provider API secrets directly in the normal admin settings form.

That means:

- no raw API key field in the frontend
- no secret token field in the frontend
- no “show saved key” behavior in the frontend

Instead:

- API secrets are provisioned on the backend
- stored in env / secret manager / backend-only config
- the admin UI only shows whether the integration is configured and enabled

So the product shape should be:

### Backend-only secret layer

- actual API key
- actual API secret
- signed credentials
- refresh token
- webhook secret

### Frontend-visible admin status layer

- configured: yes/no
- enabled: yes/no
- integration mode
- pickup supported: yes/no
- delivery supported: yes/no
- last checked
- status note

This gives us the operational visibility you want without turning settings into a secret store UI.

## Locked Provider Approval Workflow

`Delivery partners` is a maker-checker lane.

Locked Phase 1 rule:

- logistics staff create provider drafts
- logistics staff edit provider drafts
- draft ownership is not exclusive; another logistics staff user may continue the draft
- logistics staff submit provider drafts
- logistics lead or `head_ops` approve or reject provider drafts
- approved records should normally move through controlled edit cycles, not silent direct mutation
- records should prefer status/state transitions over destructive deletion

## Locked Provider Audit Requirement

Every provider record must retain visible audit history.

Minimum audit surface:

- who created the record
- who last edited it
- when it was last edited
- what changed

Audit visibility rule:

- the audit must be visible on the provider record itself
- the audit must be visible to leads and `head_ops`

## Route And Provider Capability Planning

I recommend we keep three separate concepts in the model:

1. `route`
   - what kind of fulfillment lane the order is in

2. `provider`
   - who can execute parts of that lane

3. `fulfillment method capability`
   - whether that provider supports:
     - delivery
     - provider-hosted pickup
     - other future fulfillment methods

This avoids a future mess where:

- delivery providers
- pickup-point providers
- hybrid providers

all get forced into the same narrow assignment logic.

It also cleanly supports a provider like `Fez`, where:

- the same provider entity may serve both delivery and provider-hosted pickup
- those methods may each be API-led later
- but the actual secret provisioning remains backend-only

### Contact / Business

- `contact_name`
- `contact_email`
- `contact_phone`
- `office_address`
- `notes`

Validation rule:

- at least one of `contact_email` or `contact_phone` must be present
- email is preferred
- approval must fail if both are missing

### Contract / Document Metadata

I recommend a separate document table, not just one URL column.

Each document row should hold:

- `provider_code`
- `document_type`
  - first required type: `signed_contract`
- `file_name`
- `storage_key`
- `storage_url`
- `document_status`
- `uploaded_by`
- `uploaded_at`
- `note`

Important boundary:

- we do **not** need full object storage implementation in this first slice
- but we **do** need a real document metadata model now
- otherwise contract approval logic will be fake

## Approval / Maker-Checker Model

You asked for maker-checker.

I agree.

So a provider should not become assignable just because someone created the row.

### Recommended statuses

- `draft`
- `pending_approval`
- `approved`
- `rejected`

### Recommended approval fields

- `approval_status`
- `approval_required`
- `submitted_for_approval_at`
- `submitted_for_approval_by`
- `approved_at`
- `approved_by`
- `rejected_at`
- `rejected_by`
- `rejection_reason`
- `last_updated_by`

### Maker-checker rule

Recommended Phase 1 rule:

- a provider creator/editor can save a draft
- a provider creator/editor can submit for approval
- a different authorized user must approve it before it becomes usable

That means:

- draft providers cannot be used for assignment
- pending providers cannot be used for assignment
- only active + approved providers can be assigned to real orders

## What “Missing Details” Means

A provider should show as incomplete if any of these are missing:

- `provider_name`
- `service_codes`
- `coverage_codes`
- `contact_name`
- `office_address`
- both `contact_email` and `contact_phone`
- at least one `signed_contract` document metadata row

The settings UI should surface:

- `missing fields`
- `approval status`
- `assignable: yes/no`
- `integration configured: yes/no`
- `integration enabled: yes/no`

## What I Recommend Seeding Immediately

Seed every workbook-proven provider record now with:

- `provider_code`
- `provider_name`
- inferred `service_codes`
- inferred `coverage_codes`
- `provider_mode = sheet_update` by default unless we already know otherwise
- `approval_status = draft`
- notes describing workbook evidence and ambiguity

Do **not** invent:

- contact names
- phone numbers
- email addresses
- office addresses
- contract data

Those should be completed by staff inside the product.

## What The Settings Page Should Do In This Slice

The `Settings` page should gain a real `Delivery partners` admin surface.

### View

- list all provider records
- show:
  - provider name
  - fulfillment methods
  - service types
  - coverage
  - approval status
  - missing fields count
  - assignable yes/no
  - delivery integration configured yes/no
  - pickup integration configured yes/no
  - integration mode / status

### Edit

- add provider
- edit provider master data
- add contract metadata row
- activate/deactivate provider

Important security rule:

- admin can view provider integration status
- admin cannot view raw provider API secrets from the normal settings UI

### Workflow

- save draft
- submit for approval
- approve
- reject

## What I Recommend Not Building In This First Slice

Not yet:

- real object/file upload storage
- automatic provider scoring
- automatic cheapest-provider routing
- radius/distance pricing engine
- provider API/webhook integrations
- route-by-route algorithmic provider recommendation

Those are later slices.

## Exact First Slice I Would Implement

If approved, I would build this in order:

1. Extend the `provider` model into real provider master-data
2. Add `provider_contract_document` metadata table
3. Add fulfillment-method capability fields
4. Add approval-state and maker-checker fields
5. Add provider validation rules and `assignable` check
6. Block provider assignment unless provider is `active + approved`
6. Add admin settings API:
   - list providers
   - get provider detail
   - create provider draft
   - update provider draft
   - add document metadata
   - submit for approval
   - approve / reject
   - show provider integration status
7. Add bootstrap seed for workbook-proven providers
8. Wire the `Settings` page to real provider data

## Fez-Specific Planning Note

`Fez` should be planned as a hybrid-capability provider.

That means the model should allow `Fez` to support:

- `provider_delivery`
- `provider_pickup`

even if the first slice only operationalizes delivery assignment immediately.

Why this matters:

- it preserves the real-world shape of the provider
- it avoids a breaking schema change later
- it lets future API-led provider pickup flow plug into an already-correct provider model

Additional integration rule:

- `Fez` may support `provider_pickup` in capability terms
- but that pickup method should only be usable once the backend integration is actually configured and enabled

So capability alone is not enough.

The system should check both:

1. provider capability
2. integration readiness

## Recommended Operational Output After This Slice

After the slice is done, you should be able to:

- open `Settings`
- see all current logistics providers already seeded
- see which ones are incomplete
- complete missing fields
- attach contract metadata
- submit a provider for approval
- approve it from a separate authorized user
- use only approved providers in dispatch assignment

## Decision Points For You To Confirm

Please confirm these before implementation:

1. `provider_mode`
   - okay to default seeded providers to `sheet_update` for now?

2. Approval strictness
   - okay that only `approved + active` providers can be assigned?

3. Maker-checker strictness
   - okay that the same user who submits should not be allowed to approve?

4. Seed status
   - okay that workbook-seeded providers start as `draft`, not `approved`?

5. `Fez` naming
   - should `FEZ LOGISTICS` be treated as the same thing you referred to as `Afest Logistics`, or should I preserve `Fez Logistics` until you explicitly rename it?

6. Hybrid capability
   - okay that we model provider capability with a separate `fulfillment_method_codes` field so hybrid providers like `Fez` can support both delivery and provider pickup?

7. Integration status boundary
   - okay that provider API secrets stay backend-only, while the admin UI only shows integration status/configuration state and not raw keys?
