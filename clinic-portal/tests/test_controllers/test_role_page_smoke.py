from src.models.entities.user import ROLE_EQUIPMENT_MANAGER, ROLE_LAB_TECHNICIAN
from tests.fixtures.clinical import clinical_data, issue
from tests.fixtures.scheduling import create_user, login


def test_role_pages_return_200_for_owner_and_403_for_other_role(client, clinical_data):
    data = clinical_data
    lab_technician = create_user(ROLE_LAB_TECHNICIAN, name="Smoke Lab Technician")
    equipment_manager = create_user(ROLE_EQUIPMENT_MANAGER, name="Smoke Equipment Manager")
    prescription, _ = issue(data)

    pages_by_role = {
        data.patient: [
            "/appointments/book",
            "/patient/appointments",
            "/patient/records",
            "/patient/records/export",
            f"/patient/records/{data.patient.id}",
        ],
        data.doctor: [
            f"/appointments/api/slots?doctor_id={data.profile.user_id}",
            "/doctor/appointments",
            "/doctor/profile",
            "/doctor/labs",
            "/doctor/labs/request",
            "/doctor/equipment/request",
            "/doctor/equipment/assets",
            f"/clinical/consultation/{data.visit.id}",
            f"/clinical/patients/{data.patient.id}/history",
        ],
        data.admin: ["/admin/users", "/admin/users/new", f"/admin/users/{data.patient.id}/edit", "/admin/schedule", "/admin/audit-log", "/admin/audit-log/export"],
        data.pharmacist: [
            "/pharmacy/prescriptions",
            f"/pharmacy/prescriptions/{prescription.id}",
            "/pharmacy/inventory",
        ],
        lab_technician: ["/lab/requests"],
        equipment_manager: ["/equipment/requests", "/equipment/assets"],
    }

    for owner, paths in pages_by_role.items():
        login(client, owner)
        assert client.get("/dashboard").status_code == 200, f"{owner.role} dashboard"
        assert client.get("/notifications").status_code == 200, f"{owner.role} notifications"
        client.post("/auth/logout")
        for path in paths:
            login(client, owner)
            assert client.get(path).status_code == 200, f"{owner.role}: {path}"
            client.post("/auth/logout")

            wrong_role = data.doctor if owner.role == "patient" else data.patient
            login(client, wrong_role)
            assert client.get(path).status_code == 403, f"{wrong_role.role} should not open {path}"
            client.post("/auth/logout")
