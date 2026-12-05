"""Read-only native SENAITE role projection verification (Python 2 compatible)."""

import os

from zope.site.hooks import setSite


site = app["senaite"]
setSite(site)


MANAGED_ROLES = ("Manager", "LabManager", "Analyst", "LabClerk")


def verify(username, required):
    principal = site.acl_users.getUserById(username)
    if principal is None:
        raise RuntimeError("SENAITE user is absent: %s" % username)
    roles = sorted(set(principal.getRoles()))
    managed = sorted(set(roles) & set(MANAGED_ROLES))
    if managed != sorted(required):
        raise RuntimeError(
            "SENAITE managed-role mismatch user=%s expected=%r actual=%r all=%r"
            % (username, sorted(required), managed, roles)
        )
    print("SENAITE_ACCESS user=%s roles=%s" % (username, ",".join(roles)))


# The managed profiles are declared once, in tools/sekmet-access-profiles.sh.
# Repeating them here is how this probe went stale when golden-test became the
# complete hospital union: it still expected the single Manager role.
expected = {}
for line in os.environ.get("SEKMET_SENAITE_EXPECTED_ROLES", "").splitlines():
    line = line.strip()
    if not line:
        continue
    username, role = line.split("\t", 1)
    expected.setdefault(username, []).append(role)
if not expected:
    raise RuntimeError(
        "SEKMET_SENAITE_EXPECTED_ROLES is absent; the caller owns the canonical expectation"
    )
for username in sorted(expected):
    verify(username, expected[username])


for permission in ("Manage users", "FTP access"):
    roles = sorted(item["name"] for item in site.rolesOfPermission(permission) if item["selected"])
    if "Manager" not in roles or "LabManager" in roles:
        raise RuntimeError("SENAITE permission boundary mismatch permission=%s roles=%r" % (permission, roles))
    print("SENAITE_PERMISSION permission=%s roles=%s" % (permission.replace(" ", "_"), ",".join(roles)))

permission_names = sorted(set(item[0] for item in site.ac_inherited_permissions(1)))
native_roles = sorted(site.validRoles())
for permission in permission_names:
    selected = set(item["name"] for item in site.rolesOfPermission(permission) if item["selected"])
    for role in MANAGED_ROLES:
        if role in selected:
            print("SENAITE_PERMISSION_MAP\t%s\t%s" % (role, permission))

if os.environ.get("SEKMET_SENAITE_EMIT_INVENTORY") == "true":
    for role in native_roles:
        print("ROLE\t%s" % role)
    for permission in permission_names:
        print("PERMISSION\t%s" % permission)
        selected = sorted(
            item["name"]
            for item in site.rolesOfPermission(permission)
            if item["selected"]
        )
        for role in selected:
            if role not in native_roles:
                raise RuntimeError(
                    "SENAITE permission references an unknown native role: %s" % role
                )
            print("GRANT\t%s\t%s" % (role, permission))

print("SENAITE_ACCESS=PASS profiles=golden-test,hospital-admin")
