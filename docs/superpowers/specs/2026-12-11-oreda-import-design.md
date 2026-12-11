# OREDA import: design

Part of the Onesi data blueprint (ISO 14224 equipment tree with an RCM failure layer per maintainable item).

## What OREDA is, and what we may do with it

- OREDA (Offshore and Onshore Reliability Data) is a joint industry reliability database. It is **not open source**. Access is through membership (OREDA@Cloud), via a member as their contractor, through associate agreements, as a subset by subscription on DNV's Veracity marketplace, or by buying the handbook (latest: 6th edition, 2015). See https://oreda.com/faq and https://oreda.com/handbook.
- OREDA's terms say data extracted from the database may be used while you have access (and again after 10 years without access). Nothing on the public pages permits redistribution.
- So **Onesi never ships OREDA data** in the standard library, the codebase or a demo. A customer who holds a licence can import their own copy into their own tenant.
- ISO 14224 was built on the OREDA concept, so OREDA's taxonomy (equipment class, subunit, maintainable item, failure mode, mechanism, severity) lines up with ours with almost no mapping.

## What we import

Two CSV templates in `resources/templates/`. A customer fills them by transcribing handbook tables or from an OREDA@Cloud export, if their licence allows exports:

| Template | One row per | Main fields |
|---|---|---|
| `oreda_rates_template.csv` | class, subclass, application, observed failure, severity | failure count, calendar and operational hours, failure rate (lower, mean, upper per 1e6 h), active repair hours, man-hours (mean, max), `source_ref` (table and page, or export id) |
| `oreda_item_share_template.csv` | class, subclass, observed failure (optional), maintainable item, mechanism (optional) | share of failures in %, `source_ref` |

Code: `backend/reliability/oreda_import.py`.
- The import is refused unless an `OredaLicence` is declared (tenant, holder, access type, edition, licence reference, and for memberships and subscriptions an expiry date).
- Every accepted row carries `Provenance(source="oreda", tenant_id, licence_ref, edition, source_ref)`.
- Rows with an unknown class, failure, mechanism or severity code, rows without a `source_ref`, inconsistent bounds and duplicates are rejected one by one, with `file:line` errors. Item shares that add up to more than 100% are flagged.
- Unknown CSV columns refuse the whole file. This catches files that are not in our template.

Persistence comes with the knowledge schema. The OREDA rows go in their own tables (`oreda_rate_prior`, `oreda_item_share`), keyed by `tenant_id` and `licence_ref`, and never in the shared standard library.

## When each source is used

| Source | Supplies | Never supplies |
|---|---|---|
| Onesi standard library | default rate per class and failure, failure modes, symptoms, checks, task templates | |
| OREDA (tenant-licensed) | rates, failure mode and item and mechanism shares, repair time benchmarks | specs, checks, repair steps, checklist items |
| Site CMMS history | failure counts and hours per tag and per model fleet, "last time" notes, MTTR baseline | |
| Technician feedback | confirmed failure events (counted as site history once the job closes); corrections go to the review queue | edits to OREDA rows |

Rate estimate (`backend/reliability/priors.py`):
1. Prior = the tenant's OREDA rate if a usable licence covers it, else the standard library default.
2. The prior is a gamma distribution with its weight capped at 5 equivalent failures, so a large generic population cannot drown out the site's own experience.
3. Fleet history (same model, this company, excluding the tag), then this tag's history, update it (gamma-Poisson).
4. The estimate lists every source that contributed, most specific first, so the UI can show for example "this tag's history (4 failures in 100,000 h) · OREDA (6th ed., licence PO-9)".

Uses: candidate ranking in breakdown troubleshooting, the order of failure modes in plan drafts, and benchmark lines on the company dashboard (labelled OREDA, shown only to the licensed tenant).

## Licence lifecycle

- At expiry, `usable_on` turns false. The estimator then stops using the rows and falls back to the standard library, and the dashboard hides OREDA benchmarks. The rows stay stored, so renewing the licence restores them without re-importing.
- A tenant can delete its OREDA rows at any time.
- Device packs include OREDA rows only for the licensed tenant's devices, and carry the expiry date so offline devices stop using them on time.
- OREDA rows are excluded from any cross-company learning.

## Open items

- Confirm with DNV or the OREDA secretariat, per customer, that their licence allows use inside a third-party tool hosted for them.
- Get a real OREDA@Cloud export sample to add a column-mapping profile beside the manual template.
