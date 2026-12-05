import transaction
import Zope2

from Testing.makerequest import makerequest
from zope.globalrequest import setRequest


def reconcile_hospital_admin_permissions(event):
    """Keep identity and transport administration out of LabManager."""
    app = makerequest(Zope2.app())
    app.REQUEST["PARENTS"] = [app]
    setRequest(app.REQUEST)
    for site in app.unrestrictedTraverse("/").objectValues("Plone Site"):
        site.manage_permission("Manage users", ["Manager"], acquire=0)
        site.manage_permission("FTP access", ["Manager"], acquire=0)
    transaction.commit()
