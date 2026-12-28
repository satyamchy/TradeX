"""Explicit router lists keep the two authentication policies isolated."""


def register_desk(app, dist):
    from routes import route_dashboard, route_auth, route_users, route_dhan, route_trading, m3_command_routes, m2_analysis_routes

    for module in (route_dashboard, route_auth, route_users, route_dhan, route_trading, m3_command_routes, m2_analysis_routes):
        app.include_router(module.router)

    preserve_command_names(app)
    if (dist / "index.html").is_file():
        from fastapi.staticfiles import StaticFiles
        app.include_router(route_dashboard.bundled)
        app.mount("/", StaticFiles(directory=dist, html=True))
    else:
        app.include_router(route_dashboard.backend_only)


def register_pipeline(app, prefix):
    from routes.route_pipeline import router

    app.include_router(router, prefix=prefix)


def preserve_command_names(app):
    """Keep generated client references stable after moving three Command schemas."""
    generate = app.openapi
    aliases = {
        "schemas__m3_command_schema__Command": "app__command__schemas__Command",
        "schemas__guardian_schema__Command": "modules__M5_position_monitoring__agents__position_guardian__schemas__Command",
        "schemas__trading_schema__Command": "routes__route_paper__Command",
    }

    def openapi():
        spec = generate()
        components = spec["components"]["schemas"]
        for key, original in aliases.items():
            if key in components:
                components[original] = components.pop(key)
        for path in ("command", "guardian", "paper"):
            body = spec["paths"]["/api/v1/" + path]["post"]["requestBody"]
            schema = body["content"]["application/json"]["schema"]
            key = schema["$ref"].split("/")[-1]
            if key in aliases:
                schema["$ref"] = "#/components/schemas/" + aliases[key]
        return spec

    app.openapi = openapi
