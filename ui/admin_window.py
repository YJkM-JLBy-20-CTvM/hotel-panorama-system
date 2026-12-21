import glob
import os
import shutil
import subprocess

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QMessageBox, QFileDialog, QComboBox,
    QTabWidget, QAbstractItemView
)

from db_connection import get_connection
from utils.logger import log_action
from utils.security import make_salt, hash_password


def find_pg_tool(name):
    found = shutil.which(name)
    if found:
        return found
    candidates = sorted(glob.glob(
        os.path.join("C:\\Program Files\\PostgreSQL", "*", "bin", name + ".exe")))
    if candidates:
        return candidates[-1]
    return name


class AdminWindow(QWidget):
    def __init__(self, user_id):
        super().__init__()
        self.user_id = user_id
        self.setWindowTitle("Администрирование")
        self.resize(1100, 680)

        tabs = QTabWidget()
        tabs.addTab(self._build_users_tab(), "Пользователи")
        tabs.addTab(self._build_backup_tab(), "Резервное копирование")
        tabs.addTab(self._build_log_tab(), "Журнал действий")
        layout = QVBoxLayout()
        layout.addWidget(tabs)
        self.setLayout(layout)

        self.load_users()
        self.load_action_log()

    # ------------------------------------------------------------------
    # Пользователи
    # ------------------------------------------------------------------
    def _build_users_tab(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.users_table = QTableWidget(0, 4)
        self.users_table.setHorizontalHeaderLabels(
            ["ID", "Логин", "Роль", "Полное имя"])
        self.users_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.users_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.users_table.cellClicked.connect(self.fill_user_inputs)
        layout.addWidget(self.users_table)

        form = QHBoxLayout()
        self.new_username_input = QLineEdit()
        self.new_password_input = QLineEdit()
        self.new_password_input.setEchoMode(QLineEdit.Password)
        self.new_fullname_input = QLineEdit()
        self.new_role_combo = QComboBox()
        self.new_role_combo.addItems(["manager", "observer", "admin"])
        form.addWidget(QLabel("Логин:"))
        form.addWidget(self.new_username_input)
        form.addWidget(QLabel("Пароль:"))
        form.addWidget(self.new_password_input)
        form.addWidget(QLabel("ФИО:"))
        form.addWidget(self.new_fullname_input)
        form.addWidget(QLabel("Роль:"))
        form.addWidget(self.new_role_combo)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        self.btn_add_user = QPushButton("Создать пользователя")
        self.btn_change_role = QPushButton("Сменить роль")
        self.btn_delete_user = QPushButton("Удалить пользователя")
        buttons.addWidget(self.btn_add_user)
        buttons.addWidget(self.btn_change_role)
        buttons.addWidget(self.btn_delete_user)
        layout.addLayout(buttons)

        self.btn_add_user.clicked.connect(self.add_user)
        self.btn_change_role.clicked.connect(self.change_role)
        self.btn_delete_user.clicked.connect(self.delete_user)
        widget.setLayout(layout)
        return widget

    def load_users(self):
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT u.user_id, u.username, r.role_name, u.full_name
                FROM users u
                JOIN roles r ON r.role_id = u.role_id
                ORDER BY u.user_id;
            """)
            rows = cur.fetchall()
            self.users_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, value in enumerate(row):
                    self.users_table.setItem(i, j, QTableWidgetItem(str(value)))
        finally:
            cur.close()
            conn.close()

    def fill_user_inputs(self, row, _column):
        self.new_username_input.setText(self.users_table.item(row, 1).text())
        self.new_fullname_input.setText(self.users_table.item(row, 3).text())
        role_index = self.new_role_combo.findText(self.users_table.item(row, 2).text())
        if role_index >= 0:
            self.new_role_combo.setCurrentIndex(role_index)

    def add_user(self):
        username = self.new_username_input.text().strip()
        password = self.new_password_input.text().strip()
        full_name = self.new_fullname_input.text().strip()
        role_name = self.new_role_combo.currentText()
        if not username or not password or not full_name:
            QMessageBox.warning(self, "Ошибка", "Заполните логин, пароль и ФИО")
            return
        salt = make_salt()
        password_hash = hash_password(password, salt)
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("SELECT role_id FROM roles WHERE role_name = %s;", (role_name,))
            row = cur.fetchone()
            if row is None:
                QMessageBox.warning(self, "Ошибка", "Роль не найдена")
                return
            cur.execute("""
                INSERT INTO users (username, password_hash, salt, role_id, full_name)
                VALUES (%s, %s, %s, %s, %s);
            """, (username, password_hash, salt, row[0], full_name))
            log_action(cur, self.user_id, "Создание пользователя",
                       f"{username} ({role_name})")
            conn.commit()
            QMessageBox.information(self, "Готово",
                                    f"Пользователь {username} создан")
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_users()

    def change_role(self):
        row = self.users_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите пользователя")
            return
        user_id = int(self.users_table.item(row, 0).text())
        role_name = self.new_role_combo.currentText()
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                UPDATE users
                SET role_id = (SELECT role_id FROM roles WHERE role_name = %s)
                WHERE user_id = %s;
            """, (role_name, user_id))
            log_action(cur, self.user_id, "Изменение роли пользователя",
                       f"ID {user_id}: {role_name}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_users()

    def delete_user(self):
        row = self.users_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите пользователя")
            return
        user_id = int(self.users_table.item(row, 0).text())
        if user_id == self.user_id:
            QMessageBox.warning(self, "Ошибка", "Нельзя удалить свою учётную запись")
            return
        if QMessageBox.question(self, "Подтверждение",
                                f"Удалить пользователя ID {user_id}?") != QMessageBox.Yes:
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("UPDATE action_log SET user_id = NULL WHERE user_id = %s;",
                        (user_id,))
            cur.execute("UPDATE orders SET created_by = NULL WHERE created_by = %s;",
                        (user_id,))
            cur.execute("DELETE FROM users WHERE user_id = %s;", (user_id,))
            log_action(cur, self.user_id, "Удаление пользователя", f"ID {user_id}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_users()

    # ------------------------------------------------------------------
    # Резервное копирование
    # ------------------------------------------------------------------
    def _build_backup_tab(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.addWidget(QLabel(
            "Резервное копирование базы данных hotel_panorama "
            "утилитами pg_dump / pg_restore."))
        self.btn_backup = QPushButton("Создать резервную копию")
        self.btn_restore = QPushButton("Восстановить из резервной копии")
        self.btn_backup.clicked.connect(self.backup_database)
        self.btn_restore.clicked.connect(self.restore_database)
        layout.addWidget(self.btn_backup)
        layout.addWidget(self.btn_restore)
        layout.addStretch()
        widget.setLayout(layout)
        return widget

    def _pg_env(self):
        env = os.environ.copy()
        env.setdefault("PGHOST", "localhost")
        env.setdefault("PGUSER", "postgres")
        env.setdefault("PGPASSWORD", "12345")
        env.setdefault("PGDATABASE", "hotel_panorama")
        return env

    def backup_database(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить резервную копию", "backup.dump", "Дамп (*.dump)")
        if not path:
            return
        try:
            subprocess.run(
                [find_pg_tool("pg_dump"), "-F", "c", "-f", path,
                 os.getenv("PGDATABASE", "hotel_panorama")],
                check=True, env=self._pg_env(), capture_output=True, text=True)
            conn = get_connection()
            cur = conn.cursor()
            log_action(cur, self.user_id, "Резервное копирование", path)
            conn.commit()
            cur.close()
            conn.close()
            QMessageBox.information(self, "Готово", "Резервная копия создана")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))

    def restore_database(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Выбрать файл резервной копии", "", "Дамп (*.dump)")
        if not path:
            return
        try:
            subprocess.run(
                [find_pg_tool("pg_restore"), "--clean", "--if-exists",
                 "-d", os.getenv("PGDATABASE", "hotel_panorama"), path],
                check=True, env=self._pg_env(), capture_output=True, text=True)
            conn = get_connection()
            cur = conn.cursor()
            log_action(cur, self.user_id, "Восстановление БД", path)
            conn.commit()
            cur.close()
            conn.close()
            QMessageBox.information(self, "Готово", "База данных восстановлена")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))

    # ------------------------------------------------------------------
    # Журнал действий
    # ------------------------------------------------------------------
    def _build_log_tab(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.log_table = QTableWidget(0, 4)
        self.log_table.setHorizontalHeaderLabels(
            ["Дата и время", "Пользователь", "Действие", "Подробности"])
        self.log_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.log_table)
        btn_refresh = QPushButton("Обновить")
        btn_refresh.clicked.connect(self.load_action_log)
        layout.addWidget(btn_refresh)
        widget.setLayout(layout)
        return widget

    def load_action_log(self):
        if not hasattr(self, "log_table"):
            return
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT l.action_date, COALESCE(u.username, '—'),
                       l.action_type, COALESCE(l.details, '')
                FROM action_log l
                LEFT JOIN users u ON u.user_id = l.user_id
                ORDER BY l.action_date DESC
                LIMIT 500;
            """)
            rows = cur.fetchall()
            self.log_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                values = [
                    row[0].strftime("%d.%m.%Y %H:%M:%S") if row[0] else "",
                    row[1], row[2], row[3],
                ]
                for j, value in enumerate(values):
                    self.log_table.setItem(i, j, QTableWidgetItem(str(value)))
        finally:
            cur.close()
            conn.close()
