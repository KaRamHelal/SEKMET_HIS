# Arabic localization ownership

Arabic is implemented inside each active application's native locale domain.
There is no shared Arabic package, translation overlay, runtime merge, fallback
catalog or localization service. The exact machine-readable index is
[`contracts/arabic-localization-coverage.yaml`](../../contracts/arabic-localization-coverage.yaml);
it records paths and provenance, never translated values.

## Where Arabic is edited

| Surface | Sole editable native source |
|---|---|
| Portal | Existing bilingual HTML under `deploy/branding/` |
| Keycloak | `messages/messages_ar.properties` in each active `sekmet` theme slot |
| O3 | One `translations/ar.json` in each assembled MFE |
| OpenMRS location metadata | Canonical English `Location.name` plus one required native Arabic-name attribute on the same Location |
| LegacyUI | The owning OpenMRS/OMOD `messages_ar.properties` bundle |
| Odoo | One `i18n/ar.po` in each installed addon |
| SENAITE/Plone | One Arabic PO for each registered Zope translation domain |
| Superset | `translations/ar/LC_MESSAGES/messages.po` |

Superset's frontend JSON and backend MO files are generated from the PO by its
documented native `po2json` and Babel paths during the VPS image build. They are
runtime artifacts, not editable or committed Arabic sources.

The frontend dependency lock pins `po2json` and the Superset image runs the
upstream `scripts/po2json.sh` before the frontend build, then copies only the
generated Arabic JSON into the final image. The backend Babel compile continues
to generate the MO from the same PO. Neither generated artifact is committed.

Superset's existing bootstrap locale now sets the document `lang` and `dir`.
Its root and backend-rendered-menu React trees pass the same direction to Ant
Design's native `ConfigProvider`, so dialogs, menus, tables and other Ant
components use their supported RTL behavior without a second styling system.
The existing home-menu renderer also passes server-supplied labels through
Superset's native `t()` loader, and empty-state buttons use explicit native
singular message IDs instead of deriving untranslated labels from enum text.

## Language and session behavior

`sekmet-language = en | ar` remains the only cross-surface choice. The shared
`/login` page owns the authentication journey selector. The public `/about`
page also offers EN/Arabic through that same existing loader and preference,
without adding a language owner or native application selector. The selected value is fixed for the
authenticated session and reaches every subapplication through its existing
native mapping. To change language, the user performs coordinated global
logout, then chooses on the next login. Native application selectors are not
additional owners and remain hidden.

The shared login loader owns its bilingual browser title in the same existing
HTML source. Keycloak retains native locale URLs for loading, while the login
theme hides their complete PatternFly utility wrapper and the account theme
hides the native locale form group. The account theme follows its native Arabic
`lang` value for RTL and reuses the repository-owned SEKMET logo already served
on the authentication host. LegacyUI's existing footer no longer emits its own
locale list.

The login link carries the selected value through Keycloak's native
`kc_locale` parameter. The existing Keycloak locale adapter is shared by the
login and account theme slots; it is not duplicated. O3 omits the native
change-language extension registration, Odoo's existing SSO roles addon hides
the editable language preference while continuing to set `res.users.lang` at
login, SENAITE omits its custom toolbar selector, and Superset enables only
`en` and `ar` while returning `show_language_picker = False`.

The shared sign-out starts the existing Keycloak RP-initiated logout. Keycloak
then calls each registered application's native front-channel logout URI with
`iss` and `sid`. OpenMRS, Odoo, SENAITE and Superset recognize that native
callback shape, clear only their local session (and Superset's cached ID
token), and do not redirect back into Keycloak. A user-initiated logout from
any application still follows its existing Keycloak end-session route. This
prevents callback loops and preserves coordinated logout then login for authenticated language changes.

Keycloak realm import is cold-state initialization, not retained-state
reconciliation. The existing SEKMET identity reconciler therefore projects the
same native `frontchannelLogout`, `frontchannel.logout.url` and
`post.logout.redirect.uris` values into every active retained client with
Keycloak's merged nested-attribute update. Clinical returns to the sole shared
`/login` selector; ERP, Laboratory and Analytics return to their existing
native application entry points. The merged update preserves unrelated client
attributes and creates no second logout or redirect path.
Because this reconciles retained identity state, implementation preserves the
native Keycloak/OpenMRS authority boundary. Its durable analysis confirms that
the update adds no schema, credential, client, migration, CDC or EIP path and
is recovered by rerunning the same idempotent native reconciler.

