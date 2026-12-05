# Arabic localization ownership

Arabic is implemented inside each active application's native locale domain.
There is no shared Arabic package, translation overlay, runtime merge, fallback
catalog, or localization service. The exact machine-readable coverage index is
[`contracts/arabic-localization-coverage.yaml`](../../contracts/arabic-localization-coverage.yaml);
it records paths, digests, and provenance, never translated values.

## Where Arabic is edited

| Surface | Sole editable native source |
|---|---|
| Portal | Bilingual HTML under `deploy/branding/` |
| Keycloak | `messages/messages_ar.properties` in each active `sekmet` theme slot |
| O3 | One `translations/ar.json` in each assembled MFE |
| OpenMRS location metadata | Canonical English `Location.name` plus one required native Arabic-name attribute on the same Location |
| LegacyUI | The owning OpenMRS/OMOD `messages_ar.properties` bundle |
| Odoo | One `i18n/ar.po` in each installed addon |
| SENAITE/Plone | One Arabic PO for each registered Zope translation domain |
| Superset | `translations/ar/LC_MESSAGES/messages.po` |

Superset's frontend JSON and backend MO files are generated from the PO via its
native `scripts/po2json.sh` (pinned `po2json`) and Babel compilation during the
image build; neither generated artifact is committed. Superset's bootstrap
locale sets document `lang` and `dir` and passes the same direction to Ant
Design's `ConfigProvider` so dialogs, menus, and tables use native RTL layout.

## Language and session behavior

`sekmet-language = en | ar` is the single cross-surface language preference.
The shared `/login` page owns the authentication-journey selector, and the
public `/about` page reuses the same `i18n.js` loader and preference. Once
signed in, the chosen language is fixed for the session and propagates to every
application through its native locale mechanism; changing language requires
coordinated global logout and a new login. Native per-application language
pickers remain hidden:

- **Keycloak:** Login links pass `kc_locale`; the shared login/account theme
  locale adapter hides Keycloak's built-in locale switcher while following
  native `lang` for RTL. Theme CSS is content-addressed through Keycloak's
  `contentHashPattern`.
- **Nginx edge:** Parses the exact hyphenated `sekmet-language` cookie from the
  `Cookie` header (never `$cookie_sekmet_language`) and maps `en` or `ar` to
  `Accept-Language`.
- **O3 and LegacyUI:** O3 omits the change-language extension registration;
  LegacyUI hides its footer locale list, exposes OpenMRS's resolved language
  and `dir=rtl` on its document shells, and mirrors shell alignment in its
  existing customization stylesheet. Initializer preserves the active OpenMRS
  resource-bundle source as parent when registering its metadata message source
  so `Display:<locale>` overrides packaged bundles cleanly.
- **Odoo:** `sso_user_roles` maps `sekmet-language` to `ar_001` or `en_US` at
  OAuth login, hides the user's editable language field, and extends
  `web.webclient_bootstrap` (`html_data`) so `res.lang` drives root `lang` and
  `dir`.
- **SENAITE:** Uses Plone's native `ILanguageSchema.use_request_negotiation`
  with `available_languages = ["en", "ar"]` and `use_cookie_negotiation = False`
  (disabling independent `I18N_LANGUAGE` cookies and omitting the toolbar
  selector). Retained deployments run the idempotent
  `tools/reconcile-senaite-profile.sh` to import `profile-senaite.core:default`
  `plone.app.registry` on drift. Both SENAITE main templates expose Plone's
  resolved `lang` and `is_rtl()` on `<html>`.
- **Superset:** Enables only `en` and `ar`, sets `show_language_picker = False`,
  and maps `Accept-Language` into Flask-AppBuilder's native `session["locale"]`
  through `FLASK_APP_MUTATOR`.
- **Coordinated logout:** Global sign-out initiates Keycloak RP-initiated
  logout, which calls each client's native front-channel logout URI (`iss` and
  `sid`) to clear local sessions without redirect loops. The SEKMET identity
  reconciler projects `frontchannelLogout`, `frontchannel.logout.url`, and
  `post.logout.redirect.uris` into retained Keycloak clients (Clinical returns
  to `/login`; ERP, Laboratory, and Analytics return to their native entry
  points).

## Locations, specialty clinics, and clinical terminology policy

