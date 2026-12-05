import logging
import os
from urllib.parse import quote_plus
from cachelib import RedisCache
from flask import request, session

logger = logging.getLogger()

APP_NAME = "SEKMET Analytics"
APP_ICON = "/__sekmet_branding/assets/sekmet_logo.svg"
APP_ICON_WIDTH = 180
FAVICONS = [{"href": "/__sekmet_branding/assets/favicon.ico"}]
# Without these the navbar logo keeps Superset's stock hover text and the
# scheduled-report subject line carries no product identity.
LOGO_TOOLTIP = "SEKMET Analytics"
LOGO_TARGET_PATH = "/"
EMAIL_REPORTS_SUBJECT_PREFIX = "[SEKMET Analytics] "
BABEL_DEFAULT_LOCALE = "en"
LANGUAGES = {
    "en": {"flag": "us", "name": "English"},
    "ar": {"flag": "sa", "name": "العربية"},
}

def sync_shared_language():
    language = request.accept_languages.best_match(LANGUAGES)
    if language is not None and session.get("locale") != language:
        session["locale"] = language


def configure_shared_language(app):
    app.before_request(sync_shared_language)


FLASK_APP_MUTATOR = configure_shared_language

def password_from_env(url):
    return os.getenv("ANALYTICS_DB_PASSWORD")

SQLALCHEMY_CUSTOM_PASSWORD_STORE = password_from_env

def get_env_variable(var_name, default=None):
    """Get the environment variable or raise exception."""
    try:
        return os.environ[var_name]
    except KeyError:
        if default is not None:
            return default
        else:
            error_msg = "The environment variable {} was missing, abort...".format(
                var_name
            )
            raise EnvironmentError(error_msg)


MAPBOX_API_KEY = os.getenv('MAPBOX_API_KEY', '')

DATABASE_DIALECT = get_env_variable("DATABASE_DIALECT", "postgres")
DATABASE_USER = get_env_variable("DATABASE_USER", "superset")
DATABASE_PASSWORD = get_env_variable("DATABASE_PASSWORD", "superset")
DATABASE_HOST = get_env_variable("DATABASE_HOST", "postgres")
DATABASE_PORT = get_env_variable("DATABASE_PORT", 5432)
DATABASE_DB = get_env_variable("DATABASE_DB", "superset")

SQLALCHEMY_TRACK_MODIFICATIONS = get_env_variable("SQLALCHEMY_TRACK_MODIFICATIONS", True)
SECRET_KEY = get_env_variable("SUPERSET_SECRET_KEY")
PREVIOUS_SECRET_KEY = os.getenv("PREVIOUS_SECRET_KEY")

# The SQLAlchemy connection string.
SQLALCHEMY_DATABASE_URI = "%s://%s:%s@%s:%s/%s" % (
    DATABASE_DIALECT,
    DATABASE_USER,
    DATABASE_PASSWORD,
    DATABASE_HOST,
    DATABASE_PORT,
    DATABASE_DB,
)

REDIS_HOST = get_env_variable("REDIS_HOST", "redis")
REDIS_PORT = get_env_variable("REDIS_PORT", 6379)
REDIS_PASSWORD = get_env_variable("REDIS_PASSWORD")
REDIS_CELERY_DB = get_env_variable("REDIS_CELERY_DB", 0)
REDIS_RESULTS_DB = get_env_variable("REDIS_RESULTS_DB", 1)
REDIS_URL = f"redis://:{quote_plus(REDIS_PASSWORD)}@{REDIS_HOST}:{REDIS_PORT}"

RESULTS_BACKEND = RedisCache(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    db=REDIS_RESULTS_DB,
    key_prefix='superset_results',
)

class CeleryConfig(object):
    broker_url = f"{REDIS_URL}/{REDIS_CELERY_DB}"
    imports = ("superset.sql_lab",)
    result_backend = f"{REDIS_URL}/{REDIS_RESULTS_DB}"
    task_annotations = {"sql_lab.get_sql_results": {"rate_limit": "100/s"}}
    task_protocol = 2

