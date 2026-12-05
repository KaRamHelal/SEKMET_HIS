#!/usr/bin/env python3
"""Thin, server-rendered SEKMET hospital IT portal.

Keycloak owns every durable identity, credential, group, role and audit event.
This process keeps only short-lived opaque login sessions in memory.
"""

from __future__ import annotations

import datetime
import base64
import contextvars
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


SESSION_COOKIE = "__Host-sekmet-authority"
MODEL_ATTRIBUTE_PREFIX = "sekmet.model."
MODEL_SELECTION_PREFIX = "model:"
DEPARTMENT_ATTRIBUTE = "sekmet.department"
WORKPLACE_ATTRIBUTE = "sekmet.workplace"
PRIMARY_SPECIALITY_ATTRIBUTE = "primary_speciality"
ADDITIONAL_SPECIALITIES_ATTRIBUTE = "additional_specialities"
SPECIALITY_ARABIC = {
    "General": "طب عام", "Internal Medicine": "الطب الباطني", "General Surgery": "الجراحة العامة",
    "Orthopedics": "جراحة العظام", "Obstetrics/Gynecology": "النساء والتوليد", "Pediatrics": "طب الأطفال",
    "Cardiology": "أمراض القلب", "Nephrology": "أمراض الكلى", "Urology": "المسالك البولية",
    "ENT": "الأنف والأذن والحنجرة", "Ophthalmology": "طب العيون", "Dermatology": "الأمراض الجلدية",
    "Dental": "طب الأسنان", "Physiotherapy": "العلاج الطبيعي", "Radiology": "الأشعة",
}
CLERK = "Authority Clerk"
ADMINISTRATOR = "Authority Administrator"
PORTAL_ROLES = {"Hospital Administrator", "System Developer"}
SESSION_SECONDS = 8 * 60 * 60
ARABIC = {
    "Hospital logins": "حسابات دخول المستشفى",
    "Roles": "الأدوار",
    "Security": "الأمان",
    "Account security": "أمان الحساب",
    "Save roles": "حفظ الأدوار",
    "Identity": "الهوية",
    "Selected": "المحدد",
    "No roles selected": "لم يتم تحديد أي دور",
    "Create login": "إنشاء حساب دخول",
    "Access models": "نماذج الوصول",
    "Role templates": "قوالب الأدوار",
    "Username": "اسم المستخدم",
    "First name": "الاسم الأول",
    "Last name": "اسم العائلة",
    "Email": "البريد الإلكتروني",
    "Temporary password": "كلمة مرور مؤقتة",
    "New temporary password": "كلمة مرور مؤقتة جديدة",
    "Create disabled, verify, enable": "إنشاء معطل ثم التحقق والتفعيل",
    "Replace access models": "استبدال نماذج الوصول",
    "Reset password": "إعادة تعيين كلمة المرور",
    "Disable": "تعطيل",
    "Enable": "تفعيل",
    "Archive": "أرشفة",
    "Status": "الحالة",
    "Groups": "المجموعات",
    "Login": "حساب الدخول",
    "Manage": "إدارة",
    "Logout": "تسجيل الخروج",
    "Users": "المستخدمون",
    "enabled": "مفعل",
    "disabled": "معطل",
    "None": "لا توجد",
    "Name": "الاسم",
    "Supplied collections": "أدوار الموظفين",
    "Create local model": "حفظ مجموعة أدوار",
    "Forbidden": "الوصول غير مسموح",
    "Not found": "الصفحة غير موجودة",
    "Request rejected": "تعذر تنفيذ الطلب",
    "Your Keycloak role does not permit this operation.": "دورك لا يسمح بتنفيذ هذه العملية.",
    "The requested page does not exist.": "الصفحة المطلوبة غير موجودة.",
    "The requested operation does not exist.": "العملية المطلوبة غير موجودة.",
    "select only approved assignable access models": "اختر أدوار الموظفين المعتمدة والمتاحة للتعيين فقط.",
    "username or temporary password is invalid": "تحقق من اسم المستخدم وكلمة المرور المؤقتة؛ يجب ألا تقل كلمة المرور عن 12 حرفًا.",
    "first name, last name and a valid email are required": "الاسم الأول واسم العائلة والبريد الإلكتروني الصحيح مطلوبة.",
    "temporary password must contain at least 12 characters": "يجب ألا تقل كلمة المرور المؤقتة عن 12 حرفًا.",
    "invalid form token": "انتهت صلاحية النموذج. أعد تحميل الصفحة ثم حاول مجددًا.",
    "protected profiles and service accounts cannot be managed": "لا يمكن تعديل الحسابات المحمية أو حسابات الخدمات من هذه الصفحة.",
    "enable requires approved staff access models": "يلزم تعيين دور موظف معتمد قبل تفعيل الحساب.",
    "native onboarding or access readback did not match; account remains disabled": "لم ينجح التحقق من تجهيز الحساب أو صلاحياته. يظل الحساب معطلًا.",
    "created login readback did not match; user remains disabled": "لم ينجح التحقق من الحساب الجديد. يظل الحساب معطلًا.",
    "native prescribing ProviderRole is absent or ambiguous": "تعذر تحديد دور مقدم الخدمة المطلوب للوصف الطبي. لم يتم تفعيل الحساب.",
    "local models may compose only active supplied collections": "يمكن إنشاء مجموعة أدوار من أدوار الموظفين المعتمدة والنشطة فقط.",
    "local model name is empty or already exists": "أدخل اسمًا جديدًا لمجموعة الأدوار؛ الاسم فارغ أو مستخدم بالفعل.",
    "Authority Administrator is required": "يتطلب هذا الإجراء صلاحية مسؤول إدارة الحسابات.",
    "local access model is unavailable": "مجموعة الأدوار المحفوظة غير متاحة.",
    "staff collection role mapping differs from its release catalogue": "تختلف صلاحيات الدور عن القائمة المعتمدة. تعذر تنفيذ العملية.",
    "choose a primary workplace": "اختر مكان العمل الأساسي للحساب.",
    "primary workplace is not granted by selected roles": "مكان العمل الأساسي غير متاح ضمن أدوار الموظف المحددة.",
    "choose a hospital department": "اختر قسم المستشفى للحساب.",
    "department is not eligible for the primary role": "القسم المحدد غير مناسب لدور مكان العمل الأساسي.",
    "clinical specialities require a physician role": "التخصصات السريرية متاحة لحسابات الأطباء فقط.",
    "choose a primary clinical speciality": "اختر التخصص السريري الأساسي للطبيب.",
    "additional specialities require a primary speciality": "تتطلب التخصصات الإضافية تخصصًا أساسيًا.",
    "clinical speciality assignment is invalid": "تعيين التخصص السريري غير صالح.",
    "radiologist-only accounts require Radiology speciality": "تتطلب حسابات أطباء الأشعة تخصص الأشعة.",
    "a clerk cannot change their own account": "لا يمكن لموظف إدارة الحسابات تعديل حسابه بنفسه.",
    "administrator staff accounts require an administrator": "تعديل حسابات مسؤولي إدارة الحسابات يتطلب صلاحية المسؤول.",
    "staff identity is unavailable": "تعذر العثور على هوية الموظف. أعد تحميل الصفحة وحاول مجددًا.",
    "Search": "بحث",
    "Previous page": "الصفحة السابقة",
    "Next page": "الصفحة التالية",
    "Clear search": "إلغاء تصفية البحث",
    "Recent IAM activity": "سجل نشاط الهوية الأخير",
    "Recent IAM activity is unavailable.": "سجل نشاط الهوية غير متاح حالياً.",
    "Timestamp": "الوقت",
    "Actor": "المنفذ",
    "Keycloak API actor": "هوية منفذ واجهة Keycloak",
    "Human operator": "الموظف المنفذ",
    "Operator ID": "معرّف الموظف المنفذ",
    "Action": "الإجراء",
    "Resource": "نوع المورد",
    "Target": "المسار / الهدف",
    "Correlation ID": "معرّف المرجع",
    "A user or role with this name already exists.": "يوجد مستخدم أو دور بهذا الاسم بالفعل.",
    "Operation not permitted by policy.": "العملية غير مسموح بها وفقًا لسياسة الصلاحيات.",
    "The requested service is temporarily unavailable.": "الخدمة المطلوبة غير متوفرة حالياً.",
}

APPLICATION_LABELS = {
    "openmrs": ("Clinical care · OpenMRS", "الرعاية السريرية · OpenMRS"),
    "senaite": ("Laboratory · SENAITE", "المختبر · SENAITE"),
    "odoo": ("Finance, pharmacy and stores · Odoo", "المالية والصيدلية والمخازن · Odoo"),
    "orthanc": ("Imaging · Orthanc", "الأشعة · Orthanc"),
    "superset": ("Analytics · Superset", "التحليلات · Superset"),
    "sekmet-authority": ("Account management · SEKMET IAM", "إدارة الحسابات · SEKMET IAM"),
    "launcher": ("Hospital support · SEKMET", "الخدمات المساندة · سيكمت"),
}

CHOICE_SCRIPT = """document.querySelectorAll('[data-role-domain]').forEach(domain => {
  const all = domain.querySelector('[data-select-all]');
  const roles = Array.from(domain.querySelectorAll('input[name]'));
  const refresh = () => {
    const count = roles.filter(role => role.checked).length;
    all.checked = count === roles.length && count > 0;
    all.indeterminate = count > 0 && count < roles.length;
    const badge = document.querySelector('[data-domain-count="' + domain.dataset.roleDomain + '"]');
    if (badge) { badge.textContent = count ? count : ''; }
    summarise();
    refreshAssignment();
  };
  all.addEventListener('change', () => {
    roles.forEach(role => { role.checked = all.checked; });
    refresh();
  });
  roles.forEach(role => role.addEventListener('change', refresh));
  domain.__refresh = refresh;
});

// What is about to be applied, in the same eye line as the control that applies
// it. Without this the operator scrolls away from their selection to reach the
// button and can no longer see what they picked.
const summary = document.querySelector('[data-selection-summary]');
function summarise() {
  if (!summary) { return; }
  const picked = Array.from(document.querySelectorAll('input[name="group"]:checked'))
    .map(input => input.getAttribute('aria-label'));
  summary.textContent = picked.length
    ? summary.dataset.prefix + ': ' + picked.join(', ')
    : summary.dataset.empty;
}

// The contract declares eligible desks. Filtering only helps the operator;
// the server validates membership, department and destination before enabling.
function refreshAssignment() {
  const desk = document.querySelector('select[name="workplace"]');
  const department = document.querySelector('select[name="department"]');
  if (!desk || !department) { return; }
  const held = new Set(Array.from(document.querySelectorAll('input[name="group"]:checked'))
    .flatMap(input => (input.dataset.collections || '').split(',').filter(Boolean)));
  const candidates = Array.from(desk.options).filter(option => option.value);
  candidates.forEach(option => {
    option.disabled = !held.has(option.dataset.collection);
    option.hidden = option.disabled;
  });
  if (desk.selectedOptions[0]?.disabled) { desk.value = ''; }
  const available = candidates.filter(option => !option.disabled);
  if (!desk.value && available.length === 1) { desk.value = available[0].value; }
  const chosen = desk.selectedOptions[0];
  const departments = new Set((chosen?.dataset.departments || '').split(',').filter(Boolean));
  Array.from(department.options).filter(option => option.value).forEach(option => {
    option.disabled = !departments.has(option.value);
  });
  if (department.selectedOptions[0]?.disabled) { department.value = ''; }
  const allowed = Array.from(department.options).filter(option => option.value && !option.disabled);
  if (!department.value && allowed.length === 1) { department.value = allowed[0].value; }
}
document.querySelector('select[name="workplace"]')?.addEventListener('change', refreshAssignment);

// One application's roles at a time. The sections already exist and stay in the
// document; this only narrows what is shown, so with scripting unavailable the
// page remains the full list it has always been.
const picker = document.querySelector('.picker');
if (picker) {
  const tabs = Array.from(picker.querySelectorAll('[data-domain-tab]'));
  const show = name => {
    document.querySelectorAll('[data-role-domain]').forEach(section => {
      section.hidden = section.dataset.roleDomain !== name;
    });
    tabs.forEach(tab => tab.setAttribute('aria-selected', String(tab.dataset.domainTab === name)));
  };
  tabs.forEach(tab => tab.addEventListener('click', () => show(tab.dataset.domainTab)));
  picker.hidden = false;
  const checked = document.querySelector('input[name="group"]:checked');
  const opening = checked ? checked.closest('[data-role-domain]') : null;
  show(opening ? opening.dataset.roleDomain : tabs[0].dataset.domainTab);
}

// Changing someone's roles and switching off their account are different jobs
// with very different consequences. They used to sit 38 pixels apart at the
// bottom of a page two and a half screens tall.
const paneTabs = document.querySelector('[data-pane-tab]') &&
  document.querySelector('.tabs');
if (paneTabs) {
  const tabs = Array.from(paneTabs.querySelectorAll('[data-pane-tab]'));
  const open = name => {
    document.querySelectorAll('[data-pane]').forEach(pane => {
      pane.hidden = pane.dataset.pane !== name;
    });
    tabs.forEach(tab => tab.setAttribute('aria-selected', String(tab.dataset.paneTab === name)));
  };
  tabs.forEach(tab => tab.addEventListener('click', () => open(tab.dataset.paneTab)));
  paneTabs.hidden = false;
  open(tabs[0].dataset.paneTab);
}

document.querySelectorAll('[data-role-domain]').forEach(d => d.__refresh && d.__refresh());
summarise();"""


