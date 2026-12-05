"""ERP activation return to the O3 cashier desk (HIS-0020 D222).

The O3 cashier desk acts in Odoo as the signed-in person, whose Odoo account
Odoo creates at that person's first SSO sign-in. A person who has never opened
Odoo is sent here once: Odoo's own login and SSO create the account with its
groups, and this route returns to the one fixed cashier desk. It takes no
target from the request.
"""

import os

from odoo import http
from odoo.http import request

CASHIER_DESK_PATH = "/openmrs/spa/home/cashier-desk"


class SrxCashierDesk(http.Controller):
    @http.route("/srx/cashier-desk", type="http", auth="user", methods=["GET"])
    def srx_cashier_desk(self, **_kwargs):
        host = os.environ.get("O3_HOSTNAME", "").strip()
        if not host or any(character in host for character in "/?#@\\\\ "):
            return request.not_found()
        scheme = os.environ.get("SERVER_SCHEME", "https").strip() or "https"
        return request.redirect("%s://%s%s" % (scheme, host, CASHIER_DESK_PATH), local=False)