At ingress, nginx parses the exact hyphenated `sekmet-language` name from the
standard `Cookie` header and maps only `en` or `ar` to `Accept-Language`.
Nginx's underscore-form `$cookie_sekmet_language` is not the same cookie and is
forbidden rather than retained as a compatibility alias. Keycloak keeps its
native theme loader and production cache policy. Its branding stylesheet is
content-addressed by a SHA-256 prefix declared through Keycloak's native
`contentHashPattern`, so changed source-built CSS receives a new URL instead
of remaining obscured by an older public-edge copy.

SENAITE consumes that header through Plone's native
`ILanguageSchema.use_request_negotiation` path. Its existing `senaite.core`
registry profile declares exactly `en` and `ar`, enables request negotiation
and disables Plone's independent `I18N_LANGUAGE` cookie negotiation. The
SENAITE toolbar selector remains absent, so neither a second cookie nor a
second language owner can override the fixed login session. Fresh sites receive
these values from the native profile. SENAITE does not automatically re-import
that profile for a retained site because its deployment keeps the native
buildout profile-upgrade switches disabled. Retained deployments therefore run
the explicit, idempotent `tools/reconcile-senaite-profile.sh` step. It reads the
three native `ILanguageSchema` values and, only on drift, imports the existing
`profile-senaite.core:default` `plone.app.registry` GenericSetup step. It aborts
unless the resulting native values are exactly `en,ar`, request negotiation
enabled and cookie negotiation disabled. This is neither a direct ZODB edit nor
a second localization owner.
Both existing SENAITE main-template owners expose Plone's resolved language and
`is_rtl()` direction on the document root; the existing body-level direction is
retained for SENAITE's layout behavior. No RTL stylesheet or direction adapter
is added.
Dashboard summary legends explicitly translate their existing `of` message ID
before joining it with numeric text; the Arabic value remains owned by the
existing `senaite.core` PO.

Superset consumes the same canonical ingress header through its documented
`FLASK_APP_MUTATOR` configuration hook. The hook selects only the two entries
already present in `LANGUAGES` and writes that value to Flask-AppBuilder's
native `session["locale"]` before request handling. This is necessary because
the pinned Flask-AppBuilder 4.4.1 locale manager otherwise ignores
`Accept-Language` and writes its English default. Superset's existing bootstrap
then loads the native PO-derived language pack, and its existing preamble sets
document `lang` and `dir`. No Superset selector, cookie, locale source or
translation loader is added.

Odoo's existing SSO owner maps the canonical cookie to the installed native
`ar_001` or `en_US` user language during OAuth authentication. The same module
extends `web.webclient_bootstrap` at Odoo's native `html_data` composition point
so the authenticated user's `res.lang` code and direction populate the root
document `lang` and `dir`. It does not infer another locale, mutate language
after login or add an application selector.

Visible wording corrections stay in the existing owners: O3 appointment
selection accessibility labels extend the appointments MFE's `ar.json`, Odoo's
four installed `Starred` entries are normalized in their native addon POs, and
Superset's menu and empty-state wording stays in its sole Arabic PO. The portal
launcher's existing bilingual HTML describes the laboratory workspace as
`طلبات المختبر عبر معمل سيكمت` without exposing SENAITE's implementation brand
in Arabic user-facing copy; SENAITE remains the unchanged application and
laboratory system-of-record identity. OCL and clinical concepts remain English
by rule.

Specialty clinic names are the one exception class (HIS-0027 D7). Each clinic
has one name stem, and its Arabic travels only on native carriers: the
Location's required Arabic attribute; `Fully specified name:ar` on the
billable consultation-service concepts, which are service names rather than
clinical terminology (the Arabic guard admits Arabic in
`concepts/outpatient-specialty-consultations.csv` only in that column and only
for members of the Outpatient Consultation Services set,
`clinical_english_only.consultation_service_names`); one Appointments
`AppointmentServiceAttribute` type "Arabic service name"
(`ad3546ff-2f50-4e23-9c3e-9d15c13d592a`), loaded by Initializer's
`Attribute|` column and read by the appointments MFE in an Arabic session; and
Odoo's translated product `name` in `ar_001`, written by the Odoo Initializer
from a `name:ar_001` column after the native import. Appointment specialities
have no carrier and stay English in administration forms.

