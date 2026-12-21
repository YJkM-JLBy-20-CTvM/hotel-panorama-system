import hashlib
import os
import sys
from datetime import datetime
from functools import wraps

from flask import Flask, request, jsonify

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "db"))

from db_connection import get_connection

app = Flask(__name__)
try:
    app.json.ensure_ascii = False
except Exception:
    pass


def short_name(full_name):
    parts = full_name.split()
    if len(parts) >= 2:
        return f"{parts[0]} {parts[1][0]}."
    return full_name


def fmt_date(value):
    return value.strftime("%d.%m.%Y")


def parse_date(value):
    return datetime.strptime(value, "%d.%m.%Y").date()


def auth_required(roles=None):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            auth = request.authorization
            if not auth or not auth.username or not auth.password:
                return jsonify({"error": "Требуется аутентификация"}), 401
            conn = get_connection()
            if conn is None:
                return jsonify({"error": "Нет подключения к БД"}), 500
            cur = conn.cursor()
            try:
                cur.execute("""
                    SELECT u.user_id, u.password_hash, u.salt, r.role_name
                    FROM users u
                    JOIN roles r ON r.role_id = u.role_id
                    WHERE u.username = %s;
                """, (auth.username,))
                row = cur.fetchone()
            finally:
                cur.close()
                conn.close()
            if not row:
                return jsonify({"error": "Неверный пользователь"}), 401
            digest = hashlib.sha256(
                (auth.password + row[2]).encode("utf-8")).hexdigest()
            if digest != row[1]:
                return jsonify({"error": "Неверный пароль"}), 401
            if roles and row[3] not in roles:
                return jsonify({"error": "Недостаточно прав"}), 403
            request.user_id = row[0]
            request.user_role = row[3]
            return fn(*args, **kwargs)
        return wrapper
    return decorator


@app.route("/api/products", methods=["GET"])
@auth_required()
def get_products():
    conn = get_connection()
    if conn is None:
        return jsonify({"error": "Нет подключения к БД"}), 500
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT s.service_id, s.service_name, s.unit, c.price
            FROM services s
            JOIN service_costs c ON c.service_id = s.service_id
            ORDER BY s.service_id;
        """)
        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()
    return jsonify([
        {"id": r[0], "name": r[1], "unit": r[2], "price": float(r[3])}
        for r in rows
    ])


@app.route("/api/customers", methods=["GET"])
@auth_required()
def get_customers():
    conn = get_connection()
    if conn is None:
        return jsonify({"error": "Нет подключения к БД"}), 500
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT client_id, full_name, phone, email, room_category
            FROM clients ORDER BY client_id;
        """)
        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()
    return jsonify([
        {"id": r[0], "name": short_name(r[1]), "phone": r[2],
         "email": r[3], "room_category": r[4]}
        for r in rows
    ])


def calc_order(cur, order_id, check_in, check_out):
    nights = (check_out - check_in).days
    cur.execute("""
        SELECT oi.service_id, s.service_name, oi.quantity, oi.price
        FROM order_items oi
        JOIN services s ON s.service_id = oi.service_id
        WHERE oi.order_id = %s
        ORDER BY oi.item_id;
    """, (order_id,))
    items = []
    total = 0.0
    for sid, name, qty, price in cur.fetchall():
        qty = float(qty)
        price = float(price)
        if name.startswith("Проживание"):
            amount = price * nights
            items.append({
                "service_id": sid, "service": name,
                "price_per_night": price, "nights": nights,
                "quantity": qty, "total": round(amount, 2)})
        else:
            amount = price * qty
            items.append({
                "service_id": sid, "service": name,
                "quantity": qty, "price": price,
                "total": round(amount, 2)})
        total += amount
    return items, round(total, 2), nights


