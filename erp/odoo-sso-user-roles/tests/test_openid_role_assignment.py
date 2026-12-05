import contextlib
import logging
from unittest.mock import patch

from jose import jwt
from odoo.addons.website.tools import MockRequest
from odoo.exceptions import AccessDenied
from odoo.tests import common
from odoo.tools.misc import DotDict

from ..models.res_users import ODOO_WORKSPACE_ACTIONS

CLIENT_ID = "auth_oidc-test"

logger = logging.getLogger(__name__)


@contextlib.contextmanager
def create_request(env, user_id):
    with MockRequest(env) as request:
        request.session = DotDict(uid=user_id)
        yield request


class TestOpenIDRoleAssignment(common.HttpCase):
    def setUp(self):
        super().setUp()
        # search our test provider and bind the demo user to it
        self.provider = self.env["auth.oauth.provider"].search(
            [("client_id", "=", CLIENT_ID)]
        )
        self.assertEqual(len(self.provider), 1)

    def _prepare_login_test_user(self, provider_id, token):
        user = self.env.ref("base.user_demo")
        user.write({
            "oauth_provider_id": provider_id.id,
            "oauth_uid": user.login,
            "oauth_access_token": token
        })
        return user

    def test_oidc_role_assignment(self):
        """Test that the roles in the provider are assigned to the user"""
        role_currencies = 'Extra Rights / Multi Currencies'
        role_companies = 'Extra Rights / Multi Companies'
        claims = {
            "resource_access": {
                "sekmet-erp": {
                    "roles": [
                        role_currencies,
                        role_companies
                    ]
                }
            }
        }
        token = jwt.encode(claims, 'test', algorithm='HS256')
        user = self._prepare_login_test_user(self.provider, token)
        group_id_1 = self.env["res.groups"].search([("full_name", "=", role_currencies)])
        group_id_2 = self.env["res.groups"].search([("full_name", "=", role_companies)])
        self.assertFalse(group_id_1 in user.groups_id)
        self.assertFalse(group_id_2 in user.groups_id)
        credentials = ('', user.login, '')
        params = {'access_token': token}
        with create_request(self.env, user.id):
            user.assign_roles(credentials, params)
            self.assertTrue(group_id_1 in user.groups_id)
            self.assertTrue(group_id_2 in user.groups_id)

    def test_oidc_role_revoke_all(self):
        """Test that all user roles are revoked if none are defined for the user"""
        claims = {
            "resource_access": {
                "sekmet-clinical": {
                    "roles": [
                        "admin",
                    ]
                }
            }
        }
        token = jwt.encode(claims, 'test', algorithm='HS256')
        user = self._prepare_login_test_user(self.provider, token)
        self.assertTrue(len(user.groups_id) > 0)
        credentials = ('', user.login, '')
        params = {'access_token': token}
        with create_request(self.env, user.id):
            user.assign_roles(credentials, params)
            self.assertEqual(0, len(user.groups_id))

    def test_oidc_role_assignment_rejects_missing_required_group(self):
        claims = {"resource_access": {"sekmet-erp": {"roles": ["SEKMET / Missing Group"]}}}
        token = jwt.encode(claims, 'test', algorithm='HS256')
        user = self._prepare_login_test_user(self.provider, token)
        original_groups = user.groups_id
        credentials = ('', user.login, '')
        params = {'access_token': token}

        with create_request(self.env, user.id), self.assertRaises(AccessDenied):
            user.assign_roles(credentials, params)

        self.assertEqual(original_groups, user.groups_id)

    def test_oidc_assigned_odoo_workplace_sets_native_home_action(self):
        role = 'Extra Rights / Multi Companies'
        claims = {
            'sekmet.workplace': 'finance-officer/odoo/accounting',
            'resource_access': {'sekmet-erp': {'roles': [role]}},
        }
        token = jwt.encode(claims, 'test', algorithm='HS256')
        user = self._prepare_login_test_user(self.provider, token)
        with patch.dict(ODOO_WORKSPACE_ACTIONS, {'accounting': 'base.action_res_users'}):
            with create_request(self.env, user.id):
                user.assign_roles(('', user.login, ''), {'access_token': token})
        self.assertEqual(
            user.action_id,
            self.env.ref('base.action_res_users'),
        )

    def test_oidc_refund_approval_workplace_sets_native_home_action(self):
        self.assertEqual(
            ODOO_WORKSPACE_ACTIONS['refund-approvals'],
            'srx_hospital_finance.action_srx_refund_request',
        )
        claims = {
            'sekmet.workplace': 'general-manager/odoo/refund-approvals',
            'resource_access': {
                'sekmet-erp': {'roles': ['Extra Rights / Multi Companies']}
            },
        }
        token = jwt.encode(claims, 'test', algorithm='HS256')
        user = self._prepare_login_test_user(self.provider, token)
        with patch.dict(ODOO_WORKSPACE_ACTIONS, {'refund-approvals': 'base.action_res_users'}):
            with create_request(self.env, user.id):
                user.assign_roles(('', user.login, ''), {'access_token': token})
        self.assertEqual(user.action_id, self.env.ref('base.action_res_users'))

    def test_oidc_non_odoo_workplace_clears_old_home_action(self):
        token = jwt.encode({'sekmet.workplace': 'doctor/openmrs/appointments'}, 'test', algorithm='HS256')
        user = self._prepare_login_test_user(self.provider, token)
        user.action_id = self.env.ref('base.action_res_users')
        with create_request(self.env, user.id):
            user.assign_roles(('', user.login, ''), {'access_token': token})
        self.assertFalse(user.action_id)

    def test_oidc_unknown_odoo_workplace_keeps_prior_roles_and_home_action(self):
        claims = {
            'sekmet.workplace': 'finance-officer/odoo/missing-desk',
            'resource_access': {'sekmet-erp': {'roles': ['Extra Rights / Multi Companies']}},
        }
        token = jwt.encode(claims, 'test', algorithm='HS256')
        user = self._prepare_login_test_user(self.provider, token)
        old_groups = user.groups_id
        old_action = user.action_id
        with create_request(self.env, user.id), self.assertRaises(AccessDenied):
            user.assign_roles(('', user.login, ''), {'access_token': token})
        self.assertEqual(user.groups_id, old_groups)
        self.assertEqual(user.action_id, old_action)
