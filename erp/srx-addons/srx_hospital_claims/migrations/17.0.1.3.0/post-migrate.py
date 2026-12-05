from odoo import SUPERUSER_ID, api
from odoo.addons.srx_hospital_claims.hooks import ensure_bed_occupancy_cutover


def migrate(cr, version):
    del version
    ensure_bed_occupancy_cutover(api.Environment(cr, SUPERUSER_ID, {}))
