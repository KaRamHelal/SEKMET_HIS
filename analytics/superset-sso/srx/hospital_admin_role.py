import os

from superset.app import create_app
from superset.extensions import db


# Keep the established protected role intact. Ordinary staff receive narrower
# roles so the Analytics Viewer collection cannot inherit authoring authority.
ROLE_NAME = "Hospital Administrator"
BASE_PERMISSIONS = {
    ("can_csv", "Superset"),
    ("can_dashboard_permalink", "Superset"),
    ("can_dashboard", "Superset"),
    ("can_explore_json", "Superset"),
    ("can_explore", "Superset"),
    ("can_fetch_datasource_metadata", "Superset"),
    ("can_log", "Superset"),
    ("can_recent_activity", "Log"),
    ("can_share_chart", "Superset"),
    ("can_share_dashboard", "Superset"),
    ("can_slice", "Superset"),
    ("can_export", "Chart"),
    ("can_read", "Chart"),
    ("can_warm_up_cache", "Chart"),
    ("can_write", "Chart"),
    ("can_export", "Dashboard"),
    ("can_read", "Dashboard"),
    ("can_view_chart_as_table", "Dashboard"),
    ("can_view_query", "Dashboard"),
    ("can_write", "Dashboard"),
    ("can_read", "Dataset"),
    ("can_warm_up_cache", "Dataset"),
    ("can_get", "Datasource"),
    ("can_get_column_values", "Datasource"),
    ("can_samples", "Datasource"),
    ("can_query", "Api"),
    ("can_query_form_data", "Api"),
    ("can_time_range", "Api"),
    ("can_read", "AdvancedDataType"),
    ("can_read", "AvailableDomains"),
    ("can_read", "Explore"),
    ("can_read", "ExploreFormDataRestApi"),
    ("can_write", "ExploreFormDataRestApi"),
    ("can_read", "ExplorePermalinkRestApi"),
    ("can_write", "ExplorePermalinkRestApi"),
    ("can_read", "DashboardFilterStateRestApi"),
    ("can_write", "DashboardFilterStateRestApi"),
    ("can_read", "DashboardPermalinkRestApi"),
    ("can_write", "DashboardPermalinkRestApi"),
    ("can_get_value", "KV"),
    ("can_store", "KV"),
    ("can_read", "Query"),
    ("can_read", "Tag"),
    ("can_tags", "TagView"),
    ("menu_access", "Home"),
    ("menu_access", "Charts"),
    ("menu_access", "Dashboards"),
    ("menu_access", "Data"),
    ("menu_access", "Datasets"),
}

# The read API and datasource grants are needed to render the imported charts
# and dashboards. None of these permits saving a chart, dashboard or dataset.
VIEWER_PERMISSIONS = {
    ("can_csv", "Superset"),
    ("can_dashboard_permalink", "Superset"),
    ("can_dashboard", "Superset"),
    ("can_explore_json", "Superset"),
    ("can_fetch_datasource_metadata", "Superset"),
    ("can_log", "Superset"),
    ("can_recent_activity", "Log"),
    ("can_slice", "Superset"),
    ("can_export", "Chart"),
    ("can_read", "Chart"),
    ("can_export", "Dashboard"),
    ("can_read", "Dashboard"),
    ("can_view_chart_as_table", "Dashboard"),
    ("can_view_query", "Dashboard"),
    ("can_read", "Dataset"),
    ("can_get", "Datasource"),
    ("can_get_column_values", "Datasource"),
    ("can_samples", "Datasource"),
    ("can_query", "Api"),
    ("can_query_form_data", "Api"),
    ("can_time_range", "Api"),
    ("can_read", "AdvancedDataType"),
    ("can_read", "AvailableDomains"),
    ("can_read", "Explore"),
    ("can_read", "ExploreFormDataRestApi"),
    ("can_read", "ExplorePermalinkRestApi"),
    ("can_read", "DashboardFilterStateRestApi"),
    ("can_read", "DashboardPermalinkRestApi"),
    ("can_get_value", "KV"),
    ("can_read", "Tag"),
    ("can_tags", "TagView"),
    ("menu_access", "Home"),
    ("menu_access", "Charts"),
    ("menu_access", "Dashboards"),
    ("menu_access", "Data"),
    ("menu_access", "Datasets"),
}

AUTHOR_PERMISSIONS = VIEWER_PERMISSIONS | {
    ("can_explore", "Superset"),
    ("can_share_chart", "Superset"),
    ("can_share_dashboard", "Superset"),
    ("can_write", "Chart"),
    ("can_write", "Dashboard"),
    ("can_write", "ExploreFormDataRestApi"),
    ("can_write", "ExplorePermalinkRestApi"),
    ("can_write", "DashboardFilterStateRestApi"),
    ("can_write", "DashboardPermalinkRestApi"),
    ("can_store", "KV"),
}

ROLES = {
    ROLE_NAME: BASE_PERMISSIONS,
    "Hospital Analytics Viewer": VIEWER_PERMISSIONS,
    "Hospital Analytics Author": AUTHOR_PERMISSIONS,
}


app = create_app()
with app.app_context():
    security_manager = app.appbuilder.sm
    datasource_prefix = "[{}].".format(os.environ["ANALYTICS_DATASOURCE_NAME"])
    datasource_permissions = [
        permission
        for permission in db.session.query(security_manager.permissionview_model).all()
        if (
            permission.permission.name == "datasource_access"
            and permission.view_menu.name.startswith(datasource_prefix)
        )
    ]
    if not datasource_permissions:
        raise RuntimeError("no Analytics datasource permissions were discovered")

    for role_name, base_permissions in ROLES.items():
        desired = list(datasource_permissions)
        missing = []
        for permission_name, view_name in sorted(base_permissions):
            permission = security_manager.find_permission_view_menu(
                permission_name, view_name
            )
            if permission is None:
                missing.append("{}|{}".format(permission_name, view_name))
            else:
                desired.append(permission)
        if missing:
            raise RuntimeError(
                "missing Superset permissions for {}: {}".format(
                    role_name, ",".join(missing)
                )
            )
        role = security_manager.find_role(role_name) or security_manager.add_role(
            role_name
        )
        role.permissions = list({item.id: item for item in desired}.values())
        print(
            "SUPERSET_ROLE=PASS role={} permissions={}".format(
                role_name, len(role.permissions)
            )
        )
    db.session.commit()
