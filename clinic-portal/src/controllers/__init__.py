"""Domain blueprint registration for the application factory."""


def register_blueprints(app):
    """Register only implemented domains; empty future modules stay unmounted."""

    from src.controllers.appointment_controller import appointment_bp
    from src.controllers.audit_controller import audit_bp
    from src.controllers.auth_controller import auth_bp
    from src.controllers.clinical_controller import clinical_bp
    from src.controllers.equipment_controller import equipment_bp
    from src.controllers.lab_controller import lab_bp
    from src.controllers.admin_controller import admin_bp
    from src.controllers.profile_controller import profile_bp
    from src.controllers.patient_records_controller import patient_records_bp
    from src.controllers.pharmacy_controller import pharmacy_bp

    for blueprint in (
        auth_bp,
        appointment_bp,
        admin_bp,
        profile_bp,
        clinical_bp,
        pharmacy_bp,
        lab_bp,
        equipment_bp,
        audit_bp,
        patient_records_bp,
    ):
        app.register_blueprint(blueprint)
