import hashlib

from PyQt5.QtWidgets import (
    QWidget, QLabel, QLineEdit, QPushButton, QVBoxLayout, QMessageBox
)

from db_connection import get_connection
from utils.logger import log_action
from ui.main_window import MainWindow


class LoginWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Авторизация — Гостиница «Панорама»")
        self.resize(320, 200)
        layout = QVBoxLayout()
        self.login_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.btn_login = QPushButton("Войти")
        self.btn_login.clicked.connect(self.check_login)
        layout.addWidget(QLabel("Логин:"))
        layout.addWidget(self.login_input)
        layout.addWidget(QLabel("Пароль:"))
        layout.addWidget(self.password_input)
        layout.addWidget(self.btn_login)
        self.setLayout(layout)

    def check_login(self):
        username = self.login_input.text().strip()
        password = self.password_input.text().strip()
        if not username or not password:
            QMessageBox.warning(self, "Ошибка", "Введите логин и пароль")
            return
        conn = get_connection()
        if conn is None:
            QMessageBox.critical(self, "Ошибка", "Нет подключения к базе данных")
            return
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT u.user_id, u.full_name, u.password_hash, u.salt, r.role_name
                FROM users u
                JOIN roles r ON r.role_id = u.role_id
                WHERE u.username = %s;
            """, (username,))
            row = cur.fetchone()
            if row and self.verify(password, row[2], row[3]):
                user_id, full_name, _, _, role = row
                log_action(cur, user_id, "Вход", f"Пользователь {username}")
                conn.commit()
                self.window = MainWindow(user_id, full_name, role)
                self.window.show()
                self.close()
            else:
                QMessageBox.warning(self, "Ошибка", "Неверный логин или пароль")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()

    @staticmethod
    def verify(password, stored_hash, salt):
        digest = hashlib.sha256((password + salt).encode("utf-8")).hexdigest()
        return digest == stored_hash
