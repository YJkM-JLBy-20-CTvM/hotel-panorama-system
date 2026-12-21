import json
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db_connection import get_connection

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def insert_initial_data():
    conn = get_connection()
    if conn is None:
        raise SystemExit("Не удалось подключиться к БД hotel_panorama")
    cur = conn.cursor()

    services = [
        ("Проживание стандарт (сутки)", "сутки"),
        ("Проживание люкс (сутки)", "сутки"),
        ("Завтрак шведский стол", "чел."),
        ("Трансфер в аэропорт", "чел."),
        ("Поздний выезд", "чел."),
    ]
    for name, unit in services:
        cur.execute(
            "INSERT INTO services (service_name, unit) VALUES (%s, %s) "
            "ON CONFLICT (service_name) DO NOTHING;",
            (name, unit),
        )

    materials = [
        ("Комплект белья и расходников", "компл.", 650.00),
        ("Тапочки и гигиенический набор", "компл.", 220.00),
        ("Продукты для завтрака", "компл.", 380.00),
    ]
    for name, unit, price in materials:
        cur.execute(
            "INSERT INTO materials (material_name, unit, price) VALUES (%s, %s, %s) "
            "ON CONFLICT (material_name) DO NOTHING;",
            (name, unit, price),
        )

    operations = [
        ("Уборка номера", 450.00),
        ("Приём гостей", 350.00),
        ("Трансфер", 900.00),
        ("Контроль качества", 300.00),
    ]
    for name, rate in operations:
        cur.execute(
            "INSERT INTO operations (operation_name, rate_hour) VALUES (%s, %s) "
            "ON CONFLICT (operation_name) DO NOTHING;",
            (name, rate),
        )

    norms = [
        ("Проживание стандарт (сутки)", "Комплект белья и расходников", 1),
        ("Проживание стандарт (сутки)", "Тапочки и гигиенический набор", 1),
        ("Проживание люкс (сутки)", "Комплект белья и расходников", 2),
        ("Проживание люкс (сутки)", "Тапочки и гигиенический набор", 2),
        ("Завтрак шведский стол", "Продукты для завтрака", 1),
        ("Трансфер в аэропорт", "Комплект белья и расходников", 1),
    ]
    for service, material, norm in norms:
        cur.execute("""
            INSERT INTO service_materials (service_id, material_id, norm)
            SELECT s.service_id, m.material_id, %s
            FROM services s, materials m
            WHERE s.service_name = %s AND m.material_name = %s
            ON CONFLICT (service_id, material_id) DO NOTHING;
        """, (norm, service, material))

    work = [
        ("Проживание стандарт (сутки)", "Уборка номера", 2),
        ("Проживание стандарт (сутки)", "Приём гостей", 1),
        ("Проживание стандарт (сутки)", "Контроль качества", 1),
        ("Проживание люкс (сутки)", "Уборка номера", 2),
        ("Проживание люкс (сутки)", "Приём гостей", 1),
        ("Проживание люкс (сутки)", "Контроль качества", 1),
        ("Завтрак шведский стол", "Уборка номера", 1),
        ("Трансфер в аэропорт", "Трансфер", 2),
        ("Трансфер в аэропорт", "Приём гостей", 1),
        ("Поздний выезд", "Приём гостей", 1),
    ]
    for service, operation, hours in work:
        cur.execute("""
            INSERT INTO service_operations (service_id, operation_id, norm_hours)
            SELECT s.service_id, o.operation_id, %s
            FROM services s, operations o
            WHERE s.service_name = %s AND o.operation_name = %s
            ON CONFLICT (service_id, operation_id) DO NOTHING;
        """, (hours, service, operation))

    recalculate_costs(cur)

    clients_path = os.path.join(ROOT, "data", "Заказчики.json")
    with open(clients_path, "r", encoding="utf-8") as f:
        clients = json.load(f)
    for item in clients:
        cur.execute(
            "SELECT 1 FROM clients WHERE full_name = %s AND phone = %s",
            (item.get("ФИО"), item.get("телефон")),
        )
        if cur.fetchone() is None:
            cur.execute("""
                INSERT INTO clients
                    (full_name, phone, email, address, room_category, comment)
                VALUES (%s, %s, %s, %s, %s, %s);
            """, (item.get("ФИО"), item.get("телефон"), item.get("email"),
                  item.get("адрес"), item.get("категория_номера"),
                  item.get("комментарий") or ""))

    conn.commit()
    cur.close()
    conn.close()
    print("База данных заполнена начальными данными")


def recalculate_costs(cur):
    """Пересчитывает себестоимость и цену всех услуг (наценка 33%)."""
    cur.execute("""
        SELECT s.service_id,
               COALESCE((SELECT SUM(sm.norm * m.price)
                         FROM service_materials sm
                         JOIN materials m ON m.material_id = sm.material_id
                         WHERE sm.service_id = s.service_id), 0) AS material_cost,
               COALESCE((SELECT SUM(so.norm_hours * o.rate_hour)
                         FROM service_operations so
                         JOIN operations o ON o.operation_id = so.operation_id
                         WHERE so.service_id = s.service_id), 0) AS work_cost
        FROM services s
        ORDER BY s.service_id;
    """)
    for service_id, material_cost, work_cost in cur.fetchall():
        prime_cost = material_cost + work_cost
        price = (prime_cost * Decimal("1.33")).quantize(Decimal("0.01"))
        cur.execute("""
            INSERT INTO service_costs
                (service_id, material_cost, work_cost, prime_cost, markup, price)
            VALUES (%s, %s, %s, %s, 33, %s)
            ON CONFLICT (service_id) DO UPDATE SET
                material_cost = EXCLUDED.material_cost,
                work_cost = EXCLUDED.work_cost,
                prime_cost = EXCLUDED.prime_cost,
                markup = EXCLUDED.markup,
                price = EXCLUDED.price;
        """, (service_id, material_cost, work_cost, prime_cost, price))


if __name__ == "__main__":
    insert_initial_data()
