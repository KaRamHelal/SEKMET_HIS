import logging
import os
import time
from six.moves.urllib.parse import urlencode

import redis
from flask import Response, g, redirect, request, session
from flask_appbuilder.baseviews import expose
from flask_appbuilder.security.views import AuthOAuthView
from superset.security import SupersetSecurityManager


TOKEN_PREFIX = "oauth_id_token_"
redis_db = redis.Redis(
    host=os.getenv("REDIS_HOST", "redis"),
    port=int(os.getenv("REDIS_PORT", "6379")), db=0,
    password=os.getenv("REDIS_PASSWORD") or None,
    decode_responses=True,
)


class CustomAuthOAuthView(AuthOAuthView):
    @expose("/login/")
    @expose("/login/<provider>")
    def login(self, provider=None):
        # SEKMET has exactly one identity provider. The provider chooser is a
        # dead end for a deep link (a desk, bookmark or shared chart): go to it
        # directly and keep `next`, and drop the "Access is Denied" flash that
        # the redirect to login left for an unauthenticated visit.
        providers = self.appbuilder.sm.oauth_providers
        authenticated = g.user is not None and g.user.is_authenticated
        if provider is None and len(providers) == 1 and not authenticated:
            session.pop("_flashes", None)
            provider = providers[0]["name"]
        return super().login(provider=provider)

    @expose("/logout/")
    def logout(self, provider="keycloak", register=None):
        user_id = str(g.user.id) if getattr(g.user, "id", None) is not None else None
        if request.args.get("iss") and request.args.get("sid"):
            if user_id:
                redis_db.delete(TOKEN_PREFIX + user_id)
            super().logout()
            return Response(status=204)

        provider_obj = self.appbuilder.sm.oauth_remotes[provider]
        # Keycloak accepts only the registered Superset root after logout.
        redirect_url = self.appbuilder.app.config["LOGOUT_REDIRECT_URL"]
        logout_base_url = (
            os.environ["KEYCLOAK_PUBLIC_URL"].rstrip("/")
            + "/realms/sekmet/protocol/openid-connect/logout"
        )
        params = {
            "client_id": provider_obj.client_id,
            "post_logout_redirect_uri": redirect_url,
        }
        id_token = redis_db.get(TOKEN_PREFIX + user_id) if user_id else None
        if id_token:
            params["id_token_hint"] = id_token

        super().logout()
        if user_id:
            redis_db.delete(TOKEN_PREFIX + user_id)
        time.sleep(1)
        return redirect(f"{logout_base_url}?{urlencode(params)}")


class CustomSecurityManager(SupersetSecurityManager):
    authoauthview = CustomAuthOAuthView
    # FAB's optional security APIs use native view names distinct from its UI.
    # Classify them before Superset's built-in role sync evaluates Gamma/Alpha.
    ADMIN_ONLY_VIEW_MENUS = SupersetSecurityManager.ADMIN_ONLY_VIEW_MENUS | {
        "User", "Role", "Permission", "ViewMenu", "PermissionViewMenu",
    }

    def oauth_user_info(self, provider, response=None):
        logging.debug("OAuth2 provider: %s", provider)
        if provider != "keycloak":
            return {}
        me = self.appbuilder.sm.oauth_remotes[provider].get("userinfo").json()
        return {
            "username": me.get("preferred_username", ""),
            "first_name": me.get("given_name", ""),
            "last_name": me.get("family_name", ""),
            "email": me.get("email", ""),
            "roles": me.get("roles", []),
            "id_token": response["id_token"],
        }

    def auth_user_oauth(self, userinfo):
        requested_roles = userinfo.get("roles", [])
        allowed_roles = {
            "Admin",
            "Hospital Administrator",
            "Hospital Analytics Viewer",
            "Hospital Analytics Author",
            "Gamma",
        }
        if not requested_roles or not set(requested_roles).issubset(allowed_roles):
            logging.warning("Rejecting OAuth login without an approved Analytics role")
            return None
        roles = [self.find_role(name) for name in requested_roles]
        if any(role is None for role in roles):
            logging.warning("Rejecting OAuth login with an unreconciled Analytics role")
            return None
        user = super().auth_user_oauth(userinfo)
        if user is None:
            return None
        redis_db.set(TOKEN_PREFIX + str(user.id), userinfo.pop("id_token"))
        user.roles = roles
        self.update_user(user)
        return user
