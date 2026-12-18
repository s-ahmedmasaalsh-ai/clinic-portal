from datetime import date, timedelta

from src.extensions import db
from src.models.entities.support import EquipmentAsset, EquipmentMaintenance
from tests.fixtures.scheduling import login
from tests.fixtures.support import create_support_clinic


def test_equipment_manager_can_register_assets_and_record_calibration(app, client):
    with app.app_context():
        clinic = create_support_clinic()
        manager_email = clinic["equipment_manager"].email
        doctor_email = clinic["doctor"].user.email
        manager_id = clinic["equipment_manager"].id

    login(client, doctor_email)
    assert client.get("/equipment/assets").status_code == 403
    client.post("/auth/logout")

    login(client, manager_email)
    response = client.get("/equipment/assets")
    assert response.status_code == 200
    assert b"Equipment maintenance" in response.data

    today = date.today()
    response = client.post(
        "/equipment/assets",
        data={
            "asset_tag": "cal-100",
            "name": "Lab balance",
            "next_maintenance_date": (today + timedelta(days=60)).isoformat(),
            "calibration_due_date": (today - timedelta(days=1)).isoformat(),
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"CAL-100" in response.data
    assert b"Overdue" in response.data

    with app.app_context():
        asset = db.session.execute(
            db.select(EquipmentAsset).where(EquipmentAsset.asset_tag == "CAL-100")
        ).scalar_one()
        asset_id = asset.id

    next_calibration = today + timedelta(days=90)
    response = client.post(
        f"/equipment/assets/{asset_id}/maintenance",
        data={
            "maintenance_type": "Calibration",
            "performed_on": today.isoformat(),
            "next_due_date": next_calibration.isoformat(),
            "note": "Calibration passed",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Calibration passed" in response.data
    assert b"Overdue" not in response.data

    with app.app_context():
        asset = db.session.get(EquipmentAsset, asset_id)
        entries = (
            db.session.execute(
                db.select(EquipmentMaintenance).where(
                    EquipmentMaintenance.asset_id == asset_id
                )
            )
            .scalars()
            .all()
        )
        assert asset.calibration_due_date == next_calibration
        assert len(entries) == 1
        assert entries[0].manager_id == manager_id

    client.post("/auth/logout")
    login(client, doctor_email)
    response = client.get("/doctor/equipment/assets")
    assert response.status_code == 200
    assert b"CAL-100" in response.data
    assert b"Lab balance" in response.data
    assert b"Calibration passed" not in response.data
    assert (
        client.post(
            f"/equipment/assets/{asset_id}/maintenance",
            data={"maintenance_type": "Maintenance", "performed_on": today.isoformat()},
        ).status_code
        == 403
    )