def operator_allowed(authority_roles: set[str], clinical_roles: set[str]) -> bool:
    return (
        ADMINISTRATOR in authority_roles
        or "System Developer" in clinical_roles
        or CLERK in authority_roles
    )


def clerk_only(session: dict[str, Any]) -> bool:
    authority_roles = set(session.get("roles", []))
    clinical_roles = set(session.get("clinical_roles", []))
    return (CLERK in authority_roles and ADMINISTRATOR not in authority_roles
            and not PORTAL_ROLES.intersection(clinical_roles))


class AuthorityError(RuntimeError):
    pass


# Bound to one CSRF-checked request; all writes and compensation share its
# correlation, while each Admin REST call receives its own signed nonce.
DELEGATION = contextvars.ContextVar("sekmet_delegation", default=None)


def delegation_header(secret: str, sub: str, correlation_id: str, method: str, url: str,
                      *, timestamp: int | None = None, nonce: str | None = None) -> str:
    if not secret or not sub:
        raise AuthorityError("delegated IAM actor is unavailable")
    timestamp = int(time.time()) if timestamp is None else timestamp
    nonce = str(uuid.uuid4()) if nonce is None else nonce
    subject = base64.urlsafe_b64encode(sub.encode("utf-8")).rstrip(b"=").decode("ascii")
    parsed = urllib.parse.urlsplit(url)
    raw_path_and_query = parsed.path + ("?" + parsed.query if parsed.query else "")
    message = f"v1\n{timestamp}\n{nonce}\n{correlation_id}\n{subject}\n{method}\n{raw_path_and_query}"
    signature = base64.urlsafe_b64encode(
        hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).digest()
    ).rstrip(b"=").decode("ascii")
    return f"v1.{timestamp}.{nonce}.{correlation_id}.{subject}.{signature}"


class IAMCatalogue:
    """Read-only release input; native apps and Keycloak own durable state."""

    def __init__(self, directory: Path):
        try:
            self.access = json.loads((directory / "access-models.json").read_text())
            self.applications = json.loads((directory / "applications.json").read_text())["applications"]
            self.inventories = {}
            self.native = {}
            self.models = {}
            for app in self.applications:
                inventory = json.loads((directory / app["inventory"]).read_text())
                self.inventories[app["id"]] = inventory
                if inventory.get("nativeCatalogue"):
                    self.native[app["id"]] = json.loads((directory / inventory["nativeCatalogue"]).read_text())
                for model in inventory.get("nativeAccessModels", []):
                    self.models[model["id"]] = {**model, "applicationId": app["id"]}
            self.collections = {item["id"]: item for item in self.access["collections"]}
            self.departments = {item["id"]: item for item in self.access.get("departments", [])}
            self.specialities = {
                item["uuid"]: item for item in self.native["openmrs"]["sourceDeclaredSpecialities"]
                if not item.get("retired")
            }
            # Join on the declared Keycloak client id. `publicClient` is a short
            # label - `lab` against the real `sekmet-laboratory` - and joining on
            # it silently loses SENAITE.
            self.applications_by_id = {app["id"]: app for app in self.applications}
            self.application_by_client = {
                app["keycloakClientId"]: app
                for app in self.applications
                if app.get("keycloakClientId") and app.get("launcher")
            }
        except (OSError, KeyError, ValueError) as exc:
            raise AuthorityError("release IAM catalogue is incomplete") from exc

    def collection_ids(self, group: dict[str, Any]) -> list[str]:
        names = [group["name"]]
        if any(name not in self.collections for name in names):
            raise AuthorityError("access model references an unknown staff collection")
        return names

    def collection_roles(self, names: list[str]) -> dict[str, list[str]]:
        roles: dict[str, set[str]] = {}
        for name in names:
            collection = self.collections[name]
            if collection.get("status") != "active" or collection.get("assignable") is not True:
                raise AuthorityError("access model contains an unavailable staff collection")
            for grant in collection["grants"]:
                model = self.models[grant]
                projection = model.get("projection", {})
                if model.get("status") != "active" or model.get("assignable") is not True or projection.get("roleName") != model["name"]:
                    raise AuthorityError("staff collection has an unapproved native projection")
                roles.setdefault(projection["clientId"], set()).add(projection["roleName"])
        return {client: sorted(names) for client, names in sorted(roles.items())}

    def group_roles(self, group: dict[str, Any]) -> dict[str, list[str]]:
        return self.collection_roles(self.collection_ids(group))

    def approved(self, groups: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        result = {}
        for group in groups:
            if not assignable(group):
                continue
            if compile_role_union([group]) != self.group_roles(group):
                raise AuthorityError("staff collection role mapping differs from its release catalogue")
            result[group["id"]] = group
        return result

    def desks(self, names: set[str]) -> dict[str, tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]:
        """Resolve a job's declared desk to the existing application workspace."""
        result = {}
        for name in sorted(names):
            collection = self.collections.get(name)
            if not collection or collection.get("status") != "active" or collection.get("assignable") is not True:
                raise AuthorityError("access model contains an unavailable staff collection")
            for workplace in collection.get("workplaces") or []:
                app = self.applications_by_id.get(workplace.get("application"))
                matches = [item for item in (app or {}).get("workspaces", []) if item.get("path") == workplace.get("path")]
                if len(matches) != 1:
                    raise AuthorityError("staff workplace has no exact application workspace")
                key = f'{name}/{app["id"]}/{matches[0]["id"]}'
                if key in result:
                    raise AuthorityError("staff workplace is duplicated")
                result[key] = (collection, app, workplace)
        return result

    def assignment(self, names: set[str], department: str, workplace: str) -> tuple[str, str]:
        desks = self.desks(names)
        if not desks:
            raise AuthorityError("select only approved assignable access models")
        if not workplace:
            if len(desks) != 1:
                raise AuthorityError("choose a primary workplace")
            workplace = next(iter(desks))
        if workplace not in desks:
            raise AuthorityError("primary workplace is not granted by selected roles")
        collection = desks[workplace][0]
        allowed = collection.get("departments") or []
        if not department:
            if len(allowed) != 1:
                raise AuthorityError("choose a hospital department")
            department = allowed[0]
        if department not in self.departments or department not in allowed:
            raise AuthorityError("department is not eligible for the primary role")
        return department, workplace


def onboarding_attributes(roles: dict[str, list[str]], catalogue: IAMCatalogue) -> dict[str, list[str]]:
    clinical = set(roles.get("sekmet-clinical", []))
    provider = bool(clinical & {"Organizational: Doctor", "Organizational: Nurse", "Organizational: Pharmacist", "Organizational: Ward Admitting Clerk", "Organizational: Radiologist", "Prescribing Clinician"})
    result = {"provider": ["true" if provider else "false"]}
    if "Prescribing Clinician" in clinical:
        classifications = catalogue.native["openmrs"]["providerRoleClassification"].get("containers", [])
        matches = [item for item in classifications if item["name"] == "Prescribing Clinician" and item.get("retired") is False]
        if len(matches) != 1 or not matches[0].get("uuid"):
            raise AuthorityError("native prescribing ProviderRole is absent or ambiguous")
        result["provider_role_uuid"] = [matches[0]["uuid"]]
    return result


def speciality_attributes(roles: dict[str, list[str]], catalogue: IAMCatalogue, primary: str,
                          additional: list[str], *, new_account: bool = False) -> dict[str, list[str]]:
    clinical = set(roles.get("sekmet-clinical", []))
    doctor = "Organizational: Doctor" in clinical
    radiologist = "Organizational: Radiologist" in clinical
    if not (doctor or radiologist):
        if primary or additional:
            raise AuthorityError("clinical specialities require a physician role")
        return {}
    if new_account and not primary:
        raise AuthorityError("choose a primary clinical speciality")
    if not primary and additional:
        raise AuthorityError("additional specialities require a primary speciality")
    selected = [primary, *additional] if primary else []
    if len(selected) != len(set(selected)) or any(value not in catalogue.specialities for value in selected):
        raise AuthorityError("clinical speciality assignment is invalid")
    if radiologist and not doctor and any(catalogue.specialities[value]["name"] != "Radiology" for value in selected):
        raise AuthorityError("radiologist-only accounts require Radiology speciality")
    return ({PRIMARY_SPECIALITY_ATTRIBUTE: [primary], ADDITIONAL_SPECIALITIES_ATTRIBUTE: sorted(additional)}
            if primary else {})


def form_value(values: dict[str, list[str]], name: str) -> str:
    return values.get(name, [""])[0].strip()


def compile_role_union(groups: list[dict[str, Any]]) -> dict[str, list[str]]:
    result: dict[str, set[str]] = {}
    for group in groups:
        for client, roles in group.get("clientRoles", {}).items():
            result.setdefault(client, set()).update(str(role) for role in roles)
    return {client: sorted(roles) for client, roles in sorted(result.items())}


def assignable(group: dict[str, Any]) -> bool:
    return group.get("attributes", {}).get("sekmet.assignable") == ["true"]


def model_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:64]
    if not slug:
        raise AuthorityError("saved combination needs a name")
    return slug


