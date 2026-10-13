# Pricing saves and deployment regression checks

Changing an existing pickup/locker price previously removed its approval and required a second administrator. Settings reads also reset the Abuja FEZ locker charge to the seed value, so an operator change could not persist.

Pricing now saves immediately through the existing admin-only API. The editor is available in Settings → Pickup & locker prices. The save records the authenticated administrator and time; older submit/approve API calls remain compatible without reintroducing a pending state. The pricing reject endpoint directs operators to edit or disable the rate. Other approval workflows retain their existing behavior.

The Abuja Apo and Maitama seed charge is NGN 3,500. Migration `20261013_0030` restores existing active, approved NGN 2,500 rates for UBY/TRR and preserves custom rates and inactive records. Runtime seeds only create missing configuration.

Both staging and production deployments now require the full API suite and frontend tests/build. Pull requests run the same checks. Post-deploy checks verify the deployed commit, authenticated settings, direct-save capability, checkout quotes against saved rates for both stores/locations (including warm caches), settings persistence and the order queue. These checks create no orders or provider submissions. A failed post-deploy check fails the workflow and must be investigated before promotion.

Rollback: redeploy the previous image only for an urgent application regression; its old seeder restores NGN 2,500 on settings reads. The migration downgrade only restores untouched migration-owned prices. Prefer a forward fix if preserving the requested NGN 3,500 price is essential.