@app.route("/api/orders", methods=["POST"])
@auth_required(roles={"admin", "manager"})
def create_order():
    data = request.get_json(silent=True) or {}
    try:
        check_in = parse_date(data.get("check_in", ""))
        check_out = parse_date(data.get("check_out", ""))
    except ValueError:
        return jsonify({"error": "Даты должны быть в формате ДД.ММ.ГГГГ"}), 400
    if not data.get("client_id") or not data.get("items") or check_out <= check_in:
        return jsonify({"error": "Некорректные данные заказа"}), 400
    conn = get_connection()
    if conn is None:
        return jsonify({"error": "Нет подключения к БД"}), 500
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM clients WHERE client_id = %s;", (data["client_id"],))
        if cur.fetchone() is None:
            return jsonify({"error": "Клиент не найден"}), 404
        number = "З-" + datetime.now().strftime("%Y%m%d-%H%M%S")
        cur.execute("""
            INSERT INTO orders (order_number, order_date, client_id,
                                check_in, check_out, status, created_by)
            VALUES (%s, CURRENT_DATE, %s, %s, %s, 'Новый', %s)
            RETURNING order_id;
        """, (number, data["client_id"], check_in, check_out, request.user_id))
        order_id = cur.fetchone()[0]
        for item in data["items"]:
            cur.execute("SELECT price FROM service_costs WHERE service_id = %s;",
                        (item.get("service_id"),))
            row = cur.fetchone()
            if row is None or float(item.get("quantity", 0)) <= 0:
                conn.rollback()
                return jsonify({"error": "Некорректная позиция заказа"}), 400
            cur.execute("""
                INSERT INTO order_items (order_id, service_id, quantity, price)
                VALUES (%s, %s, %s, %s);
            """, (order_id, item["service_id"], item["quantity"], row[0]))
        cur.execute(
            "INSERT INTO action_log (user_id, action_type, details) "
            "VALUES (%s, %s, %s);",
            (request.user_id, "Создание заказа (API)", f"Заказ {number}"))
        conn.commit()
        items, total, nights = calc_order(cur, order_id, check_in, check_out)
        cur.execute("SELECT full_name FROM clients WHERE client_id = %s;",
                    (data["client_id"],))
        client_name = short_name(cur.fetchone()[0])
        return jsonify({
            "id": order_id, "number": number,
            "check_in": fmt_date(check_in), "check_out": fmt_date(check_out),
            "nights": nights, "client": client_name,
            "items": items, "total": total}), 201
    except Exception:
        conn.rollback()
        return jsonify({"error": "Ошибка сохранения заказа"}), 500
    finally:
        cur.close()
        conn.close()


@app.route("/api/orders/<int:order_id>", methods=["GET"])
@auth_required()
def get_order(order_id):
    conn = get_connection()
    if conn is None:
        return jsonify({"error": "Нет подключения к БД"}), 500
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT o.order_number, o.order_date, o.check_in, o.check_out,
                   o.status, c.full_name
            FROM orders o
            JOIN clients c ON c.client_id = o.client_id
            WHERE o.order_id = %s;
        """, (order_id,))
        row = cur.fetchone()
        if row is None:
            return jsonify({"error": "Заказ не найден"}), 404
        items, total, nights = calc_order(cur, order_id, row[2], row[3])
        return jsonify({
            "id": order_id, "number": row[0], "order_date": fmt_date(row[1]),
            "check_in": fmt_date(row[2]), "check_out": fmt_date(row[3]),
            "nights": nights, "status": row[4],
            "client": short_name(row[5]), "items": items, "total": total})
    finally:
        cur.close()
        conn.close()


@app.route("/api/orders/<int:order_id>/total", methods=["GET"])
@auth_required()
def get_order_total(order_id):
    conn = get_connection()
    if conn is None:
        return jsonify({"error": "Нет подключения к БД"}), 500
    cur = conn.cursor()
    try:
        cur.execute("SELECT check_in, check_out FROM orders WHERE order_id = %s;",
                    (order_id,))
        row = cur.fetchone()
        if row is None:
            return jsonify({"error": "Заказ не найден"}), 404
        items, total, nights = calc_order(cur, order_id, row[0], row[1])
        stay_total = sum(i["total"] for i in items
                         if i["service"].startswith("Проживание"))
        return jsonify({"order_id": order_id, "nights": nights,
                        "stay_total": round(stay_total, 2), "total": total})
    finally:
        cur.close()
        conn.close()


@app.route("/api/report/summary", methods=["GET"])
@auth_required()
def report_summary():
    try:
        date_from = parse_date(request.args.get("from", ""))
        date_to = parse_date(request.args.get("to", ""))
    except ValueError:
        return jsonify({"error": "Даты должны быть в формате ДД.ММ.ГГГГ"}), 400
    conn = get_connection()
    if conn is None:
        return jsonify({"error": "Нет подключения к БД"}), 500
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT o.status, COUNT(DISTINCT o.order_id),
                   COALESCE(SUM(CASE WHEN s.service_name LIKE 'Проживание%%'
                        THEN oi.price * (o.check_out - o.check_in)
                        ELSE oi.quantity * oi.price END), 0)
            FROM orders o
            LEFT JOIN order_items oi ON oi.order_id = o.order_id
            LEFT JOIN services s ON s.service_id = oi.service_id
            WHERE o.order_date BETWEEN %s AND %s
            GROUP BY o.status;
        """, (date_from, date_to))
        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()
    return jsonify({
        "period": {"from": fmt_date(date_from), "to": fmt_date(date_to)},
        "orders_count": sum(r[1] for r in rows),
        "revenue": round(sum(float(r[2]) for r in rows), 2),
        "by_status": [{"status": r[0], "count": r[1],
                       "revenue": round(float(r[2]), 2)} for r in rows]})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
