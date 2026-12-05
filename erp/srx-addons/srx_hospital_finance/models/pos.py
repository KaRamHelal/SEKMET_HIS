from odoo import fields, models


class PosOrder(models.Model):
    _inherit = "pos.order"

    srx_openmrs_patient_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_openmrs_visit_uuid = fields.Char(index="btree_not_null", copy=False)
    srx_source_resource_type = fields.Char(copy=False, index=True)
    srx_source_resource_uuid = fields.Char(copy=False, index="btree_not_null")
    srx_command_id = fields.Char(copy=False, index="btree_not_null")

    _sql_constraints = [
        (
            "srx_outpatient_command_unique",
            "unique(srx_command_id)",
            "An outpatient payment command may create only one POS order.",
        )
    ]
