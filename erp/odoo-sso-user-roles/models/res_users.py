import logging

from jose import jwt
from odoo import api, models
from odoo.exceptions import AccessDenied
from odoo.http import request

_logger = logging.getLogger(__name__)

# Native Odoo actions for the desks declared in the SEKMET IAM registry. The
# registry owns the public paths; this adapter only resolves Odoo's Home Action.
ODOO_WORKSPACE_ACTIONS = {
    'patient-deposits': 'srx_hospital_finance.action_srx_patient_deposit',
    'clinical-requests': 'srx_hospital_finance.action_srx_clinical_request',
    'accounting': 'account.open_account_journal_dashboard_kanban',
    'point-of-sale': 'point_of_sale.action_pos_config_kanban',
    'transfers': 'stock.action_picking_tree_all',
    'inventory-overview': 'stock.stock_picking_type_action',
    'purchase-rfq': 'purchase.purchase_rfq',
    'sales': 'sale.action_orders',
    'employees': 'hr.open_view_employee_list_my',
    'approvals': 'srx_hospital_finance.action_srx_discount_request',
    'refund-approvals': 'srx_hospital_finance.action_srx_refund_request',
}


class CustomUser(models.Model):
    _inherit = "res.users"

    @api.model
    def auth_oauth(self, provider, params):
        credentials = super().auth_oauth(provider, params)
        self.assign_roles(credentials, params)
        return credentials

    def assign_roles(self, credentials, params):
        user = self.search([("login", "=", credentials[1]), ('oauth_access_token', '=', params['access_token'])])
        claims = jwt.get_unverified_claims(params['access_token'])
        # Odoo requires the default company to always be in the allowed companies
        company_ids = [user.company_id.id]

        # Assign organizations/companies if available in claims
        org_names = claims.get('organizations', [])
        if org_names:
            for n in org_names:
                company_id = self.env["res.company"].search([("name", "=", n)])
                if company_id.id:
                    company_ids.append(company_id.id)
                else:
                    _logger.warning('No company found with name %s', n)

        company_ids_op = [(6, 0, company_ids)]
        http_request = getattr(request, 'httprequest', None)
        selected_language = getattr(http_request, 'cookies', {}).get('sekmet-language')
        language = {'ar': 'ar_001', 'en': 'en_US'}.get(selected_language)
        user_values = {'company_ids': company_ids_op}
        if language and self.env['res.lang'].search_count([('code', '=', language), ('active', '=', True)]):
            user_values['lang'] = language

        # The launcher validates the collection and desk against the IAM
        # registry. Odoo accepts only its declared native action identifiers.
        workplace = claims.get('sekmet.workplace')
        if workplace:
            if not isinstance(workplace, str):
                raise AccessDenied('Invalid assigned Odoo workplace')
            segments = workplace.split('/')
            if len(segments) != 3 or not all(segments):
                raise AccessDenied('Invalid assigned Odoo workplace')
            if segments[1] == 'odoo':
                action_name = ODOO_WORKSPACE_ACTIONS.get(segments[2])
                if not action_name:
                    raise AccessDenied('Unknown assigned Odoo workplace')
                action = self.env.ref(action_name, raise_if_not_found=False)
                if not action:
                    raise AccessDenied('Assigned Odoo workplace is unavailable')
                user_values['action_id'] = action.id
            else:
                user_values['action_id'] = False
        else:
            user_values['action_id'] = False

        # Assign roles if available in resource_access
        resource_access = claims.get('resource_access', {})
        odoo_access = resource_access.get('sekmet-erp')
        if user_values.get('action_id') and not (odoo_access and odoo_access.get('roles')):
            raise AccessDenied('Assigned Odoo workplace has no Odoo access roles')
        if odoo_access and odoo_access.get('roles'):
            odoo_roles = odoo_access.get('roles')
            group_ids = []
            missing_roles = []
            for r in odoo_roles:
                group_id = self.env["res.groups"].with_context(lang='en_US').search([("full_name", "=", r)], limit=1)
                if group_id.id:
                    group_ids.append(group_id.id)
                else:
                    missing_roles.append(r)
            if missing_roles:
                _logger.warning('Rejecting OIDC role assignment because %d required groups are unavailable', len(missing_roles))
                raise AccessDenied('Required Odoo access groups are unavailable')
            user_values['groups_id'] = [(6, 0, group_ids)]
            user.write(user_values)
        else:
            user_values['groups_id'] = [(5, 0, 0)]
            user.write(user_values)
