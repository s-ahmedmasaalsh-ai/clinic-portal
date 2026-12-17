import re

from src.models.entities.pharmacy import PrescriptionStatus
from src.models.services.dispensing_service import DispensingService
from tests.fixtures.clinical import clinical_data, issue
from tests.fixtures.scheduling import PASSWORD, login


def csrf_token(response):
    return re.search(rb'name="csrf_token"[^>]+value="([^"]+)"', response.data)[1].decode()


def login_with_csrf(client, user):
    login_page = client.get('/auth/login')
    assert client.post('/auth/login', data={
        'email': user.email, 'password': PASSWORD, 'csrf_token': csrf_token(login_page),
    }).status_code == 302


def test_pharmacy_permissions_queue_partial_replay_and_doctor_status(client, clinical_data):
    d = clinical_data
    rx, meds = issue(d, (8, 0))
    url = f'/pharmacy/prescriptions/{rx.id}'
    payload = {f'quantity_{item.id}': n for item, n in zip(rx.items, ('3', '0'))}
    assert client.get('/pharmacy/prescriptions').status_code == 302
    for actor in (d.doctor, d.patient, d.admin):
        login(client, actor)
        for restricted in ('/pharmacy/prescriptions', url, '/pharmacy/inventory'):
            assert client.get(restricted).status_code == 403
        assert client.post(url, data=payload).status_code == 403
        assert client.post('/pharmacy/inventory', data={'name': 'Forbidden', 'stock_quantity': 1}).status_code == 403
        assert client.post(f'/pharmacy/inventory/{meds[0].id}/stock').status_code == 403
        assert client.post(f'/pharmacy/inventory/{meds[0].id}/deactivate').status_code == 403
        client.post('/auth/logout')
    login(client, d.pharmacist)
    assert url.encode() in client.get('/pharmacy/prescriptions').data
    assert b'Quantity dispensed' in client.get(url).data
    assert client.post(url, data={}).status_code == 422
    assert client.post(url, data=payload | {f'quantity_{rx.items[1].id}': 1}).status_code == 409
    assert client.post(url, data=payload).status_code == 303
    assert client.post(url, data=payload).status_code == 409
    assert b'Partially Dispensed' in client.get(url).data
    assert rx.status == PrescriptionStatus.PARTIAL and meds[0].stock_quantity == 5
    client.post('/auth/logout')
    login(client, d.doctor)
    history = client.get(f'/clinical/patients/{d.patient.id}/history')
    assert b'Partially Dispensed' in history.data and b'3/5 dispensed' in history.data


def test_inventory_routes_csrf_and_validation(app, client, clinical_data):
    d = clinical_data
    app.config['WTF_CSRF_ENABLED'] = True
    login_with_csrf(client, d.pharmacist)
    url = '/pharmacy/inventory'
    page = client.get(url)
    assert page.status_code == 200
    token = csrf_token(page)
    assert client.post(url, data={'name': 'Demo Stock', 'stock_quantity': 0}).status_code == 400
    assert client.post(url, data={'name': 'Demo Stock', 'stock_quantity': -1, 'csrf_token': token}).status_code == 422
    assert client.post(url, data={'name': 'Demo Stock', 'stock_quantity': 0, 'csrf_token': token}).status_code == 303
    [med] = DispensingService().inventory(d.pharmacist)
    stock_url = f'{url}/{med.id}/stock'
    remove_url = f'{url}/{med.id}/deactivate'
    assert client.post(stock_url).status_code == client.post(remove_url).status_code == 400
    data = {f'stock-{med.id}-version': med.version, f'stock-{med.id}-csrf_token': token}
    assert client.post(stock_url, data=data | {f'stock-{med.id}-stock_quantity': -5}).status_code == 422
    assert client.post(stock_url, data=data | {f'stock-{med.id}-stock_quantity': 5}).status_code == 303
    assert med.stock_quantity == 5
    assert client.post(stock_url, data=data | {f'stock-{med.id}-stock_quantity': 7}).status_code == 409
    assert client.post(remove_url, data={f'remove-{med.id}-version': med.version,
                                        f'remove-{med.id}-csrf_token': token}).status_code == 303
    assert b'Inactive' in client.get(url).data and not med.is_active


def test_dispensing_csrf(app, client, clinical_data):
    d = clinical_data
    rx, [med] = issue(d)
    app.config['WTF_CSRF_ENABLED'] = True
    login_with_csrf(client, d.pharmacist)
    url = f'/pharmacy/prescriptions/{rx.id}'
    payload = {f'quantity_{rx.items[0].id}': 5}
    assert client.post(url, data=payload).status_code == 400
    assert med.stock_quantity == 10 and rx.status == PrescriptionStatus.NEW
    assert client.post(url, data=payload | {'csrf_token': csrf_token(client.get(url))}).status_code == 303
    assert med.stock_quantity == 5 and rx.status == PrescriptionStatus.DISPENSED
