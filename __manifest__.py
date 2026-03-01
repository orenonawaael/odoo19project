{
    "name": "Dashboard Project",
    "version": "19.0.1.0.0",
    "category": "Project",
    "summary": "Services/Project",
    "depends": ["project", "web"],
    "data": [
        "security/ir.model.access.csv",
        "views/dashboard_project_views.xml",
        "views/project_completion_view.xml",
        "views/project_dashboard_client_action.xml",
        "views/project_dashboard_report.xml",
        "views/dashboard_project_menus.xml",
    ],

    "assets": {
    "web.assets_backend": [
        "dashboard_project/static/src/css/completion_list.css",
        "dashboard_project/static/src/css/dashboard_project.css",
        ],
    },

    "installable": True,
    "application": True,
    "license": "LGPL-3",
}
