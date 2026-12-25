"""Explicit router lists keep the two authentication policies isolated."""


def register_desk(app):
    from routes import route_dashboard, route_auth, route_users, route_dhan, route_trading, route_command

    for module in (route_dashboard, route_auth, route_users, route_dhan, route_trading, route_command):
        app.include_router(module.router)


def register_pipeline(app, prefix):
    from routes.route_pipeline import router

    app.include_router(router, prefix=prefix)
