"""Domain blueprint registration for the application factory."""


def register_blueprints(app):
    """Register only implemented domains; empty future modules stay unmounted."""

    from src.controllers.appointment_controller import appointment_bp
    from src.controllers.auth_controller import auth_bp
    from src.controllers.clinical_controller import clinical_bp
    from src.controllers.pharmacy_controller import pharmacy_bp

    for blueprint in (auth_bp, appointment_bp, clinical_bp, pharmacy_bp):
        app.register_blueprint(blueprint)