The Clinical location picker is not an O3 translation-catalog owner. It renders
the installed FHIR2 module's locale-sensitive `Location.name`. Location UUIDs,
canonical English names, hierarchy and tags live in the one SEKMET Initializer
file `ozone/ozone/distro/configs/openmrs/initializer_config/locations/sekmet-hospital.csv`
(HIS-0027 D6); the same Location carries exactly one
required native Arabic-name attribute, UUID
`1d61cab9-ebec-453f-b825-972098ab4272`. Initializer owns its type and all seed
values in those existing CSVs. The existing LegacyUI location form renders
native attributes, and OpenMRS's
`minOccurs=1`, `maxOccurs=1` validation keeps English and Arabic present for
administrator-created and renamed locations. FHIR2 bulk-reads the configured
attribute only in authenticated Arabic locale and fails closed when any
Location has zero, blank or multiple values; other locales preserve canonical
English. FHIR Location writes in Arabic locale are rejected so localized
presentation cannot overwrite `Location.name`. No frontend mapping, duplicate
location data or alternate locale file exists.

The same CSV also adopts the stock module's two built-in UUIDs, `Main Pharmacy`
and `Main Store`, without changing their canonical English names or native
stock tags. It declares all 163 seeded Locations, active and retired, and is the
one editable Arabic-value source; the Reference Application demo package no
longer ships a locations file. Its native CSV is rectangular: every data row
must have the same number of cells as its header.
The existing Arabic guard rejects ragged rows before Initializer can encounter
them at runtime. The Reference Application distro declares
both existing content ZIPs as Maven dependencies so the source-built producers
complete before SDK assembly. Its generated `target/sdk-distro` is cleared at
`initialize` so the native SDK reconstructs that assembly from those ordered
artifacts instead of retaining older same-version files. The existing distro
provenance verifier compares every applicable backend content source with its
producer ZIP, generated SDK tree, Reference Application distro ZIP and ordered
final Ozone Initializer path; a stale same-version byte fails the build. Ozone's
existing canonical OCL execution is the one intentional final transformation:
the 23 English-only source archives remain exact through the Reference
Application ZIP, then their ordered paths and hashes and the deterministic
`srx-ocl-bundle.zip` hash are verified through
`srx-ocl-bundle-manifest.json`. The intentionally removed inputs are not
duplicated in the final tree.

PCA-004's smallest native correction keeps `Display:en` and `Display:ar` on the
same Initializer attribute-type row. The existing generic LegacyUI attribute
tag now resolves Initializer's standard
`org.openmrs.<AttributeType class>.<UUID>` message with the raw type name as
fallback. The English display is `Arabic location name`; the Arabic display is
`اسم الموقع بالعربية`. No Location-specific form, bilingual raw name or second
message catalogue exists.

## Source and wording policy

For each key, use the assembled component's shipped Arabic first, compatible
official upstream Arabic second, and SEKMET-reviewed modern, clear Modern
Standard Arabic only for the residual reachable gap. Imported values are merged
into the sole native catalog. The coverage index records repository, license,
revision, source path, digest and imported keys without keeping a donor copy.

OCL terms and all clinical concepts and terminology remain English by nature.
They are neither translation gaps nor candidates for transliteration. User
content, names, identifiers, codes, URLs, filenames, brands, exact acronyms and
units may also remain English when explicitly reviewed.

The portal keeps its six established bilingual HTML owners, adds the D180
public About HTML owner, and reuses one existing `i18n.js` loader. Login, launcher and each branded error source have exact
English/Arabic text-node parity; the legal source now has 182 nodes in each
language. The Arabic legal wording no longer repeats English headings as
parenthetical jargon, and the Information Security list retains separate audit
logging and continuous monitoring entries like the English source. `/login`
remains the authentication journey selector; `/about` reuses the same loader
for public product reading. No native application gained a control or catalog.

The active Keycloak image remains 26.4.5 and uses the theme system's native
parent bundles. The exact official 26.4.5 Arabic parents were reviewed before
custom authorship: the base login parent has 438 assignments and the
`keycloak.v3` account parent has 187. The custom login bundle owns only its
three SEKMET-specific values. The custom account bundle deliberately contains
no assignments and inherits the complete native parent; adding a copied parent
catalog would create a second owner. Both theme slots use the existing locale
adapter and native `theme.properties` wiring.

LegacyUI coverage is derived from the exact 35-OMOD assembly, not from every
imported module directory. Thirty-three assembled message bundles were traced
through the reachable administration menu, shared compatibility pages and
module administration extensions. Fifteen native bundles own 1,717 reachable
keys. The review retained 73 shipped values, reused 351 exact values already
reviewed in assembled native Arabic and authored 1,293 residual rows (1,244
unique English source strings) only after current official source and local
upstream history were exhausted for all 33 exact paths. A full wording pass
also normalized 103 inherited rows whose literal or inconsistent Arabic did
not meet the UI standard.

