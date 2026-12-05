import importlib.util
import io
import re
import json
import os
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace


SPEC = importlib.util.spec_from_file_location("authority", Path(__file__).with_name("authority.py"))
authority = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
sys.modules[SPEC.name] = authority
SPEC.loader.exec_module(authority)


class AuthorityPolicyTest(unittest.TestCase):
    def test_browser_and_service_keycloak_urls_stay_separate(self):
        settings = authority.Settings(
            keycloak_url="http://keycloak:8080",
            keycloak_public_url="https://sekmet-auth.example.org",
            public_url="https://sekmet.example.org",
            client_id="sekmet-authority",
            client_secret="secret",
        )
        self.assertEqual("http://keycloak:8080/realms/sekmet", settings.realm_url)
        self.assertEqual(
            "https://sekmet-auth.example.org/realms/sekmet",
            settings.public_realm_url,
        )

    def test_delegation_signature_matches_keycloak_contract_vector(self):
        value = authority.delegation_header(
            "test-secret-123", "operator-42", "22222222-2222-4222-8222-222222222222",
            "PUT", "http://keycloak:8080/admin/realms/sekmet/users/user-7?exact=true",
            timestamp=1760000000, nonce="11111111-1111-4111-8111-111111111111",
        )
        self.assertEqual(
            "v1.1760000000.11111111-1111-4111-8111-111111111111."
            "22222222-2222-4222-8222-222222222222.b3BlcmF0b3ItNDI."
            "8K-BKIfHd_i4JXtrULXX57d5Uw3KYVdM4DfohpkmtfU", value,
        )

    def test_admin_writes_have_fresh_signed_nonce_and_reads_and_oauth_do_not(self):
        settings = authority.Settings("http://keycloak:8080", "https://auth.example",
                                      "https://hospital.example", "sekmet-authority", "test-secret-123")
        client = authority.Keycloak(settings)
        client.service_token = lambda: "service-token"
        requests = []

        def request(method, url, **kwargs):
            requests.append((method, url, kwargs))
            return 200, {}, {}

        client._request = request
        delegated = authority.DELEGATION.set(("operator-42", "22222222-2222-4222-8222-222222222222"))
        try:
            client.admin("GET", "/users/user-7")
            client.admin("PUT", "/users/user-7", body={"enabled": False})
            client.admin("DELETE", "/users/user-7/groups/group-1")
            client.exchange_code("code")
        finally:
            authority.DELEGATION.reset(delegated)
        self.assertIsNone(requests[0][2]["extra_headers"])
        self.assertNotIn("extra_headers", requests[3][2])
        first = requests[1][2]["extra_headers"]["X-Sekmet-Delegation"].split(".")
        second = requests[2][2]["extra_headers"]["X-Sekmet-Delegation"].split(".")
        self.assertEqual("v1", first[0])
        self.assertEqual(first[3], second[3])
        self.assertNotEqual(first[2], second[2])
        self.assertEqual("b3BlcmF0b3ItNDI", first[4])
        self.assertIsNone(authority.DELEGATION.get())

    def test_admin_write_without_delegated_request_fails_closed(self):
        client = authority.Keycloak(authority.Settings(
            "http://keycloak:8080", "https://auth.example", "https://hospital.example",
            "sekmet-authority", "test-secret-123"))
        client.service_token = lambda: "service-token"
        with self.assertRaisesRegex(authority.AuthorityError, "delegated IAM actor is unavailable"):
            client.admin("PUT", "/users/user-7", body={"enabled": False})

    def test_role_union_is_exact_and_deterministic(self):
        groups = [
            {"clientRoles": {"clinical": ["Doctor", "Prescriber"]}},
            {"clientRoles": {"clinical": ["Doctor"], "lab": ["Analyst"]}},
        ]
        self.assertEqual(
            {"clinical": ["Doctor", "Prescriber"], "lab": ["Analyst"]},
            authority.compile_role_union(groups),
        )

    def test_only_explicit_true_is_assignable(self):
        self.assertTrue(authority.assignable({"attributes": {"sekmet.assignable": ["true"]}}))
        self.assertFalse(authority.assignable({"attributes": {"sekmet.assignable": ["false"]}}))
        self.assertFalse(authority.assignable({}))

    def test_service_and_protected_profile_users_are_rejected(self):
        os.environ["SEKMET_PROTECTED_USERNAMES"] = "sekmet-50"
        self.assertTrue(authority.protected_user({"username": "service-account-x"}, []))
        self.assertTrue(authority.protected_user({"username": "sekmet-50"}, []))
        self.assertTrue(authority.protected_user({"username": "ordinary"}, [{"path": "/sekmet/protected-profiles/admin"}]))
        self.assertFalse(authority.protected_user({"username": "ordinary"}, [{"path": "/sekmet/system-collections/doctor"}]))

    def test_managed_groups_resolve_only_exact_authorized_branches(self):
        client = object.__new__(authority.Keycloak)
        calls = []

        def admin(method, path, **_kwargs):
            calls.append((method, path))
            if "search=system-collections" in path:
                return 200, [{"id": "system", "name": "system-collections", "path": "/sekmet/system-collections"}], {}
            if "search=local-access-models" in path:
                return 200, [{"id": "local", "name": "local-access-models", "path": "/sekmet/local-access-models"}], {}
            if path.startswith("/groups/system/children"):
                return 200, [{"id": "radiology", "name": "radiology-technician"}], {}
            raise AssertionError(f"unexpected admin request: {method} {path}")

        client.admin = admin
        branch = {"id": "local", "name": "local-access-models", "path": "/sekmet/local-access-models"}
        self.assertEqual(([{"id": "radiology", "name": "radiology-technician"}], branch), client.managed_groups())
        self.assertFalse(any(path.startswith("/groups/sekmet/children") for _, path in calls))
        # Saved combinations are attributes on the branch, so it is never enumerated.
        self.assertFalse(any(path.startswith("/groups/local/children") for _, path in calls))

    def catalogue(self):
        return authority.IAMCatalogue(Path(__file__).resolve().parents[2] / "contracts/sekmet-iam")

    def staff_group(self, name):
        group = {"id": name, "name": name, "attributes": {"sekmet.kind": ["supplied"], "sekmet.assignable": ["true"]}}
        group["clientRoles"] = self.catalogue().group_roles(group)
        return group

    def handler(self, language="en"):
        handler = object.__new__(authority.AuthorityHandler)
        handler.path = f"/authority/users/new?lang={language}"
        handler.headers = {"Accept-Language": "en"}
        handler.catalogue = self.catalogue()
        return handler

    def test_picker_groups_each_choice_once_and_keeps_restricted_roles_out(self):
        groups = [self.staff_group(name) for name in self.catalogue().collections]
        models = {"saved": {"name": "Doctor + Analytics Viewer", "collections": ["analytics-viewer", "doctor"]}}
        class Picker(HTMLParser):
            def __init__(self):
                super().__init__()
                self.domain = None
                self.choices = {}
                self.toggles = set()
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "fieldset": self.domain = attrs.get("data-role-domain")
                if tag == "input" and "data-select-all" in attrs:
                    self.toggles.add(self.domain)
                    assert "name" not in attrs
                if tag == "input" and attrs.get("name") == "group":
                    assert attrs["value"] not in self.choices
                    self.choices[attrs["value"]] = (self.domain, "checked" in attrs)
        markup = self.handler()._choices(groups, models, selected={"doctor", "model:saved"})
        picker = Picker()
        picker.feed(markup)
        self.assertEqual(len(self.catalogue().collections) + 1, len(picker.choices))
        self.assertEqual(("openmrs", True), picker.choices["doctor"])
        self.assertEqual(("openmrs", False), picker.choices["pharmacist"])
        self.assertEqual(("saved", True), picker.choices["model:saved"])
        self.assertEqual(set(authority.APPLICATION_LABELS) | {"saved"}, picker.toggles)
        self.assertIn("Finance, pharmacy and stores", markup)
        self.assertNotIn("System Developer", picker.choices)
        self.assertNotIn('value="Admin"', markup)

    def test_arabic_language_switch_preserves_identifiers_and_employee_text(self):
        handler = self.handler("ar")
        models = {"login-username-doctor": {"name": "Login Username Doctor", "collections": ["doctor"]}}
        document = []
        handler._send = lambda status, body, **kwargs: document.append((status, body, kwargs))
        handler._page("Create login", handler._choices([self.staff_group("doctor")], models))
        self.assertIn('lang="ar" dir="rtl"', document[0][1])
        self.assertIn("الرعاية السريرية", document[0][1])
        self.assertIn("تحديد جميع أدوار هذا القسم", document[0][1])
        self.assertIn("Login Username Doctor", document[0][1])
        self.assertIn('name="group" value="doctor"', document[0][1])
        self.assertIn("?lang=en", document[0][1])
        self.assertTrue(document[0][2]["nonce"])
        handler.path = "/authority/"
        handler.headers = {"Accept-Language": "en", "Cookie": "sekmet-language=ar"}
        self.assertEqual("ar", handler._language())

    def test_saved_union_rejects_stale_native_grants(self):
        catalogue = self.catalogue()
        union = catalogue.collection_roles(["doctor", "analytics-viewer"])
        self.assertEqual({"sekmet-clinical", "sekmet-analytics", "sekmet-pacs"}, set(union))
        doctor = self.staff_group("doctor")
        self.assertIn("doctor", catalogue.approved([doctor]))
        doctor["clientRoles"]["sekmet-clinical"].append("System Developer")
        with self.assertRaisesRegex(authority.AuthorityError, "differs"):
            catalogue.approved([doctor])

    def test_saved_combination_storage_round_trips_and_rejects_damage(self):
        branch = {"id": "local", "attributes": {"sekmet.managed": ["true"]}}
        self.assertEqual({}, authority.decode_models(branch))
        branch["attributes"]["sekmet.model.front-desk"] = [
            json.dumps({"name": "Front desk", "collections": ["registration-clerk"]})
        ]
        self.assertEqual(
            {"front-desk": {"name": "Front desk", "collections": ["registration-clerk"]}},
            authority.decode_models(branch),
        )
        for damaged in ("{}", '{"name": "x", "collections": []}', "not json"):
            branch["attributes"]["sekmet.model.front-desk"] = [damaged]
            with self.assertRaises(authority.AuthorityError):
                authority.decode_models(branch)
        self.assertEqual("front-desk", authority.model_slug("  Front   Desk!! "))
        with self.assertRaises(authority.AuthorityError):
            authority.model_slug("!!!")

    def test_doctor_requires_live_native_provider_classification(self):
        catalogue = self.catalogue()
        roles = self.staff_group("doctor")["clientRoles"]
        attrs = authority.onboarding_attributes(roles, catalogue)
        native = next(item for item in catalogue.native["openmrs"]["providerRoleClassification"]["containers"] if item["name"] == "Prescribing Clinician")
        self.assertEqual([native["uuid"]], attrs["provider_role_uuid"])
        self.assertEqual(["true"], attrs["provider"])
        native["retired"] = True
        with self.assertRaisesRegex(authority.AuthorityError, "absent or ambiguous"):
            authority.onboarding_attributes(roles, catalogue)

    def test_physician_specialities_use_native_catalogue_and_do_not_grant_roles(self):
        catalogue = self.catalogue()
        doctor = self.staff_group("doctor")["clientRoles"]
        by_name = {item["name"]: item["uuid"] for item in catalogue.specialities.values()}
        selected = authority.speciality_attributes(
            doctor, catalogue, by_name["Internal Medicine"], [by_name["Cardiology"]], new_account=True,
        )
        self.assertEqual([by_name["Internal Medicine"]], selected["primary_speciality"])
        self.assertEqual([by_name["Cardiology"]], selected["additional_specialities"])
        with self.assertRaisesRegex(authority.AuthorityError, "choose a primary"):
            authority.speciality_attributes(doctor, catalogue, "", [], new_account=True)
        with self.assertRaisesRegex(authority.AuthorityError, "invalid"):
            authority.speciality_attributes(doctor, catalogue, by_name["Internal Medicine"], ["unknown"])

    def test_radiologist_only_speciality_is_radiology(self):
        catalogue = self.catalogue()
        roles = self.staff_group("radiologist")["clientRoles"]
        by_name = {item["name"]: item["uuid"] for item in catalogue.specialities.values()}
        self.assertEqual(
            [by_name["Radiology"]],
            authority.speciality_attributes(roles, catalogue, by_name["Radiology"], [],
                                           new_account=True)["primary_speciality"],
        )
        with self.assertRaisesRegex(authority.AuthorityError, "Radiology"):
            authority.speciality_attributes(roles, catalogue, by_name["Internal Medicine"], [])

    def test_readback_rejects_missing_link_and_unexpected_native_access(self):
        catalogue = self.catalogue()
        roles = self.staff_group("doctor")["clientRoles"]
        client = object.__new__(authority.Keycloak)
        user = {"enabled": False, "attributes": {"gender": ["O"], "provider": ["true"]}}
        client.admin = lambda *_args, **_kwargs: (200, user, {})
        client.memberships = lambda _id: [{"id": "doctor"}]
        client.effective_client_roles = lambda _id: roles
        with self.assertRaisesRegex(authority.AuthorityError, "onboarding"):
            client.verify_assignments("person", {"doctor"}, roles, catalogue,
                                      "outpatient", "doctor/openmrs/appointments")
        user["attributes"].update(authority.onboarding_attributes(roles, catalogue))
        user["attributes"].update({authority.DEPARTMENT_ATTRIBUTE: ["outpatient"],
                                   authority.WORKPLACE_ATTRIBUTE: ["doctor/openmrs/appointments"]})
        self.assertIs(user, client.verify_assignments("person", {"doctor"}, roles, catalogue,
                                                      "outpatient", "doctor/openmrs/appointments"))
        client.effective_client_roles = lambda _id: {**roles, "sekmet-analytics": ["Admin"]}
        with self.assertRaisesRegex(authority.AuthorityError, "readback"):
            client.verify_assignments("person", {"doctor"}, roles, catalogue,
                                      "outpatient", "doctor/openmrs/appointments")

    def test_reassignment_clears_prescriber_link_preserving_other_attributes(self):
        client = object.__new__(authority.Keycloak)
        user = {"attributes": {"gender": ["F"], "other": ["retained"], "provider_role_uuid": ["old"]}}
        writes = []
        def admin(method, _path, **kwargs):
            if method == "PUT": writes.append(kwargs["body"])
            return 200, user, {}
        client.admin = admin
        client.set_onboarding("person", self.staff_group("nurse")["clientRoles"], self.catalogue(),
                              "outpatient", "nurse/openmrs/service-queues")
        self.assertNotIn("provider_role_uuid", writes[0]["attributes"])
        self.assertEqual(["F"], writes[0]["attributes"]["gender"])
        self.assertEqual(["retained"], writes[0]["attributes"]["other"])
        for name in ("registration-clerk", "lab-technician", "analytics-viewer"):
            self.assertEqual({"provider": ["false"]}, authority.onboarding_attributes(self.staff_group(name)["clientRoles"], self.catalogue()))

    def test_both_protected_usernames_remain_protected_without_memberships(self):
        for username in ("sekmettest", "sekmet-50"):
            self.assertTrue(authority.protected_user({"username": username}, []))

    def reconciler(self):
        spec = importlib.util.spec_from_file_location("authority_reconciler", Path(__file__).resolve().parents[2] / "tools/reconcile-sekmet-authority.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_retained_saved_union_becomes_a_named_list_and_its_group_is_removed(self):
        reconciler = self.reconciler()
        branch = {"id": "local", "attributes": {"sekmet.managed": ["true"]}}
        local = {"id": "saved", "name": "Doctor + Analytics Viewer", "attributes": {"sekmet.collection.ids": ["doctor,analytics-viewer"]}}
        children = [local]
        calls = []

        class FakeAdmin:
            def admin(self, method, path, body=None, expected=(200,)):
                calls.append((method, path))
                if method == "GET" and path.startswith("/groups/local/children"):
                    return list(children), {}
                if method == "DELETE":
                    children.clear()
                    return None, {}
                if method == "PUT":
                    branch["attributes"] = body["attributes"]
                    return None, {}
                if method == "GET" and path == "/groups/local":
                    return branch, {}
                raise AssertionError(f"unexpected call: {method} {path}")

        supplied = [self.staff_group("doctor"), self.staff_group("analytics-viewer")]
        result = reconciler.migrate_local_models(FakeAdmin(), branch, supplied)
        self.assertEqual(
            {"doctor-analytics-viewer": {"name": "Doctor + Analytics Viewer", "collections": ["analytics-viewer", "doctor"]}},
            authority.decode_models(result),
        )
        self.assertIn(("DELETE", "/groups/saved"), calls)
        self.assertEqual([], children, "a saved combination must not remain a Keycloak group")

    def test_reconciliation_does_not_erase_saved_combinations(self):
        """The branch carries the saved lists; the reconciler must not clobber them.

        Branch attributes were replaced wholesale on every run, so the first
        reconciliation migrated the groups into entries and the second erased
        every one of them.
        """
        reconciler = self.reconciler()
        stored = {
            "sekmet.managed": ["true"],
            "sekmet.model.doctor-analytics": [json.dumps({"name": "Doctor + Analytics", "collections": ["analytics-viewer", "doctor"]})],
        }
        written = {}

        class FakeAdmin:
            def admin(self, method, path, body=None, expected=(200,)):
                if method == "GET" and path.startswith("/groups/root/children"):
                    return [{"id": "local", "name": "local-access-models", "attributes": dict(stored)}], {}
                if method == "PUT" and path == "/groups/local":
                    written.update(body["attributes"])
                    return None, {}
                raise AssertionError(f"unexpected call: {method} {path}")

        result = reconciler.ensure_child(
            FakeAdmin(),
            "root",
            {"name": "local-access-models", "attributes": {"sekmet.managed": ["true"]}},
            preserve_prefixes=(reconciler.MODEL_ATTRIBUTE_PREFIX,),
        )
        self.assertIn("sekmet.model.doctor-analytics", written, "a reconciliation must not erase saved combinations")
        self.assertEqual(stored["sekmet.model.doctor-analytics"], written["sekmet.model.doctor-analytics"])
        self.assertEqual(["true"], written["sekmet.managed"])
        self.assertIn("sekmet.model.doctor-analytics", result["attributes"])

    def test_reconciliation_still_replaces_the_attributes_it_owns(self):
        reconciler = self.reconciler()
        written = {}

        class FakeAdmin:
            def admin(self, method, path, body=None, expected=(200,)):
                if method == "GET" and path.startswith("/groups/root/children"):
                    return [{"id": "doctor", "name": "doctor", "attributes": {"sekmet.label.en": ["Stale"], "sekmet.gone": ["yes"]}}], {}
                if method == "PUT" and path == "/groups/doctor":
                    written.update(body["attributes"])
                    return None, {}
                raise AssertionError(f"unexpected call: {method} {path}")

        reconciler.ensure_child(FakeAdmin(), "root", {"name": "doctor", "attributes": {"sekmet.label.en": ["Doctor"]}})
        self.assertEqual({"sekmet.label.en": ["Doctor"]}, written, "declared attributes are replaced, not merged")

    def test_a_retired_collection_is_folded_into_its_successor(self):
        """A retained Pharmacy Counter group becomes Pharmacist (HIS-0025-D-34).

        The portal refuses a supplied group the catalogue does not declare, so
        the retired group must not survive: its members join Pharmacist, a desk
        chosen under the old job moves with them, and saved combinations that
        named it name Pharmacist instead.
        """
        reconciler = self.reconciler()
        children = [{"id": "counter", "name": "pharmacy-counter"}, {"id": "ph", "name": "pharmacist"}]
        users = {"u1": {"id": "u1", "attributes": {"sekmet.workplace": ["pharmacy-counter/odoo/point-of-sale"]}}}
        joined = []

        class FakeAdmin:
            def admin(self, method, path, body=None, expected=(200,)):
                if method == "GET" and path.startswith("/groups/system/children"):
                    return list(children), {}
                if method == "GET" and path.startswith("/groups/counter/members"):
                    return [{"id": "u1"}], {}
                if method == "PUT" and path.startswith("/users/u1/groups/"):
                    joined.append(path.rsplit("/", 1)[-1])
                    return None, {}
                if method == "GET" and path == "/users/u1":
                    return json.loads(json.dumps(users["u1"])), {}
                if method == "PUT" and path == "/users/u1":
                    users["u1"] = body
                    return None, {}
                if method == "DELETE" and path == "/groups/counter":
                    children.remove(children[0])
                    return None, {}
                raise AssertionError(f"unexpected call: {method} {path}")

        reconciler.retire_collections(FakeAdmin(), {"id": "system"}, [{"id": "ph", "name": "pharmacist"}])
        self.assertEqual(["ph"], joined)
        self.assertEqual(["pharmacist/odoo/point-of-sale"], users["u1"]["attributes"]["sekmet.workplace"])
        self.assertEqual(["pharmacist"], [group["name"] for group in children])

        branch = {"id": "local", "attributes": {
            "sekmet.model.counter-cashier": [json.dumps({"name": "Counter + Cashier", "collections": ["billing-cashier", "pharmacy-counter"]})],
        }}

        class BranchAdmin:
            def admin(self, method, path, body=None, expected=(200,)):
                if method == "GET" and path.startswith("/groups/local/children"):
                    return [], {}
                if method == "PUT" and path == "/groups/local":
                    branch["attributes"] = body["attributes"]
                    return None, {}
                if method == "GET" and path == "/groups/local":
                    return branch, {}
                raise AssertionError(f"unexpected call: {method} {path}")

        result = reconciler.migrate_local_models(BranchAdmin(), branch, [self.staff_group("pharmacist")])
        self.assertEqual(["billing-cashier", "pharmacist"], authority.decode_models(result)["counter-cashier"]["collections"])

    def test_retained_saved_union_with_an_unavailable_source_fails_closed(self):
        reconciler = self.reconciler()
        branch = {"id": "local", "attributes": {}}
        invalid = {"id": "unknown", "name": "Invalid", "attributes": {"sekmet.collection.ids": ["retired"]}}

        class FakeAdmin:
            def admin(self, method, path, body=None, expected=(200,)):
                if method == "GET" and path.startswith("/groups/local/children"):
                    return [invalid], {}
                raise AssertionError(f"unexpected call: {method} {path}")

        with self.assertRaisesRegex(reconciler.ReconcileError, "unavailable"):
            reconciler.migrate_local_models(FakeAdmin(), branch, [self.staff_group("doctor")])

    def test_operator_admission_policy(self):
        handler = self.handler()
        pages = []
        handler._page = lambda title, content, status=200, **kwargs: pages.append((title, content, status))

        handler._session = lambda: {"sub": "operator-1", "roles": [authority.ADMINISTRATOR], "clinical_roles": []}
        self.assertIsNotNone(handler._operator())
        self.assertEqual([], pages)

        handler._session = lambda: {"sub": "operator-1", "roles": [authority.CLERK], "clinical_roles": ["Hospital Administrator"]}
        self.assertIsNotNone(handler._operator())
        self.assertEqual([], pages)

        handler._session = lambda: {"sub": "operator-1", "roles": [], "clinical_roles": ["System Developer"]}
        self.assertIsNotNone(handler._operator())
        self.assertEqual([], pages)

        handler._session = lambda: {"sub": "operator-1", "roles": [authority.CLERK], "clinical_roles": ["Doctor"]}
        self.assertIsNotNone(handler._operator())

        handler._session = lambda: {"sub": "operator-1", "roles": [], "clinical_roles": []}
        self.assertIsNone(handler._operator())
        self.assertEqual(403, pages[-1][2])

    def test_an_unfinished_login_is_sent_back_to_sign_in(self):
        """A pending OAuth state is not a signed-in operator.

        /authority/login stores a state-only session before Keycloak answers. When
        that login is abandoned the cookie stayed, and every /authority/ page
        answered 403 "Access denied" until the person logged out explicitly.
        """
        handler = self.handler()
        pages, redirects = [], []
        handler._page = lambda title, content, status=200, **kwargs: pages.append(status)
        handler._redirect = lambda location, **kwargs: redirects.append(location)
        handler._session = lambda: {"state": "pending-login"}
        self.assertIsNone(handler._operator())
        self.assertIsNone(handler._viewer())
        self.assertEqual(["/authority/login", "/authority/login"], redirects)
        self.assertEqual([], pages)

    def test_oidc_callback_rejects_missing_human_subject(self):
        handler = self.handler()
        handler.path = "/authority/oauth/callback?state=expected&code=code"
        handler._session = lambda: {"state": "expected"}
        handler.keycloak = SimpleNamespace(
            exchange_code=lambda _code: {"access_token": "access-token"},
            introspect=lambda _token: {"active": True, "preferred_username": "operator"},
        )
        errors = []
        handler._render_error = lambda exc: errors.append(str(exc))
        handler.sessions = SimpleNamespace(create=lambda _value: self.fail("missing sub must not create a session"))
        handler.do_GET()
        self.assertEqual(["delegated IAM actor is unavailable"], errors)

    def test_post_refreshes_human_roles_and_rejects_revocation_before_write(self):
        handler = self.handler()
        handler.path = "/authority/models"
        operator = {"sub": "operator-42", "username": "operator", "csrf": "valid-token",
                    "roles": [authority.ADMINISTRATOR], "clinical_roles": []}
        handler._operator = lambda: operator
        handler._form = lambda: {"csrf": ["valid-token"]}
        handler.settings = SimpleNamespace(client_id="sekmet-authority")
        calls = []

        def admin(method, path, **_kwargs):
            calls.append((method, path))
            return 200, {"id": "operator-42", "username": "operator", "enabled": True}, {}

        handler.keycloak = SimpleNamespace(admin=admin, effective_client_roles=lambda _sub: {})
        errors = []
        handler._render_error = lambda exc, values=None: errors.append((str(exc), authority.DELEGATION.get()))
        handler.do_POST()
        self.assertEqual([("GET", "/users/operator-42")], calls)
        self.assertIn("does not permit", errors[0][0])
        self.assertEqual("operator-42", errors[0][1][0])
        self.assertIsNone(authority.DELEGATION.get())

        handler.keycloak = SimpleNamespace(
            admin=lambda method, path, **_kwargs: (200, {"id": "operator-42", "enabled": False}, {}),
            effective_client_roles=lambda _sub: {"sekmet-authority": [authority.ADMINISTRATOR]},
        )
        handler.do_POST()
        self.assertIn("disabled or unavailable", errors[-1][0])

    def launcher_handler(self, client_roles, host="sekmet.example.org", *, held=None,
                         workplace="", department="", username="person"):
        handler = self.handler()
        handler.settings = SimpleNamespace(client_id="sekmet-authority")
        handler.apps_document = ("<main><!-- sekmet-staff-summary --><!-- sekmet-app-cards -->"
                                 "<section data-section=\"workplaces\"><!-- sekmet-workplace-cards --></section>"
                                 "</main><script></script>")
        handler.headers = {"Accept-Language": "en", "Host": host}
        handler._viewer = lambda: {"username": "person"}
        catalogue = handler.catalogue
        if held is None:
            held = set()
            for collection in catalogue.access["collections"]:
                if collection.get("status") != "active" or collection.get("assignable") is not True:
                    continue
                projected = catalogue.collection_roles([collection["id"]])
                if projected and all(set(names).issubset(client_roles.get(client, []))
                                     for client, names in projected.items()):
                    held.add(collection["id"])
        groups = [self.staff_group(name) for name in sorted(held)]
        user = {"id": "person-id", "username": username, "attributes": {
            authority.DEPARTMENT_ATTRIBUTE: [department] if department else [],
            authority.WORKPLACE_ATTRIBUTE: [workplace] if workplace else [],
        }}
        def admin(method, path):
            if method == "GET" and path.startswith("/users?"):
                return 200, [{"id": "person-id"}], {}
            if method == "GET" and path == "/users/person-id":
                return 200, user, {}
            raise AssertionError((method, path))
        handler.keycloak = SimpleNamespace(
            admin=admin,
            managed_groups=lambda: (groups, {"id": "local", "attributes": {}}),
            memberships=lambda _id: groups,
            effective_client_roles=lambda _id: client_roles,
        )
        rendered = []
        handler._send = lambda status, body, **kwargs: rendered.append((status, body))
        handler._apps()
        return rendered[0][1]

    def test_launcher_shows_only_the_applications_a_collection_grants(self):
        """The storekeeper works in one application and is shown one door."""
        body = self.launcher_handler({"sekmet-erp": ["Storekeeper"]})
        self.assertIn("SEKMET ERP", body)
        for absent in ("SEKMET Clinical", "SEKMET Laboratory", "SEKMET Analytics", "SEKMET IAM"):
            self.assertNotIn(absent, body)

    def test_launcher_shows_every_application_a_cross_application_collection_grants(self):
        body = self.launcher_handler({
            "sekmet-clinical": ["Organizational: Pharmacist"],
            "sekmet-erp": ["Pharmacist"],
        })
        self.assertIn("SEKMET Clinical", body)
        self.assertIn("SEKMET ERP", body)
        self.assertNotIn("SEKMET Laboratory", body)

    def test_launcher_joins_on_the_client_id_not_the_public_client_label(self):
        """`lab` is a label; the real client is `sekmet-laboratory`."""
        self.assertIn("SEKMET Laboratory", self.launcher_handler({"sekmet-laboratory": ["LabManager"]}))
        self.assertNotIn("SEKMET Laboratory", self.launcher_handler({"lab": ["LabManager"]}))

    def test_launcher_shows_the_full_union_profile_every_card(self):
        """sekmet-50 sees everything as a consequence of the rule, not a branch."""
        # Real projected roles, not a synthetic placeholder: the IAM card is
        # admission-gated, and an invented role name cannot satisfy the rule the
        # portal actually enforces.
        catalogue = self.catalogue()
        every: dict[str, list[str]] = {}
        for collection in catalogue.access["collections"]:
            if collection.get("assignable") is not True or collection.get("status") != "active":
                continue
            for client, names in catalogue.collection_roles([collection["id"]]).items():
                every.setdefault(client, []).extend(names)
        body = self.launcher_handler(every)
        for title in ("SEKMET Clinical", "SEKMET ERP", "SEKMET Laboratory",
                      "SEKMET Analytics", "SEKMET Radiology", "SEKMET IAM"):
            self.assertIn(title, body)

    def test_application_card_is_the_front_door_not_a_workplace(self):
        """The Clinical card opens the application root even for a pharmacist.

        An application card means "open this application" and must be the same
        door for everyone. Resolving pathByRole here made the generic Clinical
        card open dispensing for anyone holding Pharmacist, including the
        hospital administrator, which is what the workplace card is for.
        """
        body = self.launcher_handler({
            "sekmet-clinical": ["Organizational: Pharmacist"],
            "sekmet-erp": ["Pharmacist"],
        })
        cards = body.split('data-section="workplaces"')
        application_region = cards[0]
        self.assertIn("SEKMET Clinical", application_region)
        self.assertNotIn("/openmrs/spa/dispensing", application_region)
        self.assertIn("/openmrs/spa/dispensing", cards[1])

    def test_launcher_opens_the_pharmacist_in_dispensing(self):
        """A pharmacist works in dispensing, not on the clinical home screen.

        Dispensing is a top-level O3 route, so the home app's
        defaultDashboardPerRole cannot reach it - that key resolves a dashboard
        name inside the home slot and prepends /home/.
        """
        # The complete Pharmacist collection, which projects into both clients.
        # An earlier version of this test supplied only the clinical half, so no
        # workplace card rendered at all and it passed on the application card's
        # href instead - it was asserting the defect it was meant to prevent.
        body = self.launcher_handler({
            "sekmet-clinical": ["Organizational: Pharmacist"],
            "sekmet-erp": ["Pharmacist"],
        })
        workplaces = body.split('data-section="workplaces"')[1]
        self.assertIn("/openmrs/spa/dispensing", workplaces)

    def test_launcher_opens_other_clinical_roles_at_the_application_root(self):
        """Only a role with a declared workplace path is sent past the root."""
        body = self.launcher_handler({"sekmet-clinical": ["Organizational: Nurse"]})
        self.assertNotIn("/openmrs/spa/dispensing", body)
        self.assertIn("SEKMET Clinical", body)

    def test_workplaces_name_each_role_the_person_holds(self):
        """A pharmacist is shown their workplace by role name, not by application."""
        body = self.launcher_handler({
            "sekmet-clinical": ["Organizational: Pharmacist"],
            "sekmet-erp": ["Pharmacist"],
        })
        self.assertIn('data-workplace="pharmacist/openmrs/dispensing"', body)
        self.assertIn("Pharmacist", body)
        self.assertIn("/openmrs/spa/dispensing", body)

    def test_a_cross_application_collection_opens_both_its_workplaces(self):
        """A clinical administrator works in O3 and in IAM, so both appear.

        Declaring one workplace for a collection whose grant spans two systems
        leaves its holder with no door into the other. That regression shipped
        once already and is why the contract holds a list.
        """
        body = self.launcher_handler({
            "sekmet-clinical": ["Hospital Administrator"],
            "sekmet-authority": ["Authority Clerk"],
        })
        workplaces = body.split('data-section="workplaces"')[1]
        self.assertEqual(2, workplaces.count('data-workplace="clinical-administrator/'))
        self.assertIn("/openmrs/spa/home", workplaces)
        self.assertIn("/authority/", workplaces)

    def test_the_pharmacist_is_one_job_across_dispensing_and_the_counter(self):
        """One pharmacist dispenses, sells at the counter and moves stock.

        HIS-0025-D-34 merged the former Pharmacy Counter into Pharmacist, so the
        one collection opens O3 dispensing and the ERP till and transfers, and
        no separate counter job remains to assign.
        """
        self.assertNotIn("pharmacy-counter", self.catalogue().collections)
        body = self.launcher_handler({
            "sekmet-clinical": ["Organizational: Pharmacist"],
            "sekmet-erp": ["Pharmacist"],
        })
        workplaces = body.split('data-section="workplaces"')[1]
        self.assertIn('data-workplace="pharmacist/openmrs/dispensing"', workplaces)
        self.assertIn("point_of_sale.action_pos_config_kanban", workplaces)
        self.assertIn("stock.action_picking_tree_all", workplaces)

    def test_workplaces_omit_a_collection_the_person_does_not_hold(self):
        """Holding one collection never reveals another as a workplace."""
        body = self.launcher_handler({"sekmet-erp": ["Storekeeper"]})
        self.assertIn('data-workplace="storekeeper/', body)
        for absent in ("pharmacist", "doctor", "lab-manager"):
            self.assertNotIn(f'data-workplace="{absent}/', body)

    def test_workplaces_show_the_full_union_profile_every_role(self):
        """sekmet-50 can click every workplace, which is what makes it testable."""
        catalogue = self.catalogue()
        every: dict[str, list[str]] = {}
        for collection in catalogue.access["collections"]:
            if collection.get("assignable") is not True or collection.get("status") != "active":
                continue
            for client, names in catalogue.collection_roles([collection["id"]]).items():
                every.setdefault(client, []).extend(names)
        body = self.launcher_handler(every, held=set(catalogue.collections))
        assignable = [c["id"] for c in catalogue.access["collections"]
                      if c.get("assignable") is True and c.get("status") == "active"]
        for collection_id in assignable:
            self.assertIn(f'data-workplace="{collection_id}/', body)

    def test_launcher_shows_a_protected_profile_the_collections_its_roles_realize(self):
        """D221: sekmet-50 and sekmettest hold their union as direct roles.

        The seed grants each protected profile the union of every active
        hospital collection as client roles and joins no collection group, so
        exact group membership alone showed both an empty launcher.
        """
        catalogue = self.catalogue()
        every: dict[str, list[str]] = {}
        assignable = []
        for collection in catalogue.access["collections"]:
            if collection.get("assignable") is not True or collection.get("status") != "active":
                continue
            projected = catalogue.collection_roles([collection["id"]])
            for client, names in projected.items():
                every.setdefault(client, []).extend(names)
            if projected and any(collection.get("workplaces") or []):
                assignable.append(collection["id"])
        for username in ("sekmet-50", "sekmettest"):
            body = self.launcher_handler(every, held=set(), username=username)
            for title in ("SEKMET Clinical", "SEKMET ERP", "SEKMET Laboratory",
                          "SEKMET Analytics", "SEKMET Radiology", "SEKMET IAM"):
                self.assertIn(title, body)
            self.assertNotIn("No workplace is assigned", body)
            for collection_id in assignable:
                self.assertIn(f'data-workplace="{collection_id}/', body)
        # Staff still hold only their exact collection groups.
        staff = self.launcher_handler(every, held=set())
        self.assertIn("No workplace is assigned", staff)
        self.assertNotIn("app-card", staff)

    def test_launcher_tells_an_unassigned_account_what_to_do(self):
        body = self.launcher_handler({})
        self.assertIn("No workplace is assigned", body)
        self.assertNotIn("app-card", body)

    def test_launcher_marks_a_granted_application_disabled_here_as_unavailable(self):
        os.environ["ENABLE_ORTHANC"] = "false"
        try:
            body = self.launcher_handler({"sekmet-pacs": ["Radiology Technician"]})
        finally:
            os.environ.pop("ENABLE_ORTHANC", None)
        self.assertIn("SEKMET Radiology", body)
        self.assertIn('data-card-state="unavailable"', body)
        self.assertNotIn("href=", body)

    def test_launcher_swaps_the_radiology_host_on_the_legacy_portal(self):
        os.environ.update({"SERVER_SCHEME": "https", "ORTHANC_HOSTNAME": "pacs.example",
                           "ORTHANC_ACCEPTED_HOSTNAME": "accepted.example"})
        try:
            normal = self.launcher_handler({"sekmet-pacs": ["Radiology Technician"]})
            legacy = self.launcher_handler({"sekmet-pacs": ["Radiology Technician"]},
                                           host="sekmet-his.example.org")
        finally:
            for key in ("SERVER_SCHEME", "ORTHANC_HOSTNAME", "ORTHANC_ACCEPTED_HOSTNAME"):
                os.environ.pop(key, None)
        self.assertIn("pacs.example", normal)
        self.assertIn("accepted.example", legacy)

    def test_bilingual_error_rendering_and_correlation_id(self):
        handler_en = self.handler("en")
        pages_en = []
        handler_en._session = lambda: None
        handler_en._page = lambda title, content, status=200, **kwargs: pages_en.append((title, content, status))
        handler_en._render_error(authority.AuthorityError("local model already exists"))
        self.assertEqual(1, len(pages_en))
        self.assertEqual(400, pages_en[0][2])
        self.assertIn("A user or role with this name already exists.", pages_en[0][1])
        self.assertIn("Correlation ID:", pages_en[0][1])

        handler_ar = self.handler("ar")
        pages_ar = []
        handler_ar._session = lambda: None
        handler_ar._page = lambda title, content, status=200, **kwargs: pages_ar.append((title, content, status))
        handler_ar._render_error(authority.AuthorityError("local model already exists"))
        self.assertEqual(1, len(pages_ar))
        self.assertEqual(400, pages_ar[0][2])
        self.assertIn("يوجد مستخدم أو دور بهذا الاسم بالفعل.", pages_ar[0][1])
        self.assertIn("معرّف المرجع:", pages_ar[0][1])

        delegated = authority.DELEGATION.set(("operator-42", "22222222-2222-4222-8222-222222222222"))
        try:
            handler_en._render_error(authority.AuthorityError("local model already exists"))
        finally:
            authority.DELEGATION.reset(delegated)
        self.assertIn("Correlation ID: 22222222-2222-4222-8222-222222222222", pages_en[-1][1])

    def test_activity_shows_native_human_actor_and_correlation_separately(self):
        handler = self.handler()
        handler.path = "/authority/"
        handler._operator = lambda: {"sub": "operator-42", "csrf": "token"}
        event = {
            "operationType": "UPDATE", "resourceType": "USER", "resourcePath": "users/user-7",
            "time": 1760000000000,
            "authDetails": {"userId": "service-actor"},
            "details": {
                "sekmet.delegatedActorUsername": "clerk@example.test",
                "sekmet.delegatedActorId": "operator-42",
                "sekmet.correlationId": "22222222-2222-4222-8222-222222222222",
            },
        }

        def admin(method, path, **_kwargs):
            if path.startswith("/users?first="):
                return 200, [], {}
            if path.startswith("/admin-events?"):
                return 200, [event], {}
            if path == "/users/service-actor":
                return 200, {"username": "service-account-sekmet-authority"}, {}
            raise AssertionError((method, path))

        handler.keycloak = SimpleNamespace(admin=admin)
        pages = []
        handler._page = lambda title, content, **kwargs: pages.append(content)
        handler.do_GET()
        page = pages[0]
        for value in ("Human operator", "Operator ID", "Correlation ID", "Keycloak API actor",
                      "clerk@example.test", "operator-42", "22222222-2222-4222-8222-222222222222",
                      "service-account-sekmet-authority"):
            self.assertIn(value, page)
        self.assertIn("API actor remains", page)

    def test_senaite_inventory_resolves_layered_permissions(self):
        handler = self.handler()
        inventory_html = handler._inventory()
        self.assertIn("senaite", inventory_html)
        self.assertIn("directPermissions", inventory_html)
        self.assertIn("acquiredPermissions", inventory_html)
        self.assertIn("runtimeOverrides", inventory_html)
        self.assertIn("senaite.core: Manage Analysis Requests", inventory_html)

    def test_failed_transition_leaves_no_half_assigned_account(self):
        """A verification failure must leave the account inert, not stranded.

        Two accounts survived on the live realm created, grouped, password-set
        and disabled, because the transition had no compensation.
        """
        client = object.__new__(authority.Keycloak)
        state = {"enabled": True, "groups": {"doctor"}}
        calls = []
        delegated_writes = []

        def admin(method, path, body=None, expected=(200,)):
            calls.append((method, path))
            if method in {"POST", "PUT", "DELETE", "PATCH"}:
                delegated_writes.append(authority.DELEGATION.get())
            if method == "GET" and path == "/users/person":
                return 200, {"id": "person", "username": "qa", "enabled": state["enabled"], "attributes": {"gender": ["O"]}}, {}
            if method == "PUT" and path == "/users/person":
                state["enabled"] = bool(body.get("enabled"))
                return 204, None, {}
            if method == "PUT" and path.startswith("/users/person/groups/"):
                state["groups"].add(path.rsplit("/", 1)[-1])
                return 204, None, {}
            if method == "DELETE" and path.startswith("/users/person/groups/"):
                state["groups"].discard(path.rsplit("/", 1)[-1])
                return 204, None, {}
            raise AssertionError(f"unexpected call: {method} {path}")

        client.admin = admin
        client.memberships = lambda _user_id: [{"id": name} for name in sorted(state["groups"])]
        client.set_onboarding = lambda *_args, **_kwargs: None
        def fail_verify(*_args, **_kwargs):
            raise authority.AuthorityError("native onboarding or access readback did not match; account remains disabled")
        client.verify_assignments = fail_verify

        delegation = ("operator-42", "22222222-2222-4222-8222-222222222222")
        token = authority.DELEGATION.set(delegation)
        try:
            with self.assertRaisesRegex(authority.AuthorityError, "readback did not match"):
                client.apply_access("person", {"nurse"}, {}, self.catalogue(), {"doctor", "nurse"},
                                    department="outpatient", workplace="nurse/openmrs/service-queues", enable=True)
        finally:
            authority.DELEGATION.reset(token)

        self.assertEqual(set(), state["groups"], "compensation must remove every managed membership")
        self.assertFalse(state["enabled"], "a failed transition must leave the account disabled")
        self.assertTrue(delegated_writes)
        self.assertTrue(all(item == delegation for item in delegated_writes),
                        "the transition and its compensation must share the request correlation")

    def test_saved_combination_creates_no_keycloak_group(self):
        from urllib.parse import urlencode
        handler = self.handler()
        operator = {"sub": "operator-42", "roles": [authority.ADMINISTRATOR], "clinical_roles": [], "csrf": "valid-token"}
        handler._operator = lambda: operator
        handler.settings = SimpleNamespace(client_id="sekmet-authority")
        handler.keycloak = object.__new__(authority.Keycloak)
        handler.keycloak.effective_client_roles = lambda _sub: {"sekmet-authority": [authority.ADMINISTRATOR]}
        branch = {"id": "local", "name": "local-access-models", "path": "/sekmet/local-access-models", "attributes": {}}
        calls = []

        def admin(method, path, **kwargs):
            calls.append((method, path, kwargs))
            if method == "GET" and path == "/users/operator-42":
                return 200, {"id": "operator-42", "username": "admin", "enabled": True}, {}
            if method == "PUT" and path == "/groups/local":
                branch["attributes"] = kwargs["body"]["attributes"]
                return 204, {}, {}
            raise AssertionError(f"unexpected call: {method} {path}")

        handler.keycloak.admin = admin
        handler.keycloak.managed_groups = lambda: ([self.staff_group("doctor")], branch)
        handler.keycloak.exact_group = lambda name, path: branch
        handler._redirect = lambda location: calls.append(("REDIRECT", location, {}))
        errors = []
        handler._render_error = lambda exc, values=None: errors.append(exc)
        body = urlencode({"name": "Test Local Model", "collection": "doctor", "csrf": "valid-token"}).encode()
        handler.rfile = io.BytesIO(body)
        handler.headers = {"Content-Length": str(len(body)), "Content-Type": "application/x-www-form-urlencoded"}
        handler.path = "/authority/models"
        handler.do_POST()

        self.assertEqual([], errors)
        self.assertFalse([c for c in calls if "/children" in c[1]], "no Keycloak group may be created at runtime")
        self.assertEqual(
            {"test-local-model": {"name": "Test Local Model", "collections": ["doctor"]}},
            authority.decode_models(branch),
        )

    def test_two_workplaces_of_one_role_are_told_apart(self):
        """A role with two workplaces produced two identical cards.

        The nurse holds the service queue and the ward; the pharmacist holds
        dispensing, the till and stock transfers; the lab reception clerk holds the
        samples desk and a till. On the deployed launcher each pair rendered as
        two tiles reading only the role name and the application, with nothing
        to choose between them. A card that cannot be told from its neighbour
        cannot be clicked on purpose.

        The workspace's own name already exists in the application registry and
        is exactly what distinguishes them, in both languages.
        """
        page = self.launcher_handler({"sekmet-clinical": ["Organizational: Nurse"]})
        workplaces = page.split('data-section="workplaces"')[1]
        cards = [c for c in workplaces.split('<a class="app-card workplace-card')
                 if 'data-workplace="nurse/' in c]
        self.assertEqual(2, len(cards), "the nurse works in two places")
        self.assertNotEqual(cards[0], cards[1], "two workplaces must not render identically")
        for name in ("Service queues", "Ward"):
            self.assertTrue(any(name in card for card in cards),
                            f"a card must name the {name} workplace it opens")

    def test_the_access_model_forms_keep_their_action_reachable(self):
        """The submit control must not sit below an unbounded list of roles.

        Every role renders a title, an applications line and a description, so
        in normal flow the button that applies the selection ends up about two
        viewport heights down. An operator then cannot see what they picked and
        the control that applies it at once, and scrolling to reach the button
        moves every checkbox under the cursor - which during the frontend audit
        silently selected a role nobody intended and produced a defect report
        for behaviour that was never broken.

        So the list is bounded and scrolls inside itself, and the action row
        stays visible. This asserts the structure, on both forms that carry the
        picker, because either one regressing reproduces the same trap.
        """
        handler = self.handler()
        pages = []
        handler._page = lambda title, content, status=200, **kwargs: pages.append((title, content))
        handler._operator = lambda: {"csrf": "token"}
        branch = {"attributes": {}}
        handler.keycloak = object.__new__(authority.Keycloak)
        handler.keycloak.managed_groups = lambda: ([self.staff_group("doctor")], branch)

        handler.path = "/authority/users/new"
        handler.do_GET()
        self.assertEqual(1, len(pages))
        create = pages[0][1]

        for markup, label in ((create, "create login"),):
            self.assertIn('<div class="models">', markup,
                          f"{label}: the role list must be bounded, not in normal flow")
            self.assertIn('<div class="actions">', markup,
                          f"{label}: the submit control must sit in an action row")
            models = markup.index('<div class="models">')
            action = markup.index('<div class="actions">')
            self.assertLess(models, action, f"{label}: the action row must follow the model list")
            row = markup[action:]
            self.assertLess(row.index("<button"), row.index("</div>"),
                            f"{label}: the submit control must sit inside the action row")
            self.assertIn('name="group"', markup[models:action],
                          f"{label}: the role choices must sit inside the bounded list")

        document = []
        handler._send = lambda status, body, **kwargs: document.append(body)
        handler._page = authority.AuthorityHandler._page.__get__(handler)
        handler._page("Create login", create)
        style = document[0]
        self.assertIn("overflow-y:auto", style, "the model list must scroll inside itself")
        self.assertIn("position:sticky", style, "the action row must stay visible while the list scrolls")

        # Both the application switcher and the action row are pinned, and on a
        # narrow viewport the switcher wraps to a second line that reaches into
        # the action row's space. Observed live at 1568px: the switcher's last
        # button overlapped the submit control by 56 pixels and, holding the
        # higher z-index, painted over it. Whatever else is pinned, the control
        # that commits the change wins.
        def layer(selector: str) -> int:
            rule = style[style.index(selector):]
            rule = rule[: rule.index("}")]
            return int(rule.split("z-index:")[1].split(";")[0]) if "z-index:" in rule else 0

        self.assertGreater(
            layer(".actions{"), layer(".picker{"),
            "the action row must paint above the pinned application switcher",
        )

    def test_every_role_states_where_its_holder_works(self):
        """The contract knows the workplace; the person granting the role must see it.

        The staff coherence gate already refuses a collection whose workplace
        does not exist and a workspace nobody staffs. All of that was invisible
        to the administrator, who granted "Nurse" with no way to know it opens
        the service queue and the ward. The line is read from the same
        declaration the gate enforces, so the two can never disagree.
        """
        for language, prefix, separator in (("en", "Works in", ", "), ("ar", "يعمل في", "، ")):
            handler = self.handler(language)
            groups = [self.staff_group(name) for name in self.catalogue().collections]
            markup = handler._choices(groups, {})
            places = re.findall(r'<small class="where">([^<]+)</small>', markup)
            self.assertEqual(
                len(groups), len(places),
                f"{language}: every role must state its workplace, not only some",
            )
            self.assertTrue(all(place.startswith(prefix) for place in places),
                            f"{language}: the workplace line must be in the viewer's language")
            nurse = next(p for p in places if p.count(separator) == 1)
            self.assertIn(separator, nurse,
                          f"{language}: a role with two workplaces must list both")

    def test_changing_roles_and_disabling_an_account_are_not_neighbours(self):
        """Two jobs of very different consequence must not share one scroll.

        On the deployed release the manage page ran 2272px against a 915px
        viewport and put "Replace access models" at y=2127 with "Disable" 38
        pixels below it - both reachable only after scrolling past every role in
        the hospital. Adjacency plus distance is how a routine role edit becomes
        an accidental lockout.
        """
        handler = self.handler()
        pages = []
        handler._page = lambda title, content, status=200, **kwargs: pages.append(content)
        handler._operator = lambda: {"csrf": "token"}
        branch = {"attributes": {}}
        handler.keycloak = object.__new__(authority.Keycloak)
        handler.keycloak.managed_groups = lambda: ([self.staff_group("doctor")], branch)
        handler.keycloak.memberships = lambda user_id: [
            {"id": "g1", "path": "/sekmet/system-collections/doctor"}
        ]
        handler.keycloak.admin = lambda method, path, **kw: (200, {"username": "qa-doctor", "enabled": True}, {})
        handler.path = "/authority/users/abc"
        handler.do_GET()
        self.assertEqual(1, len(pages))
        markup = pages[0]

        self.assertIn('data-pane="access"', markup,
                      "the roles form must have its own pane")
        self.assertIn('data-pane="security"', markup,
                      "disable and password reset must have their own pane")
        access = markup.index('data-pane="access"')
        security = markup.index('data-pane="security"')
        self.assertLess(access, security, "roles come before account security")
        roles_pane = markup[access:security]
        security_pane = markup[security:]
        self.assertIn("/groups", roles_pane, "the role form belongs to the roles pane")
        self.assertNotIn("/toggle", roles_pane, "disable must not sit in the roles pane")
        self.assertNotIn("/password", roles_pane, "password reset must not sit in the roles pane")
        self.assertIn("/toggle", security_pane)
        self.assertIn("/password", security_pane)

    def test_the_person_page_names_roles_not_keycloak_paths(self):
        """An administrator reads job titles, not the directory's internal paths."""
        handler = self.handler()
        pages = []
        handler._page = lambda title, content, status=200, **kwargs: pages.append(content)
        handler._operator = lambda: {"csrf": "token"}
        handler.keycloak = object.__new__(authority.Keycloak)
        handler.keycloak.managed_groups = lambda: ([self.staff_group("doctor")], {"attributes": {}})
        handler.keycloak.memberships = lambda user_id: [
            {"id": "g1", "path": "/sekmet/system-collections/doctor"}
        ]
        handler.keycloak.admin = lambda method, path, **kw: (200, {"username": "qa-doctor", "enabled": True}, {})
        handler.path = "/authority/users/abc"
        handler.do_GET()
        markup = pages[0]
        self.assertNotIn("/sekmet/system-collections/", markup,
                         "the directory path must never reach the administrator")
        self.assertIn("Doctor", markup, "the role's own name must be shown instead")
        self.assertIn('class="chip chip-on"', markup, "status reads as a chip, not a sentence")

    def test_primary_desk_is_exact_and_department_eligible(self):
        catalogue = self.catalogue()
        with self.assertRaisesRegex(authority.AuthorityError, "choose a primary workplace"):
            catalogue.assignment({"nurse"}, "inpatient", "")
        self.assertEqual(
            ("inpatient", "nurse/openmrs/ward"),
            catalogue.assignment({"nurse"}, "inpatient", "nurse/openmrs/ward"),
        )
        with self.assertRaisesRegex(authority.AuthorityError, "not eligible"):
            catalogue.assignment({"nurse"}, "finance", "nurse/openmrs/ward")
        with self.assertRaisesRegex(authority.AuthorityError, "not granted"):
            catalogue.assignment({"nurse"}, "inpatient", "doctor/openmrs/appointments")

    def test_support_staff_can_sign_in_without_native_application_grants(self):
        body = self.launcher_handler(
            {}, held={"medical-records-clerk"},
            workplace="medical-records-clerk/launcher/staff-home", department="medical-records",
        )
        self.assertIn('data-workplace="medical-records-clerk/launcher/staff-home"', body)
        self.assertIn("No application access is assigned", body)
        self.assertNotIn("SEKMET Clinical", body)

    def test_shared_native_finance_grant_does_not_invent_manager_job(self):
        roles = self.staff_group("finance-officer")["clientRoles"]
        body = self.launcher_handler(roles, held={"finance-officer"})
        self.assertIn('data-workplace="finance-officer/odoo/accounting"', body)
        self.assertNotIn('data-workplace="financial-manager/', body)

    def test_primary_redirect_uses_held_desk_and_native_grant(self):
        handler = self.handler()
        handler.settings = SimpleNamespace(client_id="sekmet-authority")
        handler.headers = {"Host": "sekmet.example.org"}
        user = {"attributes": {authority.WORKPLACE_ATTRIBUTE: ["doctor/openmrs/appointments"],
                               authority.DEPARTMENT_ATTRIBUTE: ["outpatient"]}}
        doctor_roles = {client: set(names) for client, names in self.staff_group("doctor")["clientRoles"].items()}
        self.assertTrue(handler._assigned_destination(user, doctor_roles, {"doctor"}).endswith(
            "/openmrs/spa/home/appointments"))
        self.assertEqual("", handler._assigned_destination(user, {}, {"doctor"}),
                         "a membership with a missing native projection must not redirect")
        self.assertEqual("", handler._assigned_destination(user, doctor_roles, {"nurse"}),
                         "another job's grant must not become this person's desk")
        user["attributes"][authority.WORKPLACE_ATTRIBUTE] = ["medical-records-clerk/launcher/staff-home"]
        user["attributes"][authority.DEPARTMENT_ATTRIBUTE] = ["medical-records"]
        self.assertEqual("/apps", handler._assigned_destination(user, {}, {"medical-records-clerk"}))

    def test_clerk_cannot_change_self_or_privileged_staff(self):
        handler = self.handler()
        operator = {"username": "clerk", "roles": [authority.CLERK], "clinical_roles": []}
        with self.assertRaisesRegex(authority.AuthorityError, "own account"):
            handler._guard_target(operator, {"username": "clerk"}, [])
        with self.assertRaisesRegex(authority.AuthorityError, "require an administrator"):
            handler._guard_target(operator, {"username": "manager"}, [{"name": "medical-manager"}])
        handler._guard_target(operator, {"username": "nurse"}, [{"name": "nurse"}])

    def test_create_error_preserves_staff_choices_without_repeating_password(self):
        handler = self.handler()
        operator = {"csrf": "token", "roles": [authority.ADMINISTRATOR], "clinical_roles": []}
        values = {"username": ["new.nurse"], "firstName": ["New"], "lastName": ["Nurse"],
                  "email": ["nurse@example.test"], "password": ["private-secret"],
                  "group": ["nurse"], "department": ["inpatient"],
                  "workplace": ["nurse/openmrs/ward"]}
        body = handler._create_content(operator, [self.staff_group("nurse")], {"attributes": {}},
                                       values, "Choose a primary workplace")
        self.assertIn('value="new.nurse"', body)
        self.assertIn('value="nurse/openmrs/ward"', body)
        self.assertIn('value="inpatient" selected', body)
        self.assertIn('role="alert"', body)
        self.assertNotIn("private-secret", body)


if __name__ == "__main__":
    unittest.main()
