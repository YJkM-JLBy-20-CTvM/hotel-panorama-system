import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db_connection import get_connection


def init_db():
    conn = get_connection()
    if conn is None:
        raise SystemExit("Не удалось подключиться к БД hotel_panorama")
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS roles (
        role_id SERIAL PRIMARY KEY,
        role_name VARCHAR(50) UNIQUE NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id SERIAL PRIMARY KEY,
        username VARCHAR(50) UNIQUE NOT NULL,
        password_hash VARCHAR(64) NOT NULL,
        salt VARCHAR(32) NOT NULL,
        role_id INTEGER NOT NULL REFERENCES roles (role_id),
        full_name VARCHAR(150) NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS clients (
        client_id SERIAL PRIMARY KEY,
        full_name VARCHAR(150) NOT NULL,
        phone VARCHAR(20),
        email VARCHAR(100),
        address VARCHAR(250),
        room_category VARCHAR(50),
        comment TEXT,
        UNIQUE (full_name, phone)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS services (
        service_id SERIAL PRIMARY KEY,
        service_name VARCHAR(150) UNIQUE NOT NULL,
        unit VARCHAR(30) NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS materials (
        material_id SERIAL PRIMARY KEY,
        material_name VARCHAR(150) UNIQUE NOT NULL,
        unit VARCHAR(30),
        price NUMERIC(12, 2) NOT NULL CHECK (price >= 0)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS operations (
        operation_id SERIAL PRIMARY KEY,
        operation_name VARCHAR(150) UNIQUE NOT NULL,
        rate_hour NUMERIC(12, 2) NOT NULL CHECK (rate_hour >= 0)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS service_materials (
        id SERIAL PRIMARY KEY,
        service_id INTEGER NOT NULL REFERENCES services (service_id) ON DELETE CASCADE,
        material_id INTEGER NOT NULL REFERENCES materials (material_id),
        norm NUMERIC(10, 3) NOT NULL CHECK (norm > 0),
        UNIQUE (service_id, material_id)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS service_operations (
        id SERIAL PRIMARY KEY,
        service_id INTEGER NOT NULL REFERENCES services (service_id) ON DELETE CASCADE,
        operation_id INTEGER NOT NULL REFERENCES operations (operation_id),
        norm_hours NUMERIC(10, 2) NOT NULL CHECK (norm_hours > 0),
        UNIQUE (service_id, operation_id)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS service_costs (
        service_id INTEGER PRIMARY KEY REFERENCES services (service_id) ON DELETE CASCADE,
        material_cost NUMERIC(12, 2) NOT NULL,
        work_cost NUMERIC(12, 2) NOT NULL,
        prime_cost NUMERIC(12, 2) NOT NULL,
        markup NUMERIC(5, 2) NOT NULL,
        price NUMERIC(12, 2) NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        order_id SERIAL PRIMARY KEY,
        order_number VARCHAR(30) UNIQUE NOT NULL,
        order_date DATE NOT NULL DEFAULT CURRENT_DATE,
        client_id INTEGER NOT NULL REFERENCES clients (client_id),
        check_in DATE NOT NULL,
        check_out DATE NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'Новый'
            CHECK (status IN ('Новый', 'В работе', 'Выполнен', 'Отменён')),
        created_by INTEGER REFERENCES users (user_id),
        CHECK (check_out > check_in)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS order_items (
        item_id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES orders (order_id) ON DELETE CASCADE,
        service_id INTEGER NOT NULL REFERENCES services (service_id),
        quantity NUMERIC(10, 2) NOT NULL CHECK (quantity > 0),
        price NUMERIC(12, 2) NOT NULL CHECK (price >= 0)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS action_log (
        log_id SERIAL PRIMARY KEY,
        user_id INTEGER REFERENCES users (user_id),
        action_date TIMESTAMP NOT NULL DEFAULT NOW(),
        action_type VARCHAR(50) NOT NULL,
        details TEXT
    );
    """)

    for role in ("admin", "manager", "observer"):
        cur.execute(
            "INSERT INTO roles (role_name) VALUES (%s) ON CONFLICT DO NOTHING;",
            (role,),
        )

    cur.execute("SELECT COUNT(*) FROM users WHERE username = 'admin';")
    if cur.fetchone()[0] == 0:
        salt = os.urandom(16).hex()
        password_hash = hashlib.sha256(("12345" + salt).encode("utf-8")).hexdigest()
        cur.execute("""
            INSERT INTO users (username, password_hash, salt, role_id, full_name)
            SELECT %s, %s, %s, role_id, %s FROM roles WHERE role_name = 'admin';
        """, ("admin", password_hash, salt, "Администратор"))
        print("Создан администратор admin / 12345")

    conn.commit()
    cur.close()
    conn.close()
    print("База данных успешно инициализирована")


if __name__ == "__main__":
    init_db()
