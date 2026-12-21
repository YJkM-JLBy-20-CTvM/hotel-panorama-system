from datetime import datetime

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QSpinBox, QPushButton,
    QTableWidget, QTableWidgetItem, QLabel, QMessageBox, QDateEdit,
    QAbstractItemView
)
from PyQt5.QtCore import QDate

from db_connection import get_connection
from utils.logger import log_action

STATUSES = ["Новый", "В работе", "Выполнен", "Отменён"]
ALLOWED_TRANSITIONS = {
    "Новый": {"В работе", "Отменён"},
    "В работе": {"Выполнен", "Отменён"},
    "Выполнен": set(),
    "Отменён": set(),
}


class OrderWindow(QWidget):
    def __init__(self, user_id, editable=True, role="manager"):
        super().__init__()
        self.user_id = user_id
        self.editable = editable
        self.role = role
        self.items = []
        self.setWindowTitle("Заказы")
        self.resize(1050, 680)

        layout = QVBoxLayout()

        top = QHBoxLayout()
        self.client_combo = QComboBox()
        self.check_in = QDateEdit()
        self.check_in.setCalendarPopup(True)
        self.check_in.setDate(QDate.currentDate())
        self.check_out = QDateEdit()
        self.check_out.setCalendarPopup(True)
        self.check_out.setDate(QDate.currentDate().addDays(1))
        self.check_in.dateChanged.connect(self.refresh_table)
        self.check_out.dateChanged.connect(self.refresh_table)
        top.addWidget(QLabel("Клиент:"))
        top.addWidget(self.client_combo)
        top.addWidget(QLabel("Заезд:"))
        top.addWidget(self.check_in)
        top.addWidget(QLabel("Выезд:"))
        top.addWidget(self.check_out)
        layout.addLayout(top)

        row = QHBoxLayout()
        self.service_combo = QComboBox()
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 1000)
        btn_add = QPushButton("Добавить позицию")
        btn_add.clicked.connect(self.add_item)
        btn_add.setEnabled(self.editable)
        row.addWidget(QLabel("Услуга:"))
        row.addWidget(self.service_combo)
        row.addWidget(QLabel("Кол-во:"))
        row.addWidget(self.qty_spin)
        row.addWidget(btn_add)
        layout.addLayout(row)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Услуга", "Кол-во", "Цена", "Сумма"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table)

        self.total_label = QLabel("Итого: 0,00 руб.")
        layout.addWidget(self.total_label)

        self.btn_save = QPushButton("Создать заказ")
        self.btn_save.clicked.connect(self.create_order)
        self.btn_save.setEnabled(self.editable)
        layout.addWidget(self.btn_save)

        layout.addWidget(QLabel("Список заказов:"))
        self.orders_table = QTableWidget(0, 8)
        self.orders_table.setHorizontalHeaderLabels([
            "ID", "Номер", "Дата", "Клиент", "Заезд", "Выезд", "Статус", "Стоимость, руб."
        ])
        self.orders_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.orders_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.orders_table.cellClicked.connect(self.fill_status_combo)
        layout.addWidget(self.orders_table)

        actions = QHBoxLayout()
        self.status_combo = QComboBox()
        self.status_combo.addItems(STATUSES)
        self.btn_change_status = QPushButton("Сменить статус")
        self.btn_change_status.clicked.connect(self.change_status)
        self.btn_change_status.setEnabled(self.editable)
        self.btn_delete_order = QPushButton("Удалить заказ")
        self.btn_delete_order.clicked.connect(self.delete_order)
        self.btn_delete_order.setEnabled(role == "admin")
        btn_refresh = QPushButton("Обновить")
        btn_refresh.clicked.connect(self.load_orders)
        actions.addWidget(QLabel("Статус:"))
        actions.addWidget(self.status_combo)
        actions.addWidget(self.btn_change_status)
        actions.addWidget(self.btn_delete_order)
        actions.addWidget(btn_refresh)
        layout.addLayout(actions)

        self.setLayout(layout)
        self.load_dictionaries()
        self.load_orders()

    def load_dictionaries(self):
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("SELECT client_id, full_name FROM clients ORDER BY full_name;")
            for cid, name in cur.fetchall():
                self.client_combo.addItem(name, cid)
            cur.execute("""
                SELECT s.service_id, s.service_name, c.price
                FROM services s
                JOIN service_costs c ON c.service_id = s.service_id
                ORDER BY s.service_name;
            """)
            for sid, name, price in cur.fetchall():
                self.service_combo.addItem(f"{name} — {price:.2f} руб.", (sid, float(price)))
        finally:
            cur.close()
            conn.close()

    def add_item(self):
        if not self.editable:
            return
        if self.service_combo.count() == 0:
            return
        sid, price = self.service_combo.currentData()
        qty = self.qty_spin.value()
        name = self.service_combo.currentText().split(" — ")[0]
        self.items.append((sid, name, qty, price))
        self.refresh_table()

    def refresh_table(self):
        self.table.setRowCount(len(self.items))
        nights = (self.check_out.date().toPyDate()
                  - self.check_in.date().toPyDate()).days
        total = 0.0
        for i, (_, name, qty, price) in enumerate(self.items):
            if name.startswith("Проживание"):
                amount = price * nights
            else:
                amount = qty * price
            total += amount
            values = [name, str(qty), f"{price:.2f}", f"{amount:.2f}"]
            for j, value in enumerate(values):
                self.table.setItem(i, j, QTableWidgetItem(value))
        self.total_label.setText(f"Итого: {total:.2f} руб.")

    def create_order(self):
        if not self.editable or self.client_combo.count() == 0 or not self.items:
            QMessageBox.warning(self, "Ошибка", "Выберите клиента и добавьте позиции")
            return
        client_id = self.client_combo.currentData()
        check_in = self.check_in.date().toPyDate()
        check_out = self.check_out.date().toPyDate()
        if check_out <= check_in:
            QMessageBox.warning(self, "Ошибка",
                                "Дата выезда должна быть позже даты заезда")
            return
        number = "З-" + datetime.now().strftime("%Y%m%d-%H%M%S")
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO orders (order_number, order_date, client_id,
                                    check_in, check_out, status, created_by)
                VALUES (%s, %s, %s, %s, %s, 'Новый', %s)
                RETURNING order_id;
            """, (number, QDate.currentDate().toPyDate(), client_id,
                  check_in, check_out, self.user_id))
            order_id = cur.fetchone()[0]
            for sid, _, qty, price in self.items:
                cur.execute("""
                    INSERT INTO order_items (order_id, service_id, quantity, price)
                    VALUES (%s, %s, %s, %s);
                """, (order_id, sid, qty, price))
            log_action(cur, self.user_id, "Создание заказа", f"Заказ {number}")
            conn.commit()
            QMessageBox.information(self, "Готово", f"Заказ {number} создан")
            self.items = []
            self.refresh_table()
            self.load_orders()
        except Exception as e:
            conn.rollback()
            QMessageBox.critical(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()

    def load_orders(self):
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT o.order_id, o.order_number, o.order_date, c.full_name,
                       o.check_in, o.check_out, o.status,
                       COALESCE(SUM(CASE WHEN s.service_name LIKE 'Проживание%'
                            THEN oi.price * (o.check_out - o.check_in)
                            ELSE oi.quantity * oi.price END), 0) AS total
                FROM orders o
                JOIN clients c ON c.client_id = o.client_id
                LEFT JOIN order_items oi ON oi.order_id = o.order_id
                LEFT JOIN services s ON s.service_id = oi.service_id
                GROUP BY o.order_id, o.order_number, o.order_date, c.full_name,
                         o.check_in, o.check_out, o.status
                ORDER BY o.order_date DESC, o.order_id DESC;
            """)
            rows = cur.fetchall()
            self.orders_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                values = [
                    row[0], row[1],
                    row[2].strftime("%d.%m.%Y"),
                    row[3],
                    row[4].strftime("%d.%m.%Y"),
                    row[5].strftime("%d.%m.%Y"),
                    row[6],
                    f"{float(row[7]):.2f}",
                ]
                for j, value in enumerate(values):
                    self.orders_table.setItem(i, j, QTableWidgetItem(str(value)))
        finally:
            cur.close()
            conn.close()

    def _selected_order_id(self):
        row = self.orders_table.currentRow()
        if row < 0:
            return None
        return int(self.orders_table.item(row, 0).text())

    def fill_status_combo(self, row, _column):
        status = self.orders_table.item(row, 6).text()
        index = self.status_combo.findText(status)
        if index >= 0:
            self.status_combo.setCurrentIndex(index)

    def change_status(self):
        if not self.editable:
            return
        row = self.orders_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите заказ")
            return
        order_id = int(self.orders_table.item(row, 0).text())
        current_status = self.orders_table.item(row, 6).text()
        status = self.status_combo.currentText()
        if status == current_status:
            QMessageBox.information(self, "Статус",
                                    f"Заказ уже в статусе «{current_status}»")
            return
        if status not in ALLOWED_TRANSITIONS.get(current_status, set()):
            QMessageBox.warning(
                self, "Ошибка",
                f"Переход из «{current_status}» в «{status}» невозможен")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("UPDATE orders SET status = %s WHERE order_id = %s;",
                        (status, order_id))
            log_action(cur, self.user_id, "Изменение статуса заказа",
                       f"Заказ {order_id}: {status}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_orders()

    def delete_order(self):
        if self.role != "admin":
            return
        order_id = self._selected_order_id()
        if order_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите заказ")
            return
        if QMessageBox.question(self, "Подтверждение",
                                f"Удалить заказ ID {order_id}?") != QMessageBox.Yes:
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM orders WHERE order_id = %s;", (order_id,))
            log_action(cur, self.user_id, "Удаление заказа", f"ID {order_id}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_orders()
