import json
import os

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QMessageBox, QFileDialog, QAbstractItemView
)

from db_connection import get_connection
from utils.logger import log_action


class ClientsWindow(QWidget):
    def __init__(self, user_id, editable=True):
        super().__init__()
        self.user_id = user_id
        self.editable = editable
        self.setWindowTitle("Клиенты")
        self.resize(1100, 620)

        layout = QVBoxLayout()
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "ID", "ФИО", "Телефон", "Email", "Адрес", "Категория номера", "Комментарий"
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellClicked.connect(self.fill_inputs)
        layout.addWidget(self.table)

        self.full_name_input = QLineEdit()
        self.phone_input = QLineEdit()
        self.email_input = QLineEdit()
        self.address_input = QLineEdit()
        self.category_input = QLineEdit()
        self.comment_input = QLineEdit()

        form1 = QHBoxLayout()
        form1.addWidget(QLabel("ФИО:"))
        form1.addWidget(self.full_name_input)
        form1.addWidget(QLabel("Телефон:"))
        form1.addWidget(self.phone_input)
        form1.addWidget(QLabel("Email:"))
        form1.addWidget(self.email_input)
        layout.addLayout(form1)

        form2 = QHBoxLayout()
        form2.addWidget(QLabel("Адрес:"))
        form2.addWidget(self.address_input)
        form2.addWidget(QLabel("Категория:"))
        form2.addWidget(self.category_input)
        form2.addWidget(QLabel("Комментарий:"))
        form2.addWidget(self.comment_input)
        layout.addLayout(form2)

        buttons = QHBoxLayout()
        self.btn_add = QPushButton("Добавить")
        self.btn_update = QPushButton("Изменить")
        self.btn_delete = QPushButton("Удалить")
        self.btn_import = QPushButton("Импорт из JSON")
        for btn in (self.btn_add, self.btn_update, self.btn_delete, self.btn_import):
            buttons.addWidget(btn)
            btn.setEnabled(self.editable)
        layout.addLayout(buttons)

        self.btn_add.clicked.connect(self.add_client)
        self.btn_update.clicked.connect(self.update_client)
        self.btn_delete.clicked.connect(self.delete_client)
        self.btn_import.clicked.connect(self.import_from_json)

        self.setLayout(layout)
        self.load_data()

    def load_data(self):
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT client_id, full_name, phone, email, address,
                       room_category, comment
                FROM clients
                ORDER BY client_id;
            """)
            rows = cur.fetchall()
            self.table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, value in enumerate(row):
                    self.table.setItem(i, j, QTableWidgetItem("" if value is None else str(value)))
        finally:
            cur.close()
            conn.close()

    def fill_inputs(self, row, _column):
        def value(col):
            item = self.table.item(row, col)
            return item.text() if item else ""

        self.full_name_input.setText(value(1))
        self.phone_input.setText(value(2))
        self.email_input.setText(value(3))
        self.address_input.setText(value(4))
        self.category_input.setText(value(5))
        self.comment_input.setText(value(6))

    def _selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        return int(self.table.item(row, 0).text())

    def add_client(self):
        if not self.editable:
            return
        full_name = self.full_name_input.text().strip()
        if not full_name:
            QMessageBox.warning(self, "Ошибка", "Введите ФИО клиента")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO clients
                    (full_name, phone, email, address, room_category, comment)
                VALUES (%s, %s, %s, %s, %s, %s);
            """, (full_name, self.phone_input.text().strip(),
                  self.email_input.text().strip(), self.address_input.text().strip(),
                  self.category_input.text().strip(), self.comment_input.text().strip()))
            log_action(cur, self.user_id, "Добавление клиента", full_name)
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_data()

    def update_client(self):
        if not self.editable:
            return
        client_id = self._selected_id()
        if client_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите клиента")
            return
        full_name = self.full_name_input.text().strip()
        if not full_name:
            QMessageBox.warning(self, "Ошибка", "Введите ФИО клиента")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE clients
                SET full_name = %s, phone = %s, email = %s, address = %s,
                    room_category = %s, comment = %s
                WHERE client_id = %s;
            """, (full_name, self.phone_input.text().strip(),
                  self.email_input.text().strip(), self.address_input.text().strip(),
                  self.category_input.text().strip(), self.comment_input.text().strip(),
                  client_id))
            log_action(cur, self.user_id, "Изменение клиента",
                       f"ID {client_id}: {full_name}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_data()

    def delete_client(self):
        if not self.editable:
            return
        client_id = self._selected_id()
        if client_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите клиента")
            return
        if QMessageBox.question(self, "Подтверждение",
                                f"Удалить клиента ID {client_id}?") != QMessageBox.Yes:
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM clients WHERE client_id = %s;", (client_id,))
            log_action(cur, self.user_id, "Удаление клиента", f"ID {client_id}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(
                self, "Ошибка",
                "Клиент связан с заказами или произошла ошибка: " + str(e))
        finally:
            cur.close()
            conn.close()
        self.load_data()

    def import_from_json(self):
        if not self.editable:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Выбор файла клиентов", "", "Файлы JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось прочитать файл: {e}")
            return
        if not isinstance(data, list):
            QMessageBox.warning(self, "Ошибка", "Ожидается массив объектов JSON")
            return

        conn = get_connection()
        cur = conn.cursor()
        added = 0
        try:
            for item in data:
                if not isinstance(item, dict):
                    continue
                cur.execute(
                    "SELECT 1 FROM clients WHERE full_name = %s AND phone = %s;",
                    (item.get("ФИО"), item.get("телефон")))
                if cur.fetchone() is not None:
                    continue
                cur.execute("""
                    INSERT INTO clients
                        (full_name, phone, email, address, room_category, comment)
                    VALUES (%s, %s, %s, %s, %s, %s);
                """, (item.get("ФИО"), item.get("телефон"), item.get("email"),
                      item.get("адрес"), item.get("категория_номера"),
                      item.get("комментарий") or ""))
                added += 1
            log_action(cur, self.user_id, "Импорт клиентов",
                       f"Файл {os.path.basename(path)}, добавлено {added}")
            conn.commit()
            QMessageBox.information(self, "Импорт завершён",
                                    f"Добавлено клиентов: {added}")
            self.load_data()
        except Exception as e:
            conn.rollback()
            QMessageBox.critical(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