Initializer remains the active OpenMRS message source because its native
metadata `Display:<locale>` values must override packaged resources. Its
activator preserves the already-active OpenMRS resource-bundle source as the
parent before that replacement. Resolution is therefore one native chain:
Initializer metadata first, then the owning core/module catalog. This is not a
second catalog or translation overlay; it prevents Initializer's packaged-JAR
scan from turning existing English and Arabic values into raw message codes.
The existing LegacyUI full and minimal document shells expose the resolved
OpenMRS language and direction. Their existing customization stylesheet mirrors
only established shell alignment for `dir=rtl`; no alternate page or design
system exists.

The resulting 15 exact `messages_ar.properties` owners have zero missing
reachable key, duplicate assignment or placeholder defect. Their three
non-Arabic values are an empty structural plural suffix and the OpenMRS/Open
Concept Lab brands. Patient Documents keeps its complete existing native
Arabic as a compatibility/print owner. Seventeen other active message bundles
have no reachable administration or compatibility key and therefore do not
gain an invented Arabic sibling; four assembled OMOD owners expose no message
bundle. Inactive imported dispensing, radiology and reporting UI catalogs are
not active LegacyUI owners and are excluded from the coverage index.

O3's complete residual review covers all 4,360 messages in the 49 assembled
MFE catalogs plus the shared framework catalog. Current official Arabic at the
heads of the ten owning OpenMRS repositories supplied no exact compatible
value. A scan of 676 historical native-catalog revisions found 70 compatible
candidates; 44 remain unchanged after wording review, while 26 were rewritten
because the historical Arabic was dated, unclear or inconsistent. SEKMET
contributors reviewed 1,939 previously English-equal UI values into clear MSA, corrected
nine inherited capitalization-only or otherwise English values, and normalized
101 inherited Arabic values where repeated UI elements were inconsistent,
literal or jargon-heavy. The same native `ar.json` owners contain every change.
The 50 digest-bound non-Arabic values are exactly 22
clinical-workflow terminology values, 17 structural empty/placeholder/format
values, and 11 brands, acronyms, units or time markers. Dynamic OCL and clinical
concept data remains English; Arabic UI labels surrounding it do not create a
second terminology representation. All catalogs have exact English-key and
interpolation-placeholder parity, and no alternate Arabic locale remains.

Superset's sole native 4.0.1 PO is complete at 3,845 messages. After the first
official snapshot merge, all 28 official Apache revisions that changed this
Arabic path were checked: 401 exact-msgid, non-fuzzy, placeholder-safe and
markup-reviewed historical values were retained, then 151 residual values were
reviewed into clear MSA. A further 120 inherited nonempty values were reviewed
for clarity and terminology consistency in the same PO; this includes replacing
literal or jargon-heavy chart, filter, dashboard and time-granularity wording.
There are no empty or fuzzy entries and no placeholder or real-markup mismatch.
The 24 digest-bound non-Arabic values are only structural placeholders and
punctuation, identifiers, formats, product names and technical names. Five
angle-bracket strings such as `<new column>` are translated UI labels rather
than HTML and are explicitly reviewed as such. No donor PO, overlay or second
loader is retained.

SENAITE and Plone now have complete Arabic in every message-bearing registered
Zope translation domain: 1,710 `senaite.core` messages, 200 Plone messages, 79
`senaite.impress` messages and the two already-complete monkeypatch messages.
The first three catalogs were reviewed into clear MSA in their native owners;
Impress received the exact native Arabic sibling that its registered domain
previously lacked. The pinned and current official SENAITE core catalogs, all
53 revisions of that official Arabic path, the exact Plone 5.1.27 Arabic
catalog and all fetched official Impress refs were checked first. They supplied
no wording suitable for direct import: the one historical core candidate was
malformed, the matching Plone values were dated and inconsistent, and Impress
has no official Arabic catalog. There are no empty or fuzzy entries and no
placeholder or markup mismatch. The 15 digest-bound non-Arabic values are only
structural strings, identifiers, date/time formats and technical names.
`plone.initializer` and `senaite.indexer` register native domains but export no
messages, so no empty catalog or false owner was added.

For Odoo, the first completed missing-catalog slice covers 13 installed OCA and
Ozone-owned addons. Their corresponding official OCA repositories and public
translation branches contain no Arabic catalog, so the implementation reused
294 exact reviewed values from Arabic already assembled in native Odoo addons,
then completed 490 residual messages in the same addon-owned `i18n/ar.po`
files. Protocol names, code expressions, identifiers and file-format acronyms
remain exact; their surrounding explanations are clear Arabic. No shared Odoo
catalog or imported donor file was added.