CACHE_CONFIG = {
    'CACHE_TYPE': 'redis',
    'CACHE_DEFAULT_TIMEOUT': 300,
    'CACHE_KEY_PREFIX': 'superset_',
    'CACHE_REDIS_HOST': 'redis',
    'CACHE_REDIS_PORT': 6379,
    'CACHE_REDIS_DB': 1,
    'CACHE_REDIS_PASSWORD': REDIS_PASSWORD,
    'CACHE_REDIS_URL': f'{REDIS_URL}/1'
}

CELERY_CONFIG = CeleryConfig
SQLLAB_CTAS_NO_LIMIT = True

# Session lifetime set to 86400 seconds (24 hours), which is a standard duration that balances security and user convenience.
SECONDS_PER_DAY = 60 * 60 * 24  # Seconds per minute * minutes per hour * hours per day
PERMANENT_SESSION_LIFETIME = SECONDS_PER_DAY

class ReverseProxied(object):

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        script_name = environ.get('HTTP_X_SCRIPT_NAME', '')
        if script_name:
            environ['SCRIPT_NAME'] = script_name
            path_info = environ['PATH_INFO']
            if path_info.startswith(script_name):
                environ['PATH_INFO'] = path_info[len(script_name):]

        scheme = environ.get('HTTP_X_SCHEME', '')
        if scheme:
            environ['wsgi.url_scheme'] = scheme
        return self.app(environ, start_response)


ADDITIONAL_MIDDLEWARE = [ReverseProxied]
ENABLE_PROXY_FIX = True

# Enable the security manager API.
FAB_ADD_SECURITY_API = True

if os.getenv("ENABLE_OAUTH") == "true":
    from flask_appbuilder.security.manager import AUTH_OAUTH
    from security import CustomSecurityManager
    AUTH_ROLES_SYNC_AT_LOGIN = True
    AUTH_USER_REGISTRATION = True
    AUTH_USER_REGISTRATION_ROLE = "Gamma"
    CUSTOM_SECURITY_MANAGER = CustomSecurityManager
    LOGOUT_REDIRECT_URL = os.environ.get("SUPERSET_PUBLIC_URL")
    AUTH_TYPE = AUTH_OAUTH
    KEYCLOAK_INTERNAL_REALM_URL = os.environ.get(
        "KEYCLOAK_INTERNAL_URL", "http://keycloak:8080"
    ).rstrip('/') + "/realms/sekmet"
    KEYCLOAK_PUBLIC_REALM_URL = os.environ.get("KEYCLOAK_PUBLIC_URL").rstrip(
        '/'
    ) + "/realms/sekmet"
    OAUTH_PROVIDERS = [
        {
            'name': 'keycloak',
            'token_key': 'access_token',
            'icon': 'fa-key',
            'remote_app': {
                'client_id': os.environ.get("SUPERSET_CLIENT_ID","sekmet-analytics"),
                'client_secret': os.environ.get("SUPERSET_CLIENT_SECRET"),
                'api_base_url': KEYCLOAK_INTERNAL_REALM_URL + "/protocol/openid-connect/",
                'client_kwargs': {
                    'scope': 'openid profile email',
                },
                'request_token_params': {
                    'code_challenge_method': 'S256'
                },
                'access_token_url': KEYCLOAK_INTERNAL_REALM_URL + "/protocol/openid-connect/token",
                'authorize_url': KEYCLOAK_PUBLIC_REALM_URL + "/protocol/openid-connect/auth",
                'jwks_uri': KEYCLOAK_INTERNAL_REALM_URL + "/protocol/openid-connect/certs",
                'logout_redirect_uri': os.environ.get("SUPERSET_PUBLIC_URL"),
                'server_metadata_url': KEYCLOAK_INTERNAL_REALM_URL + '/.well-known/openid-configuration',
            }
        }
    ]
