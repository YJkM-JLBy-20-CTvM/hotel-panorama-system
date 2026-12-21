from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMessageBox,
    QTableWidget, QTableWidgetItem, QDateEdit
)
from PyQt5.QtCore import QDate

from db_connection import get_connection


class ReportWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Отчёты и аналитика")
        self.resize(1000, 600)

        layout = QVBoxLayout()
        date_layout = QHBoxLayout()
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addMonths(-1))
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.btn_generate = QPushButton("Сформировать")
        self.btn_generate.clicked.connect(self.generate_report)

        date_layout.addWidget(QLabel("С:"))
        date_layout.addWidget(self.date_from)
        date_layout.addWidget(QLabel("По:"))
        date_layout.addWidget(self.date_to)
        date_layout.addWidget(self.btn_generate)
        layout.addLayout(date_layout)

        layout.addWidget(QLabel("Итоги по заказам за период:"))
        self.orders_table = QTableWidget(0, 5)
        self.orders_table.setHorizontalHeaderLabels(
            ["Номер", "Дата", "Клиент", "Статус", "Стоимость, руб."])
        layout.addWidget(self.orders_table)

        layout.addWidget(QLabel("Загрузка по позициям:"))
        self.positions_table = QTableWidget(0, 3)
        self.positions_table.setHorizontalHeaderLabels(
            ["Услуга", "Количество", "Сумма, руб."])
        layout.addWidget(self.positions_table)

        self.revenue_label = QLabel("Выручка за период: 0,00 руб.")
        layout.addWidget(self.revenue_label)

        self.setLayout(layout)

    def generate_report(self):
        date_from = self.date_from.date().toPyDate()
        date_to = self.date_to.date().toPyDate()
        if date_to < date_from:
            QMessageBox.warning(self, "Ошибка", "Дата окончания раньше даты начала")
            return
        conn = get_connection()
        if conn is None:
            QMessageBox.critical(self, "Ошибка", "Нет подключения к базе данных")
            return
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT o.order_number, o.order_date, c.full_name, o.status,
                       COALESCE(SUM(CASE WHEN s.service_name LIKE 'Проживание%%'
                            THEN oi.price * (o.check_out - o.check_in)
                            ELSE oi.quantity * oi.price END), 0) AS total
                FROM orders o
                JOIN clients c ON c.client_id = o.client_id
                LEFT JOIN order_items oi ON oi.order_id = o.order_id
                LEFT JOIN services s ON s.service_id = oi.service_id
                WHERE o.order_date BETWEEN %s AND %s
                GROUP BY o.order_number, o.order_date, c.full_name, o.status
                ORDER BY o.order_date;
            """, (date_from, date_to))
            orders = cur.fetchall()
            if not orders:
                self.orders_table.setRowCount(0)
                self.positions_table.setRowCount(0)
                self.revenue_label.setText("Выручка за период: 0,00 руб.")
                QMessageBox.information(self, "Отчёт",
                                        "Нет данных за выбранный период")
                return
            cur.execute("""
                SELECT s.service_name, SUM(oi.quantity) AS qty,
                       SUM(CASE WHEN s.service_name LIKE 'Проживание%%'
                            THEN oi.price * (o.check_out - o.check_in)
                            ELSE oi.quantity * oi.price END) AS amount
                FROM order_items oi
                JOIN services s ON s.service_id = oi.service_id
                JOIN orders o ON o.order_id = oi.order_id
                WHERE o.order_date BETWEEN %s AND %s
                GROUP BY s.service_name
                ORDER BY amount DESC;
            """, (date_from, date_to))
            positions = cur.fetchall()
            self.fill_tables(orders, positions)
            revenue = sum(float(row[4]) for row in orders)
            self.revenue_label.setText(f"Выручка за период: {revenue:.2f} руб.")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()

    def fill_tables(self, orders, positions):
        self.orders_table.setRowCount(len(orders))
        for i, row in enumerate(orders):
            values = [row[0], row[1].strftime("%d.%m.%Y"), row[2], row[3], f"{float(row[4]):.2f}"]
            for j, value in enumerate(values):
                self.orders_table.setItem(i, j, QTableWidgetItem(str(value)))
        self.positions_table.setRowCount(len(positions))
        for i, row in enumerate(positions):
            values = [row[0], str(row[1]), f"{float(row[2]):.2f}"]
            for j, value in enumerate(values):
                self.positions_table.setItem(i, j, QTableWidgetItem(str(value)))
