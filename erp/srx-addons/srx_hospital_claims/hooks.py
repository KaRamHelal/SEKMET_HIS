from odoo import fields


CUTOVER_PARAMETER = "srx.bed.occupancy.cutover_at"


def ensure_bed_occupancy_cutover(env):
    parameters = env["ir.config_parameter"].sudo()
    if not parameters.get_param(CUTOVER_PARAMETER):
        parameters.set_param(CUTOVER_PARAMETER, fields.Datetime.now())


def post_init_hook(env):
    ensure_bed_occupancy_cutover(env)
