"""Read-only V2 projection verification for the pinned SENAITE Python 2 runtime."""

import os
from zope.site.hooks import setSite


site = app["senaite"]
setSite(site)
types = {
    "Client": "senaite_catalog_client",
    "Contact": "senaite_catalog_contact",
    "AnalysisRequest": "senaite_catalog_sample",
    "Analysis": "senaite_catalog_analysis",
}
physical = dict((name, 0) for name in types)


def walk(obj):
    for child in getattr(obj, "objectValues", lambda: [])():
        portal_type = getattr(child, "portal_type", "")
        if portal_type in physical:
            physical[portal_type] += 1
        walk(child)


walk(site["clients"])
client_prefix = "/".join(site["clients"].getPhysicalPath()) + "/"
indexed = dict(
    (name, sum(1 for path in site[catalog]._catalog.uids if path.startswith(client_prefix)))
    for name, catalog in types.items()
)
if physical != indexed:
    raise RuntimeError("SENAITE physical/catalog mismatch: %r != %r" % (physical, indexed))
target = int(os.environ["SRX_V2_TARGET"])
if physical["Client"] <= 0:
    raise RuntimeError("mapped client count is empty for configured demo target %s: %r" % (target, physical))
if physical["AnalysisRequest"] == 0 or physical["Analysis"] == 0:
    raise RuntimeError("mapped laboratory orders did not propagate: %r" % physical)

print("SENAITE_V2=PASS " + " ".join("%s=%s" % item for item in physical.items()))