Clinical concepts, OCL terminology, user data, identifiers, codes, URLs,
brands, acronyms, and units remain English by rule and are not translated.

- **Seeded hospital locations:** All 175 seeded OpenMRS Locations (active and
  retired, including `Main Pharmacy` and `Main Store`) live in one rectangular
  Initializer CSV:
  `ozone/ozone/distro/configs/openmrs/initializer_config/locations/sekmet-hospital.csv`.
  Each Location carries a canonical English `Location.name` and one required
  native Arabic-name attribute (`1d61cab9-ebec-453f-b825-972098ab4272`,
  `minOccurs=1`, `maxOccurs=1`, displayed as `Arabic location name` /
  `اسم الموقع بالعربية` via Initializer's `Display:en`/`Display:ar` rows).
  FHIR2 bulk-reads this attribute in Arabic sessions (failing closed if missing
  or duplicated) and rejects FHIR `Location` writes in Arabic locale so
  localized display never overwrites `Location.name`.
- **Specialty clinic names:** Each specialty clinic's Arabic name travels only
  through native carriers: the Location Arabic attribute,
  `Fully specified name:ar` on billable consultation-service concepts in
  `concepts/outpatient-specialty-consultations.csv` (the sole CSV column
  exempted by `clinical_english_only.consultation_service_names`), the
  Appointments `AppointmentServiceAttribute` "Arabic service name"
  (`ad3546ff-2f50-4e23-9c3e-9d15c13d592a`), and Odoo's `name:ar_001` product
  translation.

## Source and wording policy

For every translatable UI string, SEKMET applies a strict provenance order:
(1) the assembled component's shipped Arabic, (2) compatible official upstream
Arabic (such as official Keycloak, Odoo, OCA, Apache Superset, or Egyptian Tax
Authority eInvoicing SDK tables), and (3) clear Modern Standard Arabic (MSA)
written directly in the owning native catalog for residual gaps. No donor
copies, translation overlays, or alternate Arabic locale variants are kept.

### Native catalog coverage summary

| Surface | Native catalogs / scope | Coverage status |
|---|---|---|
| Portal | 7 bilingual HTML owners (`login`, `launcher`, `about`, `legal_sources`, branded errors) via shared `i18n.js` | Complete English/Arabic text-node parity |
| Keycloak 26.4.5 | Custom `sekmet` login (3 SEKMET overrides) and account themes inheriting official Arabic parents (438 + 187 keys) | Complete, zero duplicated parent keys |
| OpenMRS O3 | 49 assembled MFE `ar.json` catalogs + shared framework catalog (4,360 messages; 50 digest-bound non-Arabic exceptions) | Complete, exact key and placeholder parity |
| OpenMRS LegacyUI | 15 reachable `messages_ar.properties` bundles across the 35-OMOD assembly (1,717 reachable keys; 3 brand/structural exceptions) | Complete; zero-reachable bundles omit empty siblings |
| Odoo 17 | 133 message-bearing `i18n/ar.po` catalogs across 137 installed addons (32,953 messages, including OCA finance/credit-control and ETA SDK tables; 1,326 digest-bound non-Arabic exceptions) | Complete, nonempty, non-fuzzy, placeholder-safe |
| SENAITE / Plone | All 4 message-bearing Zope domains (`senaite.core` 1,710, `plone` 200, `senaite.impress` 79, `senaite.monkeypatches` 2; 15 exceptions) | Complete; zero-message domains omit false owners |
| Apache Superset 4.0.1 | Single `messages.po` (3,845 messages; 24 digest-bound non-Arabic exceptions) compiled to JSON/MO at build time | Complete, nonempty, non-fuzzy, markup-safe |

## Guardrail

`python3 tools/check-arabic-localization.py` validates the coverage index
against the exact O3, OpenMRS, Odoo, SENAITE, Superset, Keycloak, and Portal
assemblies. It verifies catalog digests, active-assignment counts, LegacyUI's
1,717-key reachability receipt, Initializer's parent message-source chain,
LegacyUI/SENAITE/Odoo/Superset RTL wiring, rectangular location CSVs, absence
of duplicate owners or committed Superset generated artifacts, interpolation
placeholder parity, and the English-only rule for clinical concept CSVs. Any
missing translation, unauthorized non-Arabic exception, locale variant, or
placeholder mismatch fails CI.
