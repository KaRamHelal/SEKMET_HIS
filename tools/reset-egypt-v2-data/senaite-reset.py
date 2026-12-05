"""Delete patient client projections through the owning SENAITE runtime."""

import transaction
from zope.event import subscribers
from zope.site.hooks import setSite
from bika.lims import api

site = app["senaite"]
setSite(site)
clients = site["clients"]


def descendants(obj):
    for child in list(getattr(obj, "objectValues", lambda: [])()):
        for descendant in descendants(child):
            yield descendant
        yield child


saved_subscribers = list(subscribers)
try:
    subscribers[:] = []
    for client_id in list(clients.objectIds()):
        client = clients[client_id]
        for obj in descendants(client):
            try:
                api.uncatalog_object(obj)
            except Exception:
                pass
        try:
            api.uncatalog_object(client)
        except Exception:
            pass
        clients._delObject(client_id, suppress_events=True)
    transaction.commit()
finally:
    subscribers[:] = saved_subscribers

if clients.objectIds():
    raise RuntimeError("SENAITE client folders remain after reset")

client_prefix = "/".join(clients.getPhysicalPath()) + "/"
for catalog_name in (
    "senaite_catalog_client",
    "senaite_catalog_contact",
    "senaite_catalog_sample",
    "senaite_catalog_analysis",
):
    catalog = site[catalog_name]
    paths = [path for path in catalog._catalog.uids if path.startswith(client_prefix)]
    if paths:
        raise RuntimeError("%s retains %s client objects" % (catalog_name, len(paths)))

print("SENAITE_RESET=PASS patient_clients=0")