def decode_models(branch: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """A saved combination is a named list of supplied collections.

    It is stored as one attribute on the reconciler-owned local-access-models
    group, never as a Keycloak group of its own. Creating groups at runtime is
    what forced a wildcard group permission, and the deny that counterbalanced
    it denied management of every staff member.
    """
    result: dict[str, dict[str, Any]] = {}
    for key, values in sorted(branch.get("attributes", {}).items()):
        if not key.startswith(MODEL_ATTRIBUTE_PREFIX):
            continue
        if len(values) != 1:
            raise AuthorityError("saved combination is unreadable")
        try:
            entry = json.loads(values[0])
            name = str(entry["name"])
            collections = [str(item) for item in entry["collections"]]
        except (KeyError, TypeError, ValueError) as exc:
            raise AuthorityError("saved combination is unreadable") from exc
        if not name or not collections:
            raise AuthorityError("saved combination has no source collections")
        result[key[len(MODEL_ATTRIBUTE_PREFIX):]] = {"name": name, "collections": collections}
    return result


def protected_user(user: dict[str, Any], memberships: list[dict[str, Any]]) -> bool:
    username = str(user.get("username", ""))
    return (
        username.startswith("service-account-")
        or username in {"sekmet-50", "sekmettest"} | {item for item in os.getenv("SEKMET_PROTECTED_USERNAMES", "sekmet-50,sekmettest").split(",") if item}
        or any(str(group.get("path", "")).startswith("/sekmet/protected-profiles") for group in memberships)
    )


@dataclass(frozen=True)
class Settings:
    keycloak_url: str
    keycloak_public_url: str
    public_url: str
    client_id: str
    client_secret: str
    realm: str = "sekmet"

    @classmethod
    def from_environment(cls) -> "Settings":
        values = {
            "keycloak_url": os.getenv("KEYCLOAK_INTERNAL_URL", "http://keycloak:8080").rstrip("/"),
            "keycloak_public_url": os.getenv("KEYCLOAK_PUBLIC_URL", "").rstrip("/"),
            "public_url": os.getenv("SEKMET_AUTHORITY_PUBLIC_URL", "").rstrip("/"),
            "client_id": os.getenv("SEKMET_AUTHORITY_CLIENT_ID", "sekmet-authority"),
            "client_secret": os.getenv("SEKMET_AUTHORITY_CLIENT_SECRET", ""),
        }
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise AuthorityError("missing configuration: " + ", ".join(missing))
        return cls(**values)

    @property
    def realm_url(self) -> str:
        return f"{self.keycloak_url}/realms/{self.realm}"

    @property
    def public_realm_url(self) -> str:
        return f"{self.keycloak_public_url}/realms/{self.realm}"


class Keycloak:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._service_token = ""
        self._service_expiry = 0.0
        self._lock = threading.Lock()

    def _request(
        self,
        method: str,
        url: str,
        *,
        token: str = "",
        extra_headers: dict[str, str] | None = None,
        form: dict[str, str] | None = None,
        body: object | None = None,
        expected: tuple[int, ...] = (200,),
    ) -> tuple[int, Any, dict[str, str]]:
        headers = {"Accept": "application/json"}
        if extra_headers:
            headers.update(extra_headers)
        data = None
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if form is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            data = urllib.parse.urlencode(form).encode()
        elif body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, separators=(",", ":")).encode()
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                raw = response.read()
                result = json.loads(raw) if raw else None
                response_headers = {key.lower(): value for key, value in response.headers.items()}
                if response.status not in expected:
                    raise AuthorityError(f"Keycloak returned HTTP {response.status}")
                return response.status, result, response_headers
        except urllib.error.HTTPError as exc:
            detail = exc.read(512).decode("utf-8", "replace")
            raise AuthorityError(f"Keycloak HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise AuthorityError(f"Keycloak unavailable: {exc.reason}") from exc

    def exchange_code(self, code: str) -> dict[str, Any]:
        _, result, _ = self._request(
            "POST",
            f"{self.settings.realm_url}/protocol/openid-connect/token",
            form={
                "grant_type": "authorization_code",
                "client_id": self.settings.client_id,
                "client_secret": self.settings.client_secret,
                "redirect_uri": f"{self.settings.public_url}/authority/oauth/callback",
                "code": code,
            },
        )
        return result

    def introspect(self, token: str) -> dict[str, Any]:
        _, result, _ = self._request(
            "POST",
            f"{self.settings.realm_url}/protocol/openid-connect/token/introspect",
            form={"client_id": self.settings.client_id, "client_secret": self.settings.client_secret, "token": token},
        )
        if result.get("active") is not True:
            raise AuthorityError("inactive operator token")
        return result

    def service_token(self) -> str:
        with self._lock:
            if self._service_token and self._service_expiry > time.time() + 15:
                return self._service_token
            _, result, _ = self._request(
                "POST",
                f"{self.settings.realm_url}/protocol/openid-connect/token",
                form={
                    "grant_type": "client_credentials",
                    "client_id": self.settings.client_id,
                    "client_secret": self.settings.client_secret,
                },
            )
            self._service_token = result["access_token"]
            self._service_expiry = time.time() + int(result.get("expires_in", 60))
            return self._service_token

    def admin(self, method: str, path: str, *, body: object | None = None, expected: tuple[int, ...] = (200,)):
        url = f"{self.settings.keycloak_url}/admin/realms/{self.settings.realm}{path}"
        extra_headers = None
        if method in {"POST", "PUT", "DELETE", "PATCH"}:
            delegated = DELEGATION.get()
            if not delegated:
                raise AuthorityError("delegated IAM actor is unavailable")
            sub, correlation_id = delegated
            extra_headers = {"X-Sekmet-Delegation": delegation_header(
                self.settings.client_secret, sub, correlation_id, method, url
            )}
        return self._request(
            method,
            url,
            token=self.service_token(),
            extra_headers=extra_headers,
            body=body,
            expected=expected,
        )

    def exact_group(self, name: str, path: str) -> dict[str, Any]:
        query = urllib.parse.urlencode({
            "search": name,
            "exact": "true",
            "briefRepresentation": "false",
            "populateHierarchy": "false",
            "max": "2",
        })
        groups = self.admin("GET", f"/groups?{query}")[1]
        matches = [group for group in groups if group.get("name") == name and group.get("path") == path]
        if len(matches) != 1:
            raise AuthorityError(f"managed group is absent or ambiguous: {path}")
        return matches[0]

    def group_children(self, parent_id: str) -> list[dict[str, Any]]:
        return self.admin("GET", f"/groups/{urllib.parse.quote(parent_id)}/children?briefRepresentation=false&max=500")[1]

    def managed_groups(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Every supplied collection group, and the branch that holds saved lists."""
        system = self.exact_group("system-collections", "/sekmet/system-collections")
        local = self.exact_group("local-access-models", "/sekmet/local-access-models")
        return self.group_children(system["id"]), local

    def write_models(self, branch: dict[str, Any], models: dict[str, dict[str, Any]]) -> None:
        attributes = {
            name: values
            for name, values in branch.get("attributes", {}).items()
            if not name.startswith(MODEL_ATTRIBUTE_PREFIX)
        }
        for slug, entry in sorted(models.items()):
            attributes[MODEL_ATTRIBUTE_PREFIX + slug] = [
                json.dumps({"name": entry["name"], "collections": sorted(entry["collections"])}, sort_keys=True)
            ]
        body = {**branch, "attributes": attributes}
        self.admin("PUT", f"/groups/{urllib.parse.quote(branch['id'])}", body=body, expected=(204,))
        readback = self.exact_group("local-access-models", "/sekmet/local-access-models")
        if decode_models(readback) != models:
            raise AuthorityError("saved combination readback did not match")

    def memberships(self, user_id: str) -> list[dict[str, Any]]:
        return self.admin("GET", f"/users/{urllib.parse.quote(user_id)}/groups?briefRepresentation=false&max=500")[1]

    def effective_client_roles(self, user_id: str) -> dict[str, list[str]]:
        clients = self.admin("GET", "/clients?max=500")[1]
        result: dict[str, list[str]] = {}
        for client in clients:
            client_id = str(client.get("clientId", ""))
            if not client_id.startswith("sekmet-"):
                continue
            roles = self.admin(
                "GET",
                f"/users/{urllib.parse.quote(user_id)}/role-mappings/clients/{client['id']}/composite",
            )[1]
            if roles:
                result[client_id] = sorted(role["name"] for role in roles)
        return result

    def apply_access(
        self,
        user_id: str,
        selected: set[str],
        roles: dict[str, list[str]],
        catalogue: IAMCatalogue,
        managed: set[str],
        *,
        department: str,
        workplace: str,
        enable: bool,
        profile: dict[str, str] | None = None,
        specialities: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        """Move one account to exactly `selected`, verify, then commit its state.

        Creation, enablement and reassignment are the same transition, so they
        share one implementation. The account is disabled for the whole mutation
        window, and any failure strips its managed membership and leaves it
        disabled - a half-assigned account cannot survive the request that made
        it.
        """
        user = self.admin("GET", f"/users/{urllib.parse.quote(user_id)}")[1]
        if specialities is None:
            existing = user.get("attributes") or {}
            specialities = speciality_attributes(
                roles, catalogue, (existing.get(PRIMARY_SPECIALITY_ATTRIBUTE) or [""])[0],
                existing.get(ADDITIONAL_SPECIALITIES_ATTRIBUTE) or [],
            )
        user["enabled"] = False
        self.admin("PUT", f"/users/{urllib.parse.quote(user_id)}", body=user, expected=(204,))
        try:
            current = {group["id"] for group in self.memberships(user_id) if group["id"] in managed}
            for group_id in sorted(current - selected):
                self.admin("DELETE", f"/users/{urllib.parse.quote(user_id)}/groups/{group_id}", expected=(204,))
            for group_id in sorted(selected - current):
                self.admin("PUT", f"/users/{urllib.parse.quote(user_id)}/groups/{group_id}", expected=(204,))
            self.set_onboarding(user_id, roles, catalogue, department, workplace, specialities)
            if profile:
                updated = self.admin("GET", f"/users/{urllib.parse.quote(user_id)}")[1]
                updated.update(profile)
                self.admin("PUT", f"/users/{urllib.parse.quote(user_id)}", body=updated, expected=(204,))
            user = self.verify_assignments(user_id, selected, roles, catalogue, department, workplace, profile,
                                           specialities)
            user["enabled"] = bool(enable and selected)
            self.admin("PUT", f"/users/{urllib.parse.quote(user_id)}", body=user, expected=(204,))
            return user
        except Exception:
            self.strip_access(user_id, managed)
            raise

    def strip_access(self, user_id: str, managed: set[str]) -> None:
        """Leave an account inert: no managed membership, disabled.

        Compensation must never mask the failure that triggered it, so every
        step is attempted and its own error is swallowed.
        """
        try:
            memberships = self.memberships(user_id)
        except Exception:
            memberships = []
        for group in memberships:
            if group.get("id") in managed:
                try:
                    self.admin("DELETE", f"/users/{urllib.parse.quote(user_id)}/groups/{group['id']}", expected=(204,))
                except Exception:
                    pass
        try:
            user = self.admin("GET", f"/users/{urllib.parse.quote(user_id)}")[1]
            if user.get("enabled"):
                user["enabled"] = False
                self.admin("PUT", f"/users/{urllib.parse.quote(user_id)}", body=user, expected=(204,))
        except Exception:
            pass

    def set_onboarding(self, user_id: str, roles: dict[str, list[str]], catalogue: IAMCatalogue,
                       department: str, workplace: str,
                       specialities: dict[str, list[str]] | None = None) -> None:
        user = self.admin("GET", f"/users/{user_id}")[1]
        attributes = user.setdefault("attributes", {})
        attributes.setdefault("gender", ["O"])
        attributes.pop("provider_role_uuid", None)
        attributes.pop(PRIMARY_SPECIALITY_ATTRIBUTE, None)
        attributes.pop(ADDITIONAL_SPECIALITIES_ATTRIBUTE, None)
        attributes.update(onboarding_attributes(roles, catalogue))
        attributes.update(specialities or {})
        attributes[DEPARTMENT_ATTRIBUTE] = [department]
        attributes[WORKPLACE_ATTRIBUTE] = [workplace]
        self.admin("PUT", f"/users/{user_id}", body=user, expected=(204,))

    def verify_assignments(self, user_id: str, selected: set[str], roles: dict[str, list[str]], catalogue: IAMCatalogue,
                           department: str, workplace: str, profile: dict[str, str] | None = None,
                           specialities: dict[str, list[str]] | None = None) -> dict[str, Any]:
        memberships = {group["id"] for group in self.memberships(user_id)}
        user = self.admin("GET", f"/users/{user_id}")[1]
        expected_attributes = onboarding_attributes(roles, catalogue)
        expected_attributes.update(specialities or {})
        expected_attributes[DEPARTMENT_ATTRIBUTE] = [department]
        expected_attributes[WORKPLACE_ATTRIBUTE] = [workplace]
        actual = user.get("attributes", {})
        if (memberships != selected or self.effective_client_roles(user_id) != roles
                or any(actual.get(name) != value for name, value in expected_attributes.items())
                or any(user.get(name) != value for name, value in (profile or {}).items())
                or ("provider_role_uuid" not in expected_attributes and actual.get("provider_role_uuid"))
                or any(actual.get(name) for name in (PRIMARY_SPECIALITY_ATTRIBUTE, ADDITIONAL_SPECIALITIES_ATTRIBUTE)
                       if name not in expected_attributes)
                or actual.get("gender") not in (["M"], ["F"], ["O"])):
            raise AuthorityError("native onboarding or access readback did not match; account remains disabled")
        return user


class Sessions:
    def __init__(self):
        self._values: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def create(self, value: dict[str, Any]) -> str:
        identifier = secrets.token_urlsafe(32)
        with self._lock:
            self._values[identifier] = {**value, "expires": time.time() + SESSION_SECONDS}
        return identifier

    def get(self, identifier: str) -> dict[str, Any] | None:
        with self._lock:
            value = self._values.get(identifier)
            if not value or value["expires"] < time.time():
                self._values.pop(identifier, None)
                return None
            return value

    def drop(self, identifier: str) -> None:
        with self._lock:
            self._values.pop(identifier, None)


class AuthorityHandler(BaseHTTPRequestHandler):
    server_version = "SEKMETAuthority/1"
    settings: Settings
    keycloak: Keycloak
    sessions: Sessions
    catalogue: IAMCatalogue
    apps_document: str

    def log_message(self, message: str, *args: object) -> None:
        print(json.dumps({"event": "http", "client": self.client_address[0], "message": message % args}))

    def _cookie(self) -> str:
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return jar[SESSION_COOKIE].value if SESSION_COOKIE in jar else ""

    def _session(self) -> dict[str, Any] | None:
        return self.sessions.get(self._cookie())

    def _viewer(self) -> dict[str, Any] | None:
        """Any authenticated staff member. Authorization stays with _operator()."""
        session = self._session()
        # A session holding only a pending OAuth state is not signed in.
        if not session or not session.get("sub"):
            self._redirect("/authority/login")
            return None
        return session

    def _operator(self) -> dict[str, Any] | None:
        session = self._session()
        if not session or not session.get("sub"):
            self._redirect("/authority/login")
            return None
        roles = set(session.get("roles", []))
        clinical_roles = set(session.get("clinical_roles", []))
        if not operator_allowed(roles, clinical_roles):
            self._page("Forbidden", "Your Keycloak role does not permit this operation.", status=403)
            return None
        return session

    def _fresh_operator(self, session: dict[str, Any]) -> dict[str, Any]:
        sub = session.get("sub")
        if not isinstance(sub, str) or not sub:
            raise AuthorityError("delegated IAM actor is unavailable")
        user = self.keycloak.admin("GET", f"/users/{urllib.parse.quote(sub, safe='')}")[1]
        if not isinstance(user, dict) or user.get("id") != sub or user.get("enabled") is not True:
            raise AuthorityError("operator account is disabled or unavailable")
        roles = self.keycloak.effective_client_roles(sub)
        authority_roles = set(roles.get(self.settings.client_id, []))
        clinical_roles = set(roles.get("sekmet-clinical", []))
        if not operator_allowed(authority_roles, clinical_roles):
            raise AuthorityError("Your Keycloak role does not permit this operation.")
        return {**session, "username": user.get("username", ""),
                "roles": sorted(authority_roles), "clinical_roles": sorted(clinical_roles)}

    def _render_error(self, exc: Exception, values: dict[str, list[str]] | None = None) -> None:
        delegated = DELEGATION.get()
        correlation_id = delegated[1] if delegated else secrets.token_hex(4).upper()
        raw_msg = str(exc)
        client_ip = getattr(self, "client_address", ["-"])[0] if hasattr(self, "client_address") else "-"
        print(json.dumps({"event": "authority_error", "correlation_id": correlation_id, "client": client_ip, "error": raw_msg}))
        translated_en = raw_msg
        translated_ar = raw_msg
        if "already exists" in raw_msg or "409" in raw_msg:
            translated_en = "A user or role with this name already exists."
            translated_ar = "يوجد مستخدم أو دور بهذا الاسم بالفعل."
        elif "403" in raw_msg or "access_denied" in raw_msg or "not permit" in raw_msg:
            translated_en = "Operation not permitted by policy."
            translated_ar = "العملية غير مسموح بها وفقًا لسياسة الصلاحيات."
        elif "unavailable" in raw_msg:
            translated_en = "The requested service is temporarily unavailable."
            translated_ar = "الخدمة المطلوبة غير متوفرة حالياً."
        else:
            translated_ar = ARABIC.get(raw_msg, raw_msg)
        msg = translated_ar if self._language() == "ar" else translated_en
        ref_label = "معرّف المرجع" if self._language() == "ar" else "Correlation ID"
        if values is not None:
            operator = self._session()
            route = urllib.parse.urlparse(self.path).path
            if operator and operator_allowed(set(operator.get("roles", [])), set(operator.get("clinical_roles", []))):
                try:
                    groups, branch, permitted = self._available_groups(operator)
                    notice = f"{msg} · {ref_label}: {correlation_id}"
                    if route == "/authority/users":
                        self._page("Create login", self._create_content(operator, groups, branch, values, notice),
                                   status=400, operator=operator)
                        return
                    if route.startswith("/authority/users/") and route.endswith("/groups"):
                        user_id = route.split("/")[-2]
                        user = self.keycloak.admin("GET", f"/users/{user_id}")[1]
                        memberships = self.keycloak.memberships(user_id)
                        self._guard_target(operator, user, memberships)
                        profile = {key: form_value(values, key) for key in ("firstName", "lastName", "email")}
                        content = self._manage_access_form(
                            operator, user_id, groups, branch, permitted, set(values.get("group", [])),
                            profile, form_value(values, "department"), form_value(values, "workplace"), notice,
                            specialities=values,
                        )
                        self._page(f"{self._label('Login')} {user.get('username','')}", content,
                                   status=400, operator=operator)
                        return
                except AuthorityError:
                    pass
        content = f'<p>{html.escape(msg)}</p><p><small>{ref_label}: {correlation_id}</small></p>'
        self._page("Request rejected", content, status=400, operator=self._session())

    def _send(self, status: int, body: str, content_type: str = "text/html; charset=utf-8", *, nonce: str = "", language_cookie: str = "", branding: bool = False) -> None:
        payload = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        script_sources = "'self' " if branding else ""
        script_policy = f"; script-src {script_sources}'nonce-{nonce}'" if nonce else ""
        asset_policy = "; img-src 'self'; font-src 'self'" if branding else ""
        style_policy = "'self' 'unsafe-inline'" if branding else "'unsafe-inline'"
        self.send_header("Content-Security-Policy", f"default-src 'none'; style-src {style_policy}; form-action 'self'; base-uri 'none'; frame-ancestors 'none'" + script_policy + asset_policy)
        if language_cookie:
            self.send_header("Set-Cookie", language_cookie)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _page(self, title: str, content: str, *, status: int = 200, operator: dict[str, Any] | None = None) -> None:
        arabic = self._language() == "ar"
        direction = "rtl" if arabic else "ltr"
        if arabic:
            title = ARABIC.get(title, title)
            content = ARABIC.get(content, content)
        nav = ""
        if operator:
            labels = ("المستخدمون", "قوالب الأدوار", "تسجيل الخروج") if arabic else ("Users", "Role templates", "Logout")
            here = urllib.parse.urlparse(self.path).path
            users_current = ' aria-current="page"' if here.startswith("/authority/users") or here == "/authority/" else ""
            models_current = ' aria-current="page"' if here.startswith("/authority/models") else ""
            nav = f'<nav><a href="/authority/"{users_current}>{labels[0]}</a> <a href="/authority/models"{models_current}>{labels[1]}</a> <a href="/authority/logout">{labels[2]}</a></nav>'
        language = "ar" if arabic else "en"
        nonce = secrets.token_urlsafe(24)
        switch = urllib.parse.urlparse(self.path).path
        language_nav = f'<nav aria-label="Language"><a href="{html.escape(switch)}?lang=en" lang="en">English</a><a href="{html.escape(switch)}?lang=ar" lang="ar">العربية</a></nav>'
        document = f"""<!doctype html><html lang="{language}" dir="{direction}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)} · SEKMET</title>
<style>
:root{{--paper:#f7f7f4;--surface:#fff;--sunk:#efefea;--ink:#15171c;--ink-2:#4b505a;--ink-3:#787e8a;
--rule:#dedcd6;--rule-2:#c7c4bb;--accent:#1d4f9f;--accent-soft:#e7edf8;--accent-ink:#17407f;
--danger:#9d2b2b;--danger-soft:#f9e6e4;--good:#2f6b45;--good-soft:#e4f0e8;
--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace}}
*{{box-sizing:border-box}}
body{{font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;max-width:72rem;margin:0 auto;
padding:2rem 1.25rem 4rem;color:var(--ink);background:var(--paper)}}
header{{display:flex;flex-direction:column;gap:.7rem;margin-bottom:1.6rem;
border-bottom:2px solid var(--ink);padding-bottom:1rem}}
h1{{font-size:1.75rem;margin:0;font-weight:650;letter-spacing:-.01em}}
h2{{font-size:1.05rem;margin:0 0 .5rem;font-weight:650}}
h3{{font-size:.76rem;font-family:var(--mono);letter-spacing:.1em;text-transform:uppercase;
color:var(--ink-3);margin:1.4rem 0 .5rem;font-weight:500}}
nav{{display:flex;gap:.25rem;flex-wrap:wrap}}
nav a{{color:var(--ink-2);text-decoration:none;padding:.35rem .7rem;border-radius:4px;font-size:.92rem}}
nav a:hover{{background:var(--sunk);color:var(--ink)}}
nav a[aria-current="page"]{{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}}
nav[aria-label="Language"]{{gap:.6rem}}
nav[aria-label="Language"] a{{padding:.1rem .3rem;font-size:.82rem;color:var(--ink-3)}}
main{{display:flex;flex-direction:column;gap:1.1rem}}
table{{border-collapse:collapse;width:100%;background:var(--surface);
border:1px solid var(--rule);border-radius:5px;overflow:hidden}}
th{{text-align:start;font-family:var(--mono);font-size:.68rem;letter-spacing:.08em;
text-transform:uppercase;color:var(--ink-3);padding:.65rem .8rem;font-weight:500;
border-bottom:1px solid var(--rule-2)}}
td{{padding:.55rem .8rem;border-bottom:1px solid var(--rule);vertical-align:middle}}
tr:last-child td{{border-bottom:0}}
tbody tr:hover td,table tr:hover td{{background:var(--sunk)}}
.uid,td:first-child{{font-family:var(--mono);font-size:.88rem}}
.chip{{display:inline-block;font-family:var(--mono);font-size:.67rem;letter-spacing:.05em;
text-transform:uppercase;padding:.18em .5em;border-radius:3px;font-weight:600}}
.chip-on{{background:var(--good-soft);color:var(--good)}}
.chip-off{{background:var(--danger-soft);color:var(--danger)}}
label{{display:block;margin:.75rem 0}}
form>label{{display:grid;gap:.25rem;max-width:26rem;font-size:.9rem;color:var(--ink-2)}}
input,select,button{{font:inherit}}
input[type=text],input[type=email],input[type=password],input:not([type]){{
padding:.45rem .55rem;border:1px solid var(--rule-2);border-radius:4px;
background:var(--surface);color:var(--ink);width:100%}}
input:focus-visible,button:focus-visible,a:focus-visible,summary:focus-visible{{
outline:2px solid var(--accent);outline-offset:2px}}
button{{padding:.45rem .9rem;border:1px solid var(--accent);border-radius:4px;
background:var(--accent);color:#fff;font-weight:600;cursor:pointer}}
button:hover{{background:var(--accent-ink)}}
button.quiet{{background:var(--surface);color:var(--ink-2);border-color:var(--rule-2)}}
button.quiet:hover{{background:var(--sunk);color:var(--ink)}}
button.danger{{background:var(--surface);color:var(--danger);border-color:var(--danger)}}
button.danger:hover{{background:var(--danger-soft)}}
fieldset{{margin:1rem 0;border:1px solid var(--rule);border-radius:5px;
padding:.8rem 1rem;background:var(--surface)}}
legend{{font-weight:600;font-size:.92rem;padding:0 .35rem}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere}}
details{{margin:.7rem 0}}
small{{display:block;font-size:.82rem;color:var(--ink-3);line-height:1.45}}
small.where{{color:var(--accent-ink)}}
.error{{color:var(--danger)}}.planned{{color:var(--ink-3)}}
.models{{max-height:52vh;overflow-y:auto;border:1px solid var(--rule);border-radius:4px;
padding:.2rem .8rem;margin-top:.4rem;background:var(--surface)}}
.models fieldset{{margin:.5rem 0;border:0;border-top:1px solid var(--rule);
padding:.5rem 0 0;background:none;border-radius:0}}
.models legend{{font-weight:600;padding:0;font-size:.85rem;color:var(--ink-2)}}
.models label{{margin:.55rem 0}}
.models label:has(input[name]){{padding-inline-start:1.5rem;position:relative}}
.models label:has(input[name]) input{{position:absolute;inset-inline-start:0;top:.25rem}}
.actions{{position:sticky;bottom:0;z-index:2;background:var(--paper);
border-top:2px solid var(--accent);padding:.75rem 0;margin-top:.4rem;
display:flex;gap:.8rem;align-items:center;flex-wrap:wrap}}
.actions .summary{{font-size:.86rem;color:var(--accent-ink);flex:1;min-width:12rem}}
.tabs{{display:flex;gap:.25rem;border-bottom:2px solid var(--rule-2);margin:.4rem 0 1rem;flex-wrap:wrap}}
.tabs button{{background:var(--sunk);color:var(--ink-3);border:1px solid var(--rule-2);
border-bottom:0;border-radius:4px 4px 0 0;margin-bottom:-2px;font-weight:500;padding:.4rem .9rem}}
.tabs button[aria-selected="true"]{{background:var(--surface);color:var(--accent-ink);
border-bottom:2px solid var(--surface);font-weight:650}}
.picker{{display:flex;gap:.3rem;flex-wrap:wrap;margin-bottom:.6rem;
position:sticky;top:0;z-index:1;background:var(--surface);padding:.5rem 0 .4rem;
border-bottom:1px solid var(--rule)}}
.picker button{{background:var(--surface);color:var(--ink-2);border:1px solid var(--rule-2);
border-radius:4px;font-weight:500;font-size:.86rem;padding:.35rem .7rem}}
.picker button[aria-selected="true"]{{background:var(--accent-soft);color:var(--accent-ink);
border-color:var(--accent);font-weight:650}}
.picker .count{{font-family:var(--mono);font-size:.72rem;margin-inline-start:.4rem;
unicode-bidi:isolate;background:var(--accent);color:#fff;border-radius:2px;
padding:0 .3em;font-weight:600}}
.picker .count:empty{{display:none}}
.facts{{display:flex;gap:.6rem 1.6rem;flex-wrap:wrap;align-items:center;
background:var(--surface);border:1px solid var(--rule);border-radius:5px;padding:.7rem .9rem}}
.facts div{{display:flex;gap:.45rem;align-items:baseline;font-size:.92rem}}
.facts dt,.facts .k{{font-family:var(--mono);font-size:.68rem;letter-spacing:.08em;
text-transform:uppercase;color:var(--ink-3)}}
@media (prefers-color-scheme:dark){{
:root{{--paper:#111317;--surface:#181b21;--sunk:#1f232a;--ink:#eceef2;--ink-2:#a8afbc;
--ink-3:#79818f;--rule:#2a2f38;--rule-2:#3a414d;--accent:#3d74c9;--accent-soft:#1a2740;
--accent-ink:#9bbcf0;--danger:#e08a84;--danger-soft:#331d1c;--good:#7bbf95;--good-soft:#17291e}}
button{{color:#0d1016}}
}}
</style>
<body><header>{language_nav}<h1>{html.escape(title)}</h1>{nav}</header><main>{content}</main><script nonce="{nonce}">{CHOICE_SCRIPT}</script></body></html>"""
        settings = getattr(self, "settings", None)
        pub_host = (urllib.parse.urlparse(settings.public_url).hostname or "") if settings else ""
        cookie_domain = os.environ.get("SEKMET_COOKIE_DOMAIN", "").strip()
        if not cookie_domain and pub_host and "." in pub_host and not re.fullmatch(r"\d+(?:\.\d+){3}", pub_host):
            parts = pub_host.split(".")
            second_level = {"co", "com", "org", "net", "gov", "edu", "ac", "mil", "med", "hosp"}
            keep = 3 if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in second_level else 2
            if len(parts) >= keep:
                cookie_domain = "." + ".".join(parts[-keep:])
        domain_part = f"; Domain={cookie_domain}" if cookie_domain else ""
        self._send(status, document, nonce=nonce, language_cookie=f"sekmet-language={language}{domain_part}; Path=/; Max-Age=31536000; Secure; SameSite=Lax")

    def _language(self) -> str:
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        requested = form_value(query, "lang")
        if requested in {"en", "ar"}:
            return requested
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        if "sekmet-language" in jar and jar["sekmet-language"].value in {"en", "ar"}:
            return jar["sekmet-language"].value
        return "ar" if self.headers.get("Accept-Language", "").lower().startswith("ar") else "en"

    def _tr(self, english: str, arabic: str) -> str:
        return arabic if self._language() == "ar" else english

    def _label(self, english: str) -> str:
        return html.escape(self._tr(english, ARABIC.get(english, english)))

    def _redirect(self, location: str, *, cookie: str | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _form(self) -> dict[str, list[str]]:
        length = min(int(self.headers.get("Content-Length", "0")), 64 * 1024)
        return urllib.parse.parse_qs(self.rfile.read(length).decode(), keep_blank_values=True)

    def _csrf(self, session: dict[str, Any], values: dict[str, list[str]]) -> None:
        if not secrets.compare_digest(str(session.get("csrf", "")), form_value(values, "csrf")):
            raise AuthorityError("invalid form token")

    def _workplace_names(self, collections: list[dict[str, Any]], language: str) -> list[str]:
        """The screens a role's holder actually works in, named as the contract names them.

        The staff contract already records, for every collection, which
        application and which screen its holder works in - that is what the
        coherence gate enforces. None of it used to reach the person granting
        the role, so an administrator picked "Nurse" with no way to see that it
        opens the service queue and the ward. This reads that same declaration;
        it derives nothing and grants nothing.
        """
        names: list[str] = []
        for item in collections:
            for workplace in item.get("workplaces") or []:
                application = self.catalogue.applications_by_id.get(workplace.get("application")) or {}
                for workspace in application.get("workspaces", []):
                    if workspace.get("path") == workplace.get("path"):
                        label = (workspace.get("label") or {}).get(language)
                        if label and label not in names:
                            names.append(label)
        return names

    def _choices(
        self,
        groups: list[dict[str, Any]],
        models: dict[str, dict[str, Any]] | None = None,
        *,
        name: str = "group",
        selected: set[str] | None = None,
    ) -> str:
        selected = selected or set()
        language = self._tr("en", "ar")
        entries: list[tuple[str, str, list[str], bool]] = []
        for group_id, group in self.catalogue.approved(groups).items():
            names = self.catalogue.collection_ids(group)
            entries.append((group_id, self.catalogue.collections[names[0]]["label"][language], names, False))
        for slug, entry in sorted((models or {}).items()):
            entries.append((MODEL_SELECTION_PREFIX + slug, entry["name"], entry["collections"], True))
        domains: dict[str, list[str]] = {}
        for value, label, collection_ids, saved in entries:
            if any(key not in self.catalogue.collections for key in collection_ids):
                raise AuthorityError("access model references an unknown staff collection")
            collections = [self.catalogue.collections[key] for key in collection_ids]
            descriptions = " ".join(item["description"][language] for item in collections)
            apps = sorted({self.catalogue.models[grant]["applicationId"] for item in collections for grant in item["grants"]})
            if not apps:
                apps = ["launcher"]
            domain = "saved" if saved else next(app for app in APPLICATION_LABELS if app in apps)
            app_labels = [self._tr(*APPLICATION_LABELS[app]) for app in apps]
            checked = " checked" if value in selected else ""
            places = self._workplace_names(collections, language)
            where = (
                f'<small class="where">{html.escape(self._tr("Works in", "يعمل في"))}: '
                f'{html.escape("، ".join(places) if language == "ar" else ", ".join(places))}</small>'
                if places else ""
            )
            source_ids = ",".join(collection_ids)
            domains.setdefault(domain, []).append(f'<label><input type="checkbox" aria-label="{html.escape(label, quote=True)}" name="{html.escape(name, quote=True)}" value="{html.escape(value, quote=True)}" data-collections="{html.escape(source_ids, quote=True)}"{checked}> <strong>{html.escape(label)}</strong>{where}<small>{html.escape(" · ".join(app_labels))}</small><small>{html.escape(descriptions)}</small></label>')
        sections = []
        section_titles: list[tuple[str, str]] = []
        for domain in (*APPLICATION_LABELS, "saved"):
            if domain not in domains:
                continue
            label = self._tr("Saved role combinations", "مجموعات الأدوار المحفوظة") if domain == "saved" else self._tr(*APPLICATION_LABELS[domain])
            all_label = self._tr("Select all in this section", "تحديد جميع أدوار هذا القسم")
            section_titles.append((domain, label))
            sections.append(f'<fieldset data-role-domain="{domain}"><legend>{html.escape(label)}</legend><label><input type="checkbox" aria-label="{html.escape(all_label, quote=True)}" data-select-all> {all_label}</label>{"".join(domains[domain])}</fieldset>')
        explanation = self._tr("Select one or more staff roles. Each choice shows the applications it opens and the work it permits. Multiple choices combine their permissions. A cross-application role grants access to every application listed. Technical roles cannot be selected here.", "اختر دورًا واحدًا أو أكثر للموظف. يوضح كل خيار التطبيقات المتاحة والمهام المسموح بها. تجمع الخيارات المتعددة صلاحيات الأدوار المختارة. يتيح الدور الذي يشمل عدة تطبيقات الوصول إلى جميع التطبيقات المذكورة. لا يمكن اختيار الأدوار التقنية هنا.")
        picker = ""
        if len(sections) > 1:
            buttons = "".join(
                f'<button type="button" role="tab" data-domain-tab="{html.escape(domain, quote=True)}">'
                f'{html.escape(title)}<span class="count" data-domain-count="{html.escape(domain, quote=True)}"></span></button>'
                for domain, title in section_titles
            )
            picker = f'<div class="picker" role="tablist" aria-label="{html.escape(self._tr("Applications", "التطبيقات"), quote=True)}" hidden>{buttons}</div>'
        return f'<p>{explanation}</p>' + picker + "".join(sections)

    def _assignment_fields(self, groups: dict[str, dict[str, Any]], *, department: str = "",
                           workplace: str = "") -> str:
        language = self._tr("en", "ar")
        departments = ['<option value="">' + html.escape(self._tr("Choose department", "اختر القسم")) + '</option>']
        for item in self.catalogue.departments.values():
            selected = ' selected' if item["id"] == department else ''
            departments.append(
                f'<option value="{html.escape(item["id"], quote=True)}"{selected}>'
                f'{html.escape(item["label"][language])}</option>'
            )
        names = {group["name"] for group in groups.values()}
        desks = ['<option value="">' + html.escape(self._tr("Choose primary workplace", "اختر مساحة العمل الأساسية")) + '</option>']
        for key, (collection, app, declared) in self.catalogue.desks(names).items():
            screen = next(item for item in app["workspaces"] if item["path"] == declared["path"])
            label = f'{collection["label"][language]} · {screen["label"][language]}'
            selected = ' selected' if key == workplace else ''
            allowed = ",".join(collection.get("departments") or [])
            desks.append(
                f'<option value="{html.escape(key, quote=True)}" data-collection="{html.escape(collection["id"], quote=True)}"'
                f' data-departments="{html.escape(allowed, quote=True)}"{selected}>{html.escape(label)}</option>'
            )
        return (
            f'<label>{self._tr("Department", "القسم")} <select name="department" required>{"".join(departments)}</select></label>'
            f'<label>{self._tr("Primary workplace", "مساحة العمل الأساسية")} <select name="workplace" required>{"".join(desks)}</select></label>'
            f'<p class="muted">{self._tr("Other permitted workplaces stay available on the launcher.", "تبقى مساحات العمل الأخرى المسموح بها متاحة في بوابة التطبيقات.")}</p>'
        )

    def _speciality_fields(self, values: dict[str, list[str]]) -> str:
        primary = (values.get(PRIMARY_SPECIALITY_ATTRIBUTE) or [""])[0]
        additional = set(values.get(ADDITIONAL_SPECIALITIES_ATTRIBUTE) or [])
        options = ['<option value="">' + self._tr("Choose speciality", "اختر التخصص") + '</option>']
        extra = []
        arabic = self._tr("en", "ar") == "ar"
        for item in sorted(self.catalogue.specialities.values(), key=lambda value: value["name"]):
            uuid = html.escape(item["uuid"], quote=True)
            label = html.escape(SPECIALITY_ARABIC.get(item["name"], item["name"]) if arabic else item["name"])
            options.append(f'<option value="{uuid}"{" selected" if item["uuid"] == primary else ""}>{label}</option>')
            extra.append(f'<option value="{uuid}"{" selected" if item["uuid"] in additional else ""}>{label}</option>')
        return (
            f'<fieldset><legend>{self._tr("Clinical specialities", "التخصصات السريرية")}</legend>'
            f'<label>{self._tr("Primary speciality", "التخصص الأساسي")} '
            f'<select name="{PRIMARY_SPECIALITY_ATTRIBUTE}">{"".join(options)}</select></label>'
            f'<label>{self._tr("Additional specialities", "التخصصات الإضافية")} '
            f'<select name="{ADDITIONAL_SPECIALITIES_ATTRIBUTE}" multiple size="6">{"".join(extra)}</select></label>'
            f'<p class="muted">{self._tr("For Doctor and Radiologist accounts. Changes take effect at the clinician’s next OpenMRS sign-in; an appointment also needs provider availability.", "لحسابات الأطباء وأطباء الأشعة. تسري التغييرات عند تسجيل دخول الطبيب التالي إلى السجل الطبي، ويتطلب الحجز توفر مقدم الخدمة أيضًا.")}</p>'
            '</fieldset>'
        )

    def _create_content(self, operator: dict[str, Any], groups: list[dict[str, Any]],
                        branch: dict[str, Any], values: dict[str, list[str]] | None = None,
                        error: str = "") -> str:
        values = values or {}
        selected = set(values.get("group", []))
        choices = self._choices(groups, decode_models(branch), selected=selected)
        permitted = self.catalogue.approved(groups)
        assignment = self._assignment_fields(permitted, department=form_value(values, "department"),
                                             workplace=form_value(values, "workplace"))
        field = lambda name: html.escape(form_value(values, name), quote=True)
        banner = f'<p role="alert" class="error">{html.escape(error)}</p>' if error else ''
        return (
            f'{banner}<form method="post" action="/authority/users">'
            f'<input type="hidden" name="csrf" value="{html.escape(operator["csrf"], quote=True)}">'
            f'<label>{self._label("Username")} <input name="username" value="{field("username")}" required></label>'
            f'<label>{self._label("First name")} <input name="firstName" value="{field("firstName")}" required></label>'
            f'<label>{self._label("Last name")} <input name="lastName" value="{field("lastName")}" required></label>'
            f'<label>{self._label("Email")} <input name="email" type="email" value="{field("email")}" required></label>'
            f'<label>{self._label("Temporary password")} <input name="password" type="password" autocomplete="new-password" minlength="12" required></label>'
            f'<fieldset><legend>{self._label("Roles")}</legend><div class="models">{choices}</div></fieldset>'
            f'{assignment}'
            f'{self._speciality_fields(values)}'
            f'<p>{self._tr("The employee must change this temporary password at first login. The account is enabled only after its roles and onboarding prerequisites are verified.", "يجب على الموظف تغيير كلمة المرور المؤقتة عند أول تسجيل دخول. لا يتم تفعيل الحساب إلا بعد التحقق من الأدوار ومتطلبات تجهيز الحساب.")}</p>'
            f'<div class="actions"><span class="summary" data-selection-summary data-prefix="{self._label("Selected")}" data-empty="{self._label("No roles selected")}"></span><button>{self._label("Create login")}</button></div>'
            '</form>'
        )

    def _manage_access_form(self, operator: dict[str, Any], user_id: str,
                            groups: list[dict[str, Any]], branch: dict[str, Any],
                            permitted: dict[str, dict[str, Any]], selected: set[str],
                            profile: dict[str, str], department: str, workplace: str,
                            error: str = "", *, specialities: dict[str, list[str]] | None = None) -> str:
        choices = self._choices(groups, decode_models(branch), selected=selected)
        assignment = self._assignment_fields(permitted, department=department, workplace=workplace)
        field = lambda name: html.escape(profile.get(name, ""), quote=True)
        banner = f'<p role="alert" class="error">{html.escape(error)}</p>' if error else ''
        return (
            f'{banner}<section data-pane="access"><form method="post" action="/authority/users/{html.escape(user_id, quote=True)}/groups">'
            f'<input type="hidden" name="csrf" value="{html.escape(operator["csrf"], quote=True)}">'
            f'<fieldset><legend>{self._label("Identity")}</legend>'
            f'<label>{self._label("First name")} <input name="firstName" value="{field("firstName")}" required></label>'
            f'<label>{self._label("Last name")} <input name="lastName" value="{field("lastName")}" required></label>'
            f'<label>{self._label("Email")} <input name="email" type="email" value="{field("email")}" required></label></fieldset>'
            f'<fieldset><legend>{self._label("Roles")}</legend><div class="models">{choices}</div></fieldset>'
            f'{assignment}'
            f'{self._speciality_fields(specialities or {})}'
            f'<div class="actions"><span class="summary" data-selection-summary data-prefix="{self._label("Selected")}" data-empty="{self._label("No roles selected")}"></span>'
            f'<button>{self._tr("Save account", "حفظ الحساب")}</button></div></form></section>'
        )

    def _selection(
        self,
        values: dict[str, list[str]],
        *,
        name: str = "group",
        allow_empty: bool = False,
        operator: dict[str, Any] | None = None,
    ) -> tuple[dict[str, dict[str, Any]], set[str], dict[str, list[str]]]:
        """Resolve a form selection into approved supplied-collection group ids.

        A saved combination expands to the collections it names, so membership
        is only ever a supplied collection group. Nothing is created here.
        """
        system, branch = self.keycloak.managed_groups()
        permitted = self.catalogue.approved(system)
        if operator and clerk_only(operator):
            permitted = {
                identifier: group for identifier, group in permitted.items()
                if self.catalogue.collections[group["name"]].get("assignmentTier", "ordinary") == "ordinary"
            }
        models = decode_models(branch)
        by_name = {group["name"]: group_id for group_id, group in permitted.items()}
        resolved: set[str] = set()
        for value in set(values.get(name, [])):
            if value.startswith(MODEL_SELECTION_PREFIX):
                entry = models.get(value[len(MODEL_SELECTION_PREFIX):])
                if entry is None:
                    raise AuthorityError("local access model is unavailable")
                names = entry["collections"]
            elif value in permitted:
                names = self.catalogue.collection_ids(permitted[value])
            else:
                raise AuthorityError("select only approved assignable access models")
            for collection in names:
                if collection not in by_name:
                    raise AuthorityError("local models may compose only active supplied collections")
                resolved.add(by_name[collection])
        if not resolved and not allow_empty:
            raise AuthorityError("select only approved assignable access models")
        roles = compile_role_union([permitted[group_id] for group_id in resolved])
        return permitted, resolved, roles

    def _guard_target(self, operator: dict[str, Any], user: dict[str, Any],
                      memberships: list[dict[str, Any]]) -> None:
        if protected_user(user, memberships):
            raise AuthorityError("protected profiles and service accounts cannot be managed")
        if clerk_only(operator):
            if user.get("username") == operator.get("username"):
                raise AuthorityError("a clerk cannot change their own account")
            if any(
                self.catalogue.collections.get(group.get("name", ""), {}).get("assignmentTier") == "administrator"
                for group in memberships
            ):
                raise AuthorityError("administrator staff accounts require an administrator")

    def _available_groups(self, operator: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, dict[str, Any]]]:
        system, branch = self.keycloak.managed_groups()
        permitted = self.catalogue.approved(system)
        if clerk_only(operator):
            permitted = {
                identifier: group for identifier, group in permitted.items()
                if self.catalogue.collections[group["name"]].get("assignmentTier", "ordinary") == "ordinary"
            }
        return [group for group in system if group["id"] in permitted], branch, permitted

    def _assignment_from_values(self, values: dict[str, list[str]], selected: set[str],
                                permitted: dict[str, dict[str, Any]]) -> tuple[str, str]:
        names = {permitted[identifier]["name"] for identifier in selected}
        return self.catalogue.assignment(names, form_value(values, "department"), form_value(values, "workplace"))

    def _inventory(self) -> str:
        sections = []
        supplied = {grant for item in self.catalogue.collections.values() if item.get("assignable") is True for grant in item["grants"]}
        for app in self.catalogue.applications:
            app_id = app["id"]
            inventory = self.catalogue.inventories[app_id]
            native = self.catalogue.native.get(app_id, inventory)
            containers = native.get("containers", inventory.get("nativeRoles", inventory.get("nativeAccessModels", [])))
            reviewed = {model.get("nativeContainerId", model.get("name")) for key, model in self.catalogue.models.items() if key in supplied and model["applicationId"] == app_id}
            rows = []
            for container in containers:
                native_id = container.get("nativeId", container.get("id", container.get("name", "")))
                label = container.get("name", str(native_id))
                status = self._tr("Reviewed staff collection", "ضمن أدوار الموظفين المعتمدة") if native_id in reviewed else self._tr("Restricted inventory — not assignable here", "جرد مقيد — غير قابل للتعيين هنا")
                inherited = container.get("directContainers", [])
                effective = container.get("effectiveContainers", [])
                direct_permissions = container.get("directPrimitives", [])
                effective_permissions = container.get("effectivePrimitives", container.get("effectivePrimitiveIds", []))
                permissions = effective_permissions or direct_permissions
                detail = {"directInheritance": inherited, "effectiveRoles": effective, "permissions": permissions}
                if app_id == "senaite":
                    role_name = native_id
                    acquired_permissions = sorted(set(
                        item["nativeId"]
                        for item in native.get("acquisitionAssignments", [])
                        if role_name in item.get("containers", [])
                    ))
                    runtime_overrides = [
                        item for item in native.get("runtimeOverrides", [])
                        if role_name in item.get("containers", [])
                    ]
                    detail.update({
                        "directPermissions": direct_permissions,
                        "effectivePermissions": effective_permissions,
                        "acquiredPermissions": acquired_permissions,
                        "runtimeOverrides": runtime_overrides,
                    })
                if container.get("nativeSuperuser"):
                    detail["nativeSuperuser"] = "Native superuser bypass grants every privilege, including future privileges"
                if container.get("clientId"):
                    detail["clientId"] = container["clientId"]
                if container.get("authorizedLabels") is not None:
                    detail["authorizedLabels"] = container["authorizedLabels"]
                rows.append(f'<details><summary>{html.escape(label)} · {html.escape(status)} · {len(permissions)} {self._tr("permissions", "صلاحية")}</summary><pre>{html.escape(json.dumps(detail, ensure_ascii=False, indent=2))}</pre></details>')
            context = {key: native[key] for key in ("runtime", "implicitSessionRoles", "providerRoleClassification", "enforcementConsumers", "acquisitionAssignments", "runtimeOverrides", "resources", "primitives", "machinePrincipals", "otherMachineIdentityClasses", "finding") if key in native}
            if not containers:
                context["inventory"] = inventory
            sections.append(f'<details><summary>{html.escape(app_id)} · {len(containers)} {self._tr("native roles", "دور أصلي")}</summary>{"".join(rows)}<details><summary>{self._tr("Permission definitions, native constraints and capture provenance", "تعريف الصلاحيات والقيود الأصلية ومصدر الجرد")}</summary><pre>{html.escape(json.dumps(context, ensure_ascii=False, indent=2))}</pre></details></details>')
        return f'<h2>{self._tr("Native role inventory", "جرد الأدوار الأصلية")}</h2><p>{self._tr("Technical and system roles are inventory only. Native record rules, workflow state, object permissions and data access still apply. Changes converge at next application login.", "الأدوار التقنية وأدوار النظام للجرد فقط. تظل قواعد السجلات وحالة سير العمل وصلاحيات الكائنات والبيانات سارية. تسري التغييرات عند تسجيل الدخول التالي إلى التطبيق.")}</p>{"".join(sections)}'

    def _workplace_cards(self, held: set[str], admitted_to_iam: bool, primary: str = "",
                         roles_by_client: dict[str, set[str]] | None = None) -> list[str]:
        """One card per workplace a person actually holds and may enter.

        A collection is held through its exact managed Keycloak group. Several
        jobs can share one native role, and support jobs have no native role.

        A workplace that declares admission is rendered only when the person
        passes the same rule enforced by the destination.
        """
        cards = []
        for collection in self.catalogue.access["collections"]:
            if (collection["id"] not in held or collection.get("status") != "active"
                    or collection.get("assignable") is not True):
                continue
            projected = self.catalogue.collection_roles([collection["id"]])
            if roles_by_client is not None and any(
                    not set(names).issubset(roles_by_client.get(client, set()))
                    for client, names in projected.items()):
                continue
            # A collection whose grant spans two systems works in both. Rendering
            # only one leaves its holder with no door into the other.
            for workplace in collection.get("workplaces") or []:
                application = self.catalogue.applications_by_id.get(workplace.get("application"))
                if not application:
                    continue
                if workplace.get("admission") and not admitted_to_iam:
                    continue
                flag = (application.get("launcher") or {}).get("enabledFlag")
                available = flag is None or os.getenv(flag, "true") == "true"
                key = next(
                    key for key, (owner, _, desk) in self.catalogue.desks({collection["id"]}).items()
                    if desk is workplace
                )
                cards.append(self._workplace_card(collection, application, workplace, key,
                                                 available=available, primary=key == primary))
        return cards

    def _workplace_card(self, collection: dict[str, Any], application: dict[str, Any],
                        workplace: dict[str, Any], key: str, *, available: bool, primary: bool = False) -> str:
        launcher = application.get("launcher") or {"title": "SEKMET Staff", "path": workplace["path"]}
        labels = "".join(
            f'<h2 data-lang="{code}"{" hidden" if code == "ar" else ""}>'
            f'{html.escape(collection["label"][code])}</h2>'
            for code in ("en", "ar")
        )
        # A role with two workplaces produced two identical cards - two "Nurse ·
        # SEKMET Clinical" tiles with nothing to choose between them, and the
        # same for the pharmacist and the lab reception clerk. The
        # workspace's own name is already declared in the application registry
        # and is what distinguishes them, so the card says where it goes.
        where = ""
        for workspace in application.get("workspaces", []):
            if workspace.get("path") == workplace.get("path"):
                where = "".join(
                    f'<span data-lang="{code}"{" hidden" if code == "ar" else ""}>'
                    f'{html.escape(workspace["label"][code])}</span>'
                    for code in ("en", "ar")
                )
                break
        attribution = (
            f'<p class="muted"><small>{where} · {html.escape(launcher["title"])}</small></p>'
            if where else
            f'<p class="muted"><small>{html.escape(launcher["title"])}</small></p>'
        )
        primary_label = f'<p class="muted">{self._tr("Primary workplace", "مساحة العمل الأساسية")}</p>' if primary else ''
        if not available:
            note = self._tr("Not enabled in this hospital", "غير مفعّل في هذا المستشفى")
            return (f'<div class="app-card workplace-card" data-card-state="unavailable"'
                    f' data-workplace="{html.escape(key, quote=True)}" aria-disabled="true">'
                    f'{labels}{attribution}{primary_label}<p class="unavailable"><small>{html.escape(note)}</small></p></div>')
        href = self._application_href(launcher, workplace.get("path") or launcher["path"])
        return (f'<a class="app-card workplace-card" data-card-state="available"'
                f' data-workplace="{html.escape(key, quote=True)}"'
                f' href="{html.escape(href, quote=True)}">{labels}{attribution}{primary_label}</a>')

    def _application_href(self, launcher: dict[str, Any], path: str) -> str:
        host_env = launcher.get("hostEnv")
        if not host_env:
            return path
        host = os.getenv(host_env, "")
        accepted = launcher.get("acceptedPortalHost")
        if accepted and self.headers.get("Host", "").split(":")[0] == accepted:
            host = os.getenv(launcher.get("acceptedHostEnv", ""), host)
        return f'{os.getenv("SERVER_SCHEME", "https")}://{host}{path}'

    def _card(self, application: dict[str, Any], *, available: bool) -> str:
        """Render the application's front door.

        Always the application root. An application card means "open this
        application", so it must be the same door for everyone who may open it.
        Only a workplace card is role-specific, and its destination is owned by
        the collection in access-models.json - never by the application
        registry, which describes where an application lives, not where a
        person works.
        """
        launcher = application["launcher"]
        path = launcher["path"]
        language_pair = "".join(
            f'<p data-lang="{code}"{" hidden" if code == "ar" else ""}>{html.escape(launcher["description"][code])}</p>'
            for code in ("en", "ar")
        )
        href = self._application_href(launcher, path)
        if not available:
            note = self._tr("Not enabled in this hospital", "غير مفعّل في هذا المستشفى")
            return (f'<div class="app-card" data-card-state="unavailable" aria-disabled="true">'
                    f'<h2>{html.escape(launcher["title"])}</h2>{language_pair}'
                    f'<p class="unavailable"><small>{html.escape(note)}</small></p></div>')
        return (f'<a class="app-card" data-card-state="available" href="{html.escape(href, quote=True)}">'
                f'<h2>{html.escape(launcher["title"])}</h2>{language_pair}</a>')

    def _staff_access(self, username: str) -> tuple[dict[str, Any], dict[str, set[str]], set[str]]:
        users = self.keycloak.admin("GET", f"/users?{urllib.parse.urlencode({'username': username, 'exact': 'true', 'max': '2'})}")[1]
        if len(users) != 1:
            raise AuthorityError("staff identity is unavailable")
        user_id = users[0]["id"]
        user = self.keycloak.admin("GET", f"/users/{urllib.parse.quote(user_id)}")[1]
        roles = {client: set(names) for client, names in self.keycloak.effective_client_roles(user_id).items()}
        system, _ = self.keycloak.managed_groups()
        permitted = self.catalogue.approved(system)
        memberships = self.keycloak.memberships(user_id)
        held = {permitted[group["id"]]["name"] for group in memberships
                if group["id"] in permitted}
        if protected_user(user, memberships) and not str(user.get("username", "")).startswith("service-account-"):
            # A protected profile is the union of the active hospital
            # collections, provisioned as direct roles without collection
            # groups (access-models.json protectedProfiles), so it holds each
            # collection its roles realize (D221).
            for collection in self.catalogue.access["collections"]:
                if collection.get("status") != "active" or collection.get("assignable") is not True:
                    continue
                projected = self.catalogue.collection_roles([collection["id"]])
                if projected and all(set(names).issubset(roles.get(client, set()))
                                     for client, names in projected.items()):
                    held.add(collection["id"])
        return user, roles, held

    def _assigned_destination(self, user: dict[str, Any], roles: dict[str, set[str]], held: set[str]) -> str:
        primary = ((user.get("attributes") or {}).get(WORKPLACE_ATTRIBUTE) or [""])[0]
        if not primary:
            return ""
        try:
            choice = self.catalogue.desks(held).get(primary)
        except AuthorityError:
            return ""
        if not choice:
            return ""
        collection, application, workplace = choice
        department = ((user.get("attributes") or {}).get(DEPARTMENT_ATTRIBUTE) or [""])[0]
        if department not in self.catalogue.departments or department not in (collection.get("departments") or []):
            return ""
        projected = self.catalogue.collection_roles([collection["id"]])
        if any(not set(names).issubset(roles.get(client, set())) for client, names in projected.items()):
            return ""
        if workplace.get("admission") and not operator_allowed(
                roles.get(self.settings.client_id, set()), roles.get("sekmet-clinical", set())):
            return ""
        launcher = application.get("launcher") or {"path": workplace["path"]}
        flag = launcher.get("enabledFlag")
        if flag and os.getenv(flag, "true") != "true":
            return ""
        return self._application_href(launcher, workplace["path"])

    def _apps(self) -> None:
        """Render held jobs and applications from the same managed memberships."""
        viewer = self._viewer()
        if not viewer:
            return
        try:
            user, roles_by_client, held = self._staff_access(str(viewer.get("username", "")))
        except AuthorityError:
            user, roles_by_client, held = {}, {}, set()
        admitted_to_iam = operator_allowed(
            roles_by_client.get(self.settings.client_id, set()),
            roles_by_client.get("sekmet-clinical", set()),
        )
        granted: set[str] = set()
        for name in held:
            for grant in self.catalogue.collections[name]["grants"]:
                model = self.catalogue.models[grant]
                projection = model.get("projection") or {}
                client = projection.get("clientId")
                if projection.get("roleName") in roles_by_client.get(client, set()):
                    application = self.catalogue.application_by_client.get(client)
                    if application:
                        granted.add(application["id"])
        if not admitted_to_iam:
            granted.discard("sekmet-authority")
        applications = sorted(
            (app for app in self.catalogue.applications if app.get("launcher") and app["id"] in granted),
            key=lambda app: app["launcher"].get("order", 99),
        )
        cards = []
        for application in applications:
            flag = application["launcher"].get("enabledFlag")
            available = flag is None or os.getenv(flag, "true") == "true"
            cards.append(self._card(application, available=available))
        attributes = user.get("attributes") or {}
        department = (attributes.get(DEPARTMENT_ATTRIBUTE) or [""])[0]
        primary = (attributes.get(WORKPLACE_ATTRIBUTE) or [""])[0]
        workplaces = self._workplace_cards(held, admitted_to_iam, primary, roles_by_client)
        if not cards:
            message = (
                self._tr("No application access is assigned; your staff workplace is shown below.",
                         "لم تُعيّن صلاحية تطبيق؛ تظهر مساحة عملك أدناه.")
                if workplaces else
                self._tr("No workplace is assigned to this account yet. Contact your hospital administrator.",
                         "لم يتم تعيين مساحة عمل لهذا الحساب بعد. يرجى التواصل مع مسؤول المستشفى.")
            )
            cards.append(f'<p class="app-empty">{html.escape(message)}</p>')
        details = []
        if department in self.catalogue.departments:
            label = self.catalogue.departments[department]["label"][self._tr("en", "ar")]
            details.append(f'<p>{html.escape(self._tr("Department", "القسم"))}: <strong>{html.escape(label)}</strong></p>')
        if primary and not self._assigned_destination(user, roles_by_client, held):
            details.append(f'<p role="status">{html.escape(self._tr("Your assigned workplace is unavailable or no longer granted. Contact your hospital administrator.", "مساحة عملك المحددة غير متاحة أو لم تعد ممنوحة. تواصل مع مسؤول المستشفى."))}</p>')
        elif not primary:
            details.append(f'<p role="status">{html.escape(self._tr("A primary workplace has not been assigned yet.", "لم تُحدد مساحة عمل أساسية بعد."))}</p>')
        nonce = secrets.token_urlsafe(24)
        document = (
            self.apps_document
            .replace("<!-- sekmet-staff-summary -->", "".join(details))
            .replace("<!-- sekmet-app-cards -->", "".join(cards))
            .replace("<!-- sekmet-workplace-cards -->", "".join(workplaces))
            .replace("<script>", f'<script nonce="{nonce}">')
        )
        self._send(200, document, nonce=nonce, branding=True)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        try:
            if parsed.path == "/healthz":
                self._send(200, "SEKMET_AUTHORITY=OK\n", "text/plain; charset=utf-8")
            elif parsed.path == "/apps":
                self._apps()
            elif parsed.path == "/authority/login":
                state = secrets.token_urlsafe(32)
                identifier = self.sessions.create({"state": state})
                query = urllib.parse.urlencode({
                    "client_id": self.settings.client_id,
                    "redirect_uri": f"{self.settings.public_url}/authority/oauth/callback",
                    "response_type": "code",
                    "scope": "openid profile email",
                    "state": state,
                })
                cookie = f"{SESSION_COOKIE}={identifier}; Path=/; Secure; HttpOnly; SameSite=Lax"
                self._redirect(f"{self.settings.public_realm_url}/protocol/openid-connect/auth?{query}", cookie=cookie)
            elif parsed.path == "/authority/oauth/callback":
                session = self._session()
                query = urllib.parse.parse_qs(parsed.query)
                if not session or not secrets.compare_digest(str(session.get("state", "")), form_value(query, "state")):
                    raise AuthorityError("invalid login state")
                token = self.keycloak.exchange_code(form_value(query, "code"))
                claims = self.keycloak.introspect(token["access_token"])
                sub = claims.get("sub")
                if not isinstance(sub, str) or not sub:
                    raise AuthorityError("delegated IAM actor is unavailable")
                roles = claims.get("resource_access", {}).get(self.settings.client_id, {}).get("roles", [])
                clinical_roles = claims.get("resource_access", {}).get("sekmet-clinical", {}).get("roles", [])
                # Authentication only. Every staff member may hold a session and
                # see their own launcher; operator_allowed() still gates every
                # /authority/ route through _operator(). Refusing here is what
                # made the launcher unable to serve non-clinical staff.
                self.sessions.drop(self._cookie())
                identifier = self.sessions.create({"sub": sub, "username": claims.get("preferred_username"), "roles": roles, "clinical_roles": clinical_roles, "csrf": secrets.token_urlsafe(24)})
                cookie = f"{SESSION_COOKIE}={identifier}; Path=/; Secure; HttpOnly; SameSite=Strict"
                try:
                    user, held_roles, held_collections = self._staff_access(str(claims.get("preferred_username", "")))
                    destination = self._assigned_destination(user, held_roles, held_collections)
                except AuthorityError:
                    destination = ""
                self._redirect(destination or "/apps", cookie=cookie)
            elif parsed.path == "/authority/logout":
                self.sessions.drop(self._cookie())
                self._redirect("/login", cookie=f"{SESSION_COOKIE}=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0")
            elif parsed.path == "/authority/":
                operator = self._operator()
                if operator:
                    query = urllib.parse.parse_qs(parsed.query)
                    search_term = form_value(query, "search").strip()
                    first_str = form_value(query, "first").strip()
                    first = int(first_str) if first_str.isdigit() else 0
                    page_size = 50
                    req_path = f"/users?first={first}&max={page_size}"
                    if search_term:
                        req_path += f"&search={urllib.parse.quote(search_term)}"
                    users = self.keycloak.admin("GET", req_path)[1] or []
                    rows = "".join(
                        f"<tr><td>{html.escape(user.get('username',''))}</td><td>{self._label('enabled' if user.get('enabled') else 'disabled')}</td><td><a href=\"/authority/users/{user['id']}\">{self._label('Manage')}</a></td></tr>"
                        for user in users if not str(user.get("username", "")).startswith("service-account-")
                    )
                    search_form = f'<form method="get" action="/authority/" style="margin-bottom:1rem"><input type="text" name="search" value="{html.escape(search_term)}" placeholder="{self._label("Search")}"><button type="submit">{self._label("Search")}</button>'
                    if search_term:
                        search_form += f' <a href="/authority/">{self._label("Clear search")}</a>'
                    search_form += '</form>'

                    nav_controls = []
                    if first > 0:
                        prev_first = max(0, first - page_size)
                        nav_controls.append(f'<a href="/authority/?first={prev_first}&search={urllib.parse.quote(search_term)}">{self._label("Previous page")}</a>')
                    if len(users) == page_size:
                        next_first = first + page_size
                        nav_controls.append(f'<a href="/authority/?first={next_first}&search={urllib.parse.quote(search_term)}">{self._label("Next page")}</a>')
                    pagination_html = f'<p>{" · ".join(nav_controls)}</p>' if nav_controls else ""

                    audit_html = ""
                    try:
                        events_data = self.keycloak.admin("GET", "/admin-events?resourceTypes=USER&resourceTypes=GROUP&max=10&direction=desc", expected=(200, 204))[1]
                        if isinstance(events_data, list) and events_data:
                            audit_rows = []
                            actor_names = {}
                            for ev in events_data:
                                op = ev.get("operationType", "")
                                res = ev.get("resourceType", "")
                                path = ev.get("resourcePath", "")
                                t_ms = ev.get("time", 0)
                                t_str = datetime.datetime.fromtimestamp(t_ms / 1000, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if t_ms else ""
                                actor_id = ev.get("authDetails", {}).get("userId", "")
                                if actor_id and actor_id not in actor_names:
                                    try:
                                        actor_names[actor_id] = self.keycloak.admin("GET", f"/users/{urllib.parse.quote(actor_id)}")[1].get("username", actor_id)
                                    except AuthorityError:
                                        actor_names[actor_id] = actor_id
                                actor = actor_names.get(actor_id, actor_id)
                                details = ev.get("details") or {}
                                delegated_name = details.get("sekmet.delegatedActorUsername", "") if isinstance(details, dict) else ""
                                delegated_id = details.get("sekmet.delegatedActorId", "") if isinstance(details, dict) else ""
                                correlation_id = details.get("sekmet.correlationId", "") if isinstance(details, dict) else ""
                                audit_rows.append(
                                    f"<tr><td>{html.escape(str(t_str))}</td>"
                                    f"<td>{html.escape(str(delegated_name))}</td>"
                                    f"<td>{html.escape(str(delegated_id))}</td>"
                                    f"<td>{html.escape(str(correlation_id))}</td>"
                                    f"<td>{html.escape(str(actor))}</td>"
                                    f"<td>{html.escape(str(op))}</td>"
                                    f"<td>{html.escape(str(res))}</td>"
                                    f"<td>{html.escape(str(path))}</td></tr>"
                                )
                            actor_note = self._tr("The human operator and correlation are recorded in native Keycloak event details; the API actor remains the SEKMET Authority service account.", "يُسجّل الموظف المنفذ ومعرّف المرجع في تفاصيل أحداث Keycloak الأصلية، بينما يبقى منفذ واجهة البرمجة حساب خدمة إدارة سيكمت.")
                            audit_html = f'<h3>{self._label("Recent IAM activity")}</h3><p>{html.escape(actor_note)}</p><table><tr><th>{self._label("Timestamp")}</th><th>{self._label("Human operator")}</th><th>{self._label("Operator ID")}</th><th>{self._label("Correlation ID")}</th><th>{self._label("Keycloak API actor")}</th><th>{self._label("Action")}</th><th>{self._label("Resource")}</th><th>{self._label("Target")}</th></tr>{"".join(audit_rows)}</table>'
                    except AuthorityError:
                        audit_html = f'<h3>{self._label("Recent IAM activity")}</h3><p>{self._label("Recent IAM activity is unavailable.")}</p>'

                    content = f'<p><a href="/authority/users/new">{self._label("Create login")}</a></p>{search_form}<table><tr><th>{self._label("Login")}</th><th>{self._label("Status")}</th><th></th></tr>{rows}</table>{pagination_html}{audit_html}'
                    self._page("Hospital logins", content, operator=operator)
            elif parsed.path == "/authority/users/new":
                operator = self._operator()
                if operator:
                    groups, branch, _ = self._available_groups(operator)
                    self._page("Create login", self._create_content(operator, groups, branch), operator=operator)
            elif parsed.path.startswith("/authority/users/"):
                operator = self._operator()
                if operator:
                    user_id = parsed.path.rsplit("/", 1)[-1]
                    user = self.keycloak.admin("GET", f"/users/{urllib.parse.quote(user_id)}")[1]
                    memberships = self.keycloak.memberships(user_id)
                    self._guard_target(operator, user, memberships)
                    language = self._tr("en", "ar")
                    held = []
                    for group in memberships:
                        identifier = group.get("path", "").rsplit("/", 1)[-1]
                        collection = self.catalogue.collections.get(identifier)
                        held.append((collection or {}).get("label", {}).get(language) or identifier)
                    groups = html.escape("، ".join(held) if language == "ar" else ", ".join(held)) or self._label("None")
                    system, branch, permitted = self._available_groups(operator)
                    current_ids = {group["id"] for group in memberships}
                    attributes = user.get("attributes") or {}
                    department = (attributes.get(DEPARTMENT_ATTRIBUTE) or [""])[0]
                    workplace = (attributes.get(WORKPLACE_ATTRIBUTE) or [""])[0]
                    primary_speciality = (attributes.get(PRIMARY_SPECIALITY_ATTRIBUTE) or [""])[0]
                    speciality = self.catalogue.specialities.get(primary_speciality, {})
                    speciality_name = (SPECIALITY_ARABIC.get(speciality.get("name", ""), speciality.get("name", ""))
                                       if language == "ar" else speciality.get("name", ""))
                    additional_names = []
                    for speciality_uuid in attributes.get(ADDITIONAL_SPECIALITIES_ATTRIBUTE) or []:
                        item = self.catalogue.specialities.get(speciality_uuid, {})
                        name = item.get("name", "")
                        if name:
                            additional_names.append(SPECIALITY_ARABIC.get(name, name) if language == "ar" else name)
                    enabled = bool(user.get("enabled"))
                    chip = f'<span class="chip {"chip-on" if enabled else "chip-off"}">{self._label("enabled" if enabled else "disabled")}</span>'
                    facts = (
                        f'<div class="facts">'
                        f'<div><span class="k">{self._label("Status")}</span> {chip}</div>'
                        f'<div><span class="k">{self._label("Roles")}</span> <span>{groups}</span></div>'
                        f'<div><span class="k">{self._tr("Department", "القسم")}</span> {html.escape(department or self._label("None"))}</div>'
                        f'<div><span class="k">{self._tr("Primary workplace", "مساحة العمل الأساسية")}</span> {html.escape(workplace or self._label("None"))}</div>'
                        f'<div><span class="k">{self._tr("Primary speciality", "التخصص الأساسي")}</span> {html.escape(speciality_name or self._label("None"))}</div>'
                        f'<div><span class="k">{self._tr("Additional specialities", "التخصصات الإضافية")}</span> {html.escape(", ".join(additional_names) or self._label("None"))}</div>'
                        f'</div>'
                    )
                    tabs = (
                        f'<div class="tabs" role="tablist" hidden>'
                        f'<button type="button" role="tab" data-pane-tab="access">{self._label("Roles")}</button>'
                        f'<button type="button" role="tab" data-pane-tab="security">{self._label("Security")}</button>'
                        f'</div>'
                    )
                    access_pane = self._manage_access_form(
                        operator, user_id, system, branch, permitted, current_ids,
                        {key: str(user.get(key, "")) for key in ("firstName", "lastName", "email")},
                        department, workplace, specialities=user.get("attributes") or {},
                    )
                    security_pane = (
                        f'<section data-pane="security"><h3>{self._label("Account security")}</h3>'
                        f'<form method="post" action="/authority/users/{user_id}/toggle">'
                        f'<input type="hidden" name="csrf" value="{operator["csrf"]}">'
                        f'<p>{self._tr("Disabling signs the person out of every application and blocks new sign-ins. Their roles are kept.", "يؤدي التعطيل إلى إنهاء جلسات الموظف في جميع التطبيقات ومنع تسجيل الدخول. تبقى أدواره كما هي.")}</p>'
                        f'<button class="danger">{self._label("Disable" if enabled else "Enable")}</button></form>'
                        f'<form method="post" action="/authority/users/{user_id}/password">'
                        f'<input type="hidden" name="csrf" value="{operator["csrf"]}">'
                        f'<label>{self._label("New temporary password")} <input name="password" type="password" autocomplete="new-password" minlength="12" required></label>'
                        f'<p>{self._tr("The person must choose a new password the next time they sign in.", "يجب على الموظف اختيار كلمة مرور جديدة عند تسجيل الدخول التالي.")}</p>'
                        f'<button class="quiet">{self._label("Reset password")}</button></form></section>'
                    )
                    content = facts + tabs + access_pane + security_pane
                    self._page(f"{self._label('Login')} {user.get('username','')}", content, operator=operator)
            elif parsed.path == "/authority/models":
                operator = self._operator()
                if operator:
                    system, branch = self.keycloak.managed_groups()
                    available = self._choices(system, name="collection")
                    rows = "".join(f'<li>{html.escape(entry["name"])} <form method="post" action="/authority/models/{html.escape(slug, quote=True)}/archive" style="display:inline"><input type="hidden" name="csrf" value="{operator["csrf"]}"><button>{self._label("Archive")}</button></form></li>' for slug, entry in sorted(decode_models(branch).items()))
                    form = ""
                    if PORTAL_ROLES.intersection(operator.get("clinical_roles", [])) or ADMINISTRATOR in operator.get("roles", []):
                        form = f'<form method="post" action="/authority/models"><input type="hidden" name="csrf" value="{operator["csrf"]}"><label>{self._label("Name")} <input name="name" required></label><fieldset><legend>{self._label("Supplied collections")}</legend>{available}</fieldset><button>{self._label("Create local model")}</button></form>'
                    self._page("Access models", f"<ul>{rows}</ul>{form}" + self._inventory(), operator=operator)
            else:
                self._page("Not found", "The requested page does not exist.", status=404)
        except AuthorityError as exc:
            self._render_error(exc)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        values: dict[str, list[str]] = {}
        context_token = None
        try:
            operator = self._operator()
            if not operator:
                return
            values = self._form()
            self._csrf(operator, values)
            sub = operator.get("sub")
            if not isinstance(sub, str) or not sub:
                raise AuthorityError("delegated IAM actor is unavailable")
            context_token = DELEGATION.set((sub, str(uuid.uuid4())))
            operator = self._fresh_operator(operator)
            if parsed.path == "/authority/users":
                permitted, selected, expected_roles = self._selection(values, operator=operator)
                department, workplace = self._assignment_from_values(values, selected, permitted)
                selected_specialities = speciality_attributes(
                    expected_roles, self.catalogue, form_value(values, PRIMARY_SPECIALITY_ATTRIBUTE),
                    values.get(ADDITIONAL_SPECIALITIES_ATTRIBUTE, []), new_account=True,
                )
                username = form_value(values, "username")
                password = form_value(values, "password")
                attributes = {"gender": ["O"], **onboarding_attributes(expected_roles, self.catalogue),
                              **selected_specialities,
                              DEPARTMENT_ATTRIBUTE: [department], WORKPLACE_ATTRIBUTE: [workplace]}
                if not username or len(password) < 12 or username.startswith("service-account-"):
                    raise AuthorityError("username or temporary password is invalid")
                if (not form_value(values, "firstName") or not form_value(values, "lastName")
                        or "@" not in form_value(values, "email")
                        or any(character.isspace() for character in form_value(values, "email"))):
                    raise AuthorityError("first name, last name and a valid email are required")
                payload = {"username": username, "firstName": form_value(values, "firstName"), "lastName": form_value(values, "lastName"), "email": form_value(values, "email"), "enabled": False, "emailVerified": False, "requiredActions": ["UPDATE_PASSWORD"], "attributes": attributes}
                _, _, headers = self.keycloak.admin("POST", "/users", body=payload, expected=(201,))
                user_id = headers.get("location", "").rstrip("/").rsplit("/", 1)[-1]
                if not user_id:
                    raise AuthorityError("Keycloak did not announce the created user")
                try:
                    self.keycloak.admin("PUT", f"/users/{user_id}/reset-password", body={"type": "password", "value": password, "temporary": True}, expected=(204,))
                    probe = self.keycloak.admin("GET", f"/users/{user_id}")[1]
                    if "UPDATE_PASSWORD" not in probe.get("requiredActions", []):
                        raise AuthorityError("created login readback did not match; user remains disabled")
                except Exception:
                    self.keycloak.strip_access(user_id, set(permitted))
                    raise
                self.keycloak.apply_access(user_id, selected, expected_roles, self.catalogue, set(permitted),
                                           department=department, workplace=workplace, enable=True,
                                           specialities=selected_specialities)
                self._redirect(f"/authority/users/{user_id}")
            elif parsed.path.endswith("/toggle") and parsed.path.startswith("/authority/users/"):
                user_id = parsed.path.split("/")[-2]
                user = self.keycloak.admin("GET", f"/users/{user_id}")[1]
                memberships = self.keycloak.memberships(user_id)
                self._guard_target(operator, user, memberships)
                if user.get("enabled"):
                    user["enabled"] = False
                    self.keycloak.admin("PUT", f"/users/{user_id}", body=user, expected=(204,))
                else:
                    system, _ = self.keycloak.managed_groups()
                    permitted = self.catalogue.approved(system)
                    selected = {group["id"] for group in memberships}
                    if not selected or not selected.issubset(permitted):
                        raise AuthorityError("enable requires approved staff access models")
                    roles = compile_role_union([permitted[group_id] for group_id in selected])
                    department, workplace = self.catalogue.assignment(
                        {permitted[identifier]["name"] for identifier in selected},
                        (user.get("attributes", {}).get(DEPARTMENT_ATTRIBUTE) or [""])[0],
                        (user.get("attributes", {}).get(WORKPLACE_ATTRIBUTE) or [""])[0],
                    )
                    self.keycloak.apply_access(user_id, selected, roles, self.catalogue, set(permitted),
                                               department=department, workplace=workplace, enable=True)
                self._redirect(f"/authority/users/{user_id}")
            elif parsed.path.endswith("/password") and parsed.path.startswith("/authority/users/"):
                user_id = parsed.path.split("/")[-2]
                user = self.keycloak.admin("GET", f"/users/{user_id}")[1]
                self._guard_target(operator, user, self.keycloak.memberships(user_id))
                password = form_value(values, "password")
                if len(password) < 12:
                    raise AuthorityError("temporary password must contain at least 12 characters")
                self.keycloak.admin("PUT", f"/users/{user_id}/reset-password", body={"type": "password", "value": password, "temporary": True}, expected=(204,))
                self._redirect(f"/authority/users/{user_id}")
            elif parsed.path.endswith("/groups") and parsed.path.startswith("/authority/users/"):
                user_id = parsed.path.split("/")[-2]
                user = self.keycloak.admin("GET", f"/users/{user_id}")[1]
                memberships = self.keycloak.memberships(user_id)
                self._guard_target(operator, user, memberships)
                assignable_groups, selected, expected_roles = self._selection(values, allow_empty=True, operator=operator)
                if selected:
                    department, workplace = self._assignment_from_values(values, selected, assignable_groups)
                else:
                    attributes = user.get("attributes") or {}
                    department = (attributes.get(DEPARTMENT_ATTRIBUTE) or [""])[0]
                    workplace = (attributes.get(WORKPLACE_ATTRIBUTE) or [""])[0]
                onboarding_attributes(expected_roles, self.catalogue)
                selected_specialities = speciality_attributes(
                    expected_roles, self.catalogue, form_value(values, PRIMARY_SPECIALITY_ATTRIBUTE),
                    values.get(ADDITIONAL_SPECIALITIES_ATTRIBUTE, []),
                )
                profile = {key: form_value(values, key) for key in ("firstName", "lastName", "email")}
                if (not profile["firstName"] or not profile["lastName"] or "@" not in profile["email"]
                        or any(character.isspace() for character in profile["email"])):
                    raise AuthorityError("first name, last name and a valid email are required")
                was_enabled = bool(user.get("enabled"))
                self.keycloak.apply_access(user_id, selected, expected_roles, self.catalogue, set(assignable_groups),
                                           department=department, workplace=workplace, enable=was_enabled, profile=profile,
                                           specialities=selected_specialities)
                self._redirect(f"/authority/users/{user_id}")
            elif parsed.path == "/authority/models":
                if not (PORTAL_ROLES.intersection(operator.get("clinical_roles", [])) or ADMINISTRATOR in operator.get("roles", [])):
                    raise AuthorityError("operator cannot author local access models")
                system, branch = self.keycloak.managed_groups()
                permitted = self.catalogue.approved(system)
                selected_ids = set(values.get("collection", []))
                if not selected_ids or not selected_ids.issubset(permitted):
                    raise AuthorityError("local models may compose only active supplied collections")
                name = form_value(values, "name")
                models = decode_models(branch)
                slug = model_slug(name) if name else ""
                if not slug or slug in models or any(entry["name"].casefold() == name.casefold() for entry in models.values()):
                    raise AuthorityError("local model name is empty or already exists")
                selected_names = sorted(permitted[item]["name"] for item in selected_ids)
                # Proves every source resolves before the list is stored.
                self.catalogue.collection_roles(selected_names)
                models[slug] = {"name": name, "collections": selected_names}
                self.keycloak.write_models(branch, models)
                self._redirect("/authority/models")
            elif parsed.path.endswith("/archive") and parsed.path.startswith("/authority/models/"):
                if clerk_only(operator):
                    raise AuthorityError("Authority Administrator is required")
                slug = parsed.path.split("/")[-2]
                _, branch = self.keycloak.managed_groups()
                models = decode_models(branch)
                if slug not in models:
                    raise AuthorityError("local access model is unavailable")
                del models[slug]
                self.keycloak.write_models(branch, models)
                self._redirect("/authority/models")
            else:
                self._page("Not found", "The requested operation does not exist.", status=404, operator=operator)
        except AuthorityError as exc:
            self._render_error(exc, values)
        finally:
            if context_token is not None:
                DELEGATION.reset(context_token)


def main() -> None:
    settings = Settings.from_environment()
    AuthorityHandler.settings = settings
    AuthorityHandler.keycloak = Keycloak(settings)
    AuthorityHandler.sessions = Sessions()
    AuthorityHandler.catalogue = IAMCatalogue(Path(__file__).parent / "contracts/sekmet-iam")
    AuthorityHandler.apps_document = (Path(__file__).parent / "branding/apps/index.html").read_text()
    server = ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), AuthorityHandler)
    server.serve_forever()


if __name__ == "__main__":
    main()