The remaining no-catalog inventory was resolved through Odoo's native exporter
against the installed 17.0 registry. Five owners expose 369 messages and now
have one native `i18n/ar.po`; 178 values reuse assembled Odoo Arabic and 191 are
reviewed residuals. `mail_bot_hr`, `odoo_initializer` and `sale_sms` export zero
messages, so adding empty catalogs would create false owners and is prohibited.
The existing Maven package for `sso_user_roles` now carries its existing view
and `i18n/*.po` paths; no second addon or packaging route was introduced.

The first existing-catalog closure covers all 131 empty, fuzzy or corrupt
messages across 25 installed Odoo core addons. Exact non-fuzzy matching against
official Odoo Arabic at the recorded 17.0 and 19.0 revisions supplied eight
values; the remaining 123 were reviewed as clear MSA in those same native
`i18n/ar.po` owners. The review found zero remaining gap, placeholder mismatch
or markup mismatch. Calendar email templates retain the exact current template
structure and contain no obsolete accept/decline routes from their inherited
fuzzy translations.

The two installed Egyptian localization owners are also complete. The official
Egyptian Tax Authority eInvoicing SDK publishes the exact activity-code and
unit-code tables with Arabic descriptions. Exact code plus English-description
matching supplied 432 activity labels and eight unit labels directly from
those authoritative tables. The remaining 216 legal, configuration, status
and unit messages were reviewed in the existing `l10n_eg` and
`l10n_eg_edi_eta` catalogs. The coverage contract records both official URLs,
retrieval date, byte digests and import counts; no downloaded JSON or alternate
catalog is committed or fetched by the build.

Four installed OCA finance owners then closed 602 residual gaps without a new
catalog. Existing assembled Arabic supplied 205 exact values. The compatible
official OCA 18.0 `account_financial_report` catalog supplied 156 more after
exact-msgid, non-fuzzy and placeholder checks; one upstream value that dropped
`%s` was rejected. SEKMET contributors reviewed the remaining 241 values in the owning POs.
The corrupted obsolete history in `account_financial_report` was removed from
that same file, eliminating parser warnings without changing active msgids.

The three installed OCA credit-control owners close the last 383 entries in the
measured empty, fuzzy or corrupt Odoo inventory. Existing assembled Arabic
supplied 101 exact values and SEKMET contributors reviewed 282 residuals in the same native
POs. The matching official `OCA/credit-control` 17.0, 18.0 and 19.0 catalogs
contained no additional compatible Arabic values. Six obsolete blocks were
removed from those owners; every active reviewed entry is now nonempty and
non-fuzzy with placeholder and markup parity. This closes the original 1,772
deduplicated Odoo gap inventory. It does not waive the separate review of
English-equal values or inherited structural wording before runtime acceptance.

That separate Odoo residual review now covers all 32,953 active messages in the
133 message-bearing native catalogs owned by the 136 installed modules. Of the
1,516 values with no Arabic letters, six exact values came from compatible
official Odoo 19.0 Arabic, one reused assembled native Arabic, and 183 visible
labels, messages, help strings, search terms and mail/report wording were
reviewed into clear MSA in 15 existing owners. One inherited invoice-email
template regained the two missing native QWeb name nodes and clearer wording.
The 1,326 values intentionally left non-Arabic are bound by a digest in the
coverage contract and belong only to the explicit exception classes: inactive
module metadata, clinical terminology, user/demo content, names and codes,
URLs/files/brands/acronyms/units, registered scheme or legal names, and
structural markup/code/format examples. Four blank layout suppressions are
intentional. This source review does not replace runtime Odoo import and browser
acceptance of the exact release.

## Guardrail

`python3 tools/check-arabic-localization.py` binds the index to the exact O3 and
OpenMRS assemblies and native catalog paths. For LegacyUI it verifies every
reviewed catalog digest and active-assignment count, the summed 1,717-key
reachability receipt, the absence of alternate Arabic siblings and the absence
of invented catalogs for zero-reachable owners. It also binds Initializer's
parent message-source chain and both native LegacyUI document shells to the one
RTL stylesheet owner. It rejects duplicate
owners and committed Superset generated artifacts, validates interpolation
placeholders and verifies that clinical concept CSV sources contain no Arabic.
While implementation is in progress it reports measured gaps and inherited
locale variants; changing the contract status to `complete` makes every
remaining gap, variant or placeholder mismatch a failure.
