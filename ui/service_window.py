from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QMessageBox, QTabWidget, QComboBox,
    QDoubleSpinBox, QAbstractItemView
)

from db_connection import get_connection
from utils.logger import log_action
from db_insert import recalculate_costs


class ServiceWindow(QWidget):
    def __init__(self, user_id, editable=True):
        super().__init__()
        self.user_id = user_id
        self.editable = editable
        self.setWindowTitle("Услуги и спецификации")
        self.resize(1100, 700)

        tabs = QTabWidget()
        tabs.addTab(self._build_services_tab(), "Услуги")
        tabs.addTab(self._build_materials_tab(), "Материалы")
        tabs.addTab(self._build_operations_tab(), "Операции")
        tabs.addTab(self._build_norms_tab(), "Нормы и операции")

        layout = QVBoxLayout()
        layout.addWidget(tabs)
        self.setLayout(layout)

        self.load_services()
        self.load_materials()
        self.load_operations()
        self.load_services_combo()
        self.load_material_combo()
        self.load_operation_combo()
        self.load_norms()

    @staticmethod
    def _make_table(labels):
        table = QTableWidget(0, len(labels))
        table.setHorizontalHeaderLabels(labels)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        return table

    # ------------------------------------------------------------------
    # Услуги
    # ------------------------------------------------------------------
    def _build_services_tab(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.services_table = self._make_table([
            "ID", "Название", "Ед. изм.", "Материалы, руб.", "Работы, руб.",
            "Себестоимость, руб.", "Наценка, %", "Цена, руб.",
        ])
        layout.addWidget(self.services_table)

        form = QHBoxLayout()
        self.service_name_input = QLineEdit()
        self.service_unit_input = QLineEdit()
        form.addWidget(QLabel("Название:"))
        form.addWidget(self.service_name_input)
        form.addWidget(QLabel("Ед. изм.:"))
        form.addWidget(self.service_unit_input)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        self.btn_add_service = QPushButton("Добавить")
        self.btn_update_service = QPushButton("Изменить")
        self.btn_delete_service = QPushButton("Удалить")
        self.btn_recalc = QPushButton("Пересчитать стоимость")
        for btn in (self.btn_add_service, self.btn_update_service,
                    self.btn_delete_service, self.btn_recalc):
            buttons.addWidget(btn)
            if not self.editable:
                btn.setEnabled(False)
        layout.addLayout(buttons)

        self.btn_add_service.clicked.connect(self.add_service)
        self.btn_update_service.clicked.connect(self.update_service)
        self.btn_delete_service.clicked.connect(self.delete_service)
        self.btn_recalc.clicked.connect(self.recalc_services)
        self.services_table.cellClicked.connect(self.fill_service_inputs)
        widget.setLayout(layout)
        return widget

    def load_services(self):
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT s.service_id, s.service_name, s.unit,
                       COALESCE(c.material_cost, 0), COALESCE(c.work_cost, 0),
                       COALESCE(c.prime_cost, 0), COALESCE(c.markup, 33),
                       COALESCE(c.price, 0)
                FROM services s
                LEFT JOIN service_costs c ON c.service_id = s.service_id
                ORDER BY s.service_id;
            """)
            rows = cur.fetchall()
            self.services_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, value in enumerate(row):
                    self.services_table.setItem(i, j, QTableWidgetItem(str(value)))
        finally:
            cur.close()
            conn.close()

    def _selected_id(self, table, column=0):
        row = table.currentRow()
        if row < 0:
            return None
        return int(table.item(row, column).text())

    def fill_service_inputs(self, row, _column):
        self.service_name_input.setText(self.services_table.item(row, 1).text())
        self.service_unit_input.setText(self.services_table.item(row, 2).text())

    def add_service(self):
        if not self.editable:
            return
        name = self.service_name_input.text().strip()
        unit = self.service_unit_input.text().strip()
        if not name or not unit:
            QMessageBox.warning(self, "Ошибка", "Укажите название и единицу измерения")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO services (service_name, unit) VALUES (%s, %s);",
                (name, unit))
            recalculate_costs(cur)
            log_action(cur, self.user_id, "Добавление услуги", name)
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_services()
        self.load_services_combo()

    def update_service(self):
        if not self.editable:
            return
        service_id = self._selected_id(self.services_table)
        if service_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите услугу")
            return
        name = self.service_name_input.text().strip()
        unit = self.service_unit_input.text().strip()
        if not name or not unit:
            QMessageBox.warning(self, "Ошибка", "Укажите название и единицу измерения")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE services SET service_name = %s, unit = %s WHERE service_id = %s;",
                (name, unit, service_id))
            log_action(cur, self.user_id, "Изменение услуги", f"ID {service_id}: {name}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_services()
        self.load_services_combo()

    def delete_service(self):
        if not self.editable:
            return
        service_id = self._selected_id(self.services_table)
        if service_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите услугу")
            return
        if QMessageBox.question(self, "Подтверждение",
                                f"Удалить услугу ID {service_id}?") != QMessageBox.Yes:
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM services WHERE service_id = %s;", (service_id,))
            log_action(cur, self.user_id, "Удаление услуги", f"ID {service_id}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_services()
        self.load_services_combo()
        self.load_norms()

    def recalc_services(self):
        if not self.editable:
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            recalculate_costs(cur)
            log_action(cur, self.user_id, "Пересчёт стоимости", "Все услуги")
            conn.commit()
        finally:
            cur.close()
            conn.close()
        self.load_services()

    # ------------------------------------------------------------------
    # Материалы
    # ------------------------------------------------------------------
    def _build_materials_tab(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.materials_table = self._make_table(["ID", "Материал", "Ед. изм.", "Цена, руб."])
        layout.addWidget(self.materials_table)

        form = QHBoxLayout()
        self.material_name_input = QLineEdit()
        self.material_unit_input = QLineEdit()
        self.material_price_input = QLineEdit()
        form.addWidget(QLabel("Название:"))
        form.addWidget(self.material_name_input)
        form.addWidget(QLabel("Ед. изм.:"))
        form.addWidget(self.material_unit_input)
        form.addWidget(QLabel("Цена:"))
        form.addWidget(self.material_price_input)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        self.btn_add_material = QPushButton("Добавить")
        self.btn_update_material = QPushButton("Изменить")
        self.btn_delete_material = QPushButton("Удалить")
        for btn in (self.btn_add_material, self.btn_update_material,
                    self.btn_delete_material):
            buttons.addWidget(btn)
            if not self.editable:
                btn.setEnabled(False)
        layout.addLayout(buttons)

        self.btn_add_material.clicked.connect(self.add_material)
        self.btn_update_material.clicked.connect(self.update_material)
        self.btn_delete_material.clicked.connect(self.delete_material)
        self.materials_table.cellClicked.connect(self.fill_material_inputs)
        widget.setLayout(layout)
        return widget

    def load_materials(self):
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("SELECT material_id, material_name, unit, price "
                        "FROM materials ORDER BY material_id;")
            rows = cur.fetchall()
            self.materials_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, value in enumerate(row):
                    self.materials_table.setItem(i, j, QTableWidgetItem(str(value)))
        finally:
            cur.close()
            conn.close()

    def fill_material_inputs(self, row, _column):
        self.material_name_input.setText(self.materials_table.item(row, 1).text())
        self.material_unit_input.setText(self.materials_table.item(row, 2).text())
        self.material_price_input.setText(self.materials_table.item(row, 3).text())

    def add_material(self):
        if not self.editable:
            return
        name = self.material_name_input.text().strip()
        unit = self.material_unit_input.text().strip()
        try:
            price = float(self.material_price_input.text().replace(",", "."))
        except ValueError:
            QMessageBox.warning(self, "Ошибка", "Некорректная цена")
            return
        if not name or price < 0:
            QMessageBox.warning(self, "Ошибка", "Проверьте название и цену")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO materials (material_name, unit, price) VALUES (%s, %s, %s);",
                (name, unit, price))
            recalculate_costs(cur)
            log_action(cur, self.user_id, "Добавление материала", name)
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_materials()
        self.load_material_combo()
        self.load_services()

    def update_material(self):
        if not self.editable:
            return
        material_id = self._selected_id(self.materials_table)
        if material_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите материал")
            return
        try:
            price = float(self.material_price_input.text().replace(",", "."))
        except ValueError:
            QMessageBox.warning(self, "Ошибка", "Некорректная цена")
            return
        name = self.material_name_input.text().strip()
        unit = self.material_unit_input.text().strip()
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE materials SET material_name = %s, unit = %s, price = %s "
                "WHERE material_id = %s;",
                (name, unit, price, material_id))
            recalculate_costs(cur)
            log_action(cur, self.user_id, "Изменение материала", f"ID {material_id}: {name}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_materials()
        self.load_material_combo()
        self.load_services()

    def delete_material(self):
        if not self.editable:
            return
        material_id = self._selected_id(self.materials_table)
        if material_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите материал")
            return
        if QMessageBox.question(self, "Подтверждение",
                                f"Удалить материал ID {material_id}?") != QMessageBox.Yes:
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM materials WHERE material_id = %s;", (material_id,))
            recalculate_costs(cur)
            log_action(cur, self.user_id, "Удаление материала", f"ID {material_id}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(
                self, "Ошибка",
                "Материал используется в спецификации или произошла ошибка: " + str(e))
        finally:
            cur.close()
            conn.close()
        self.load_materials()
        self.load_material_combo()
        self.load_services()

    # ------------------------------------------------------------------
    # Операции
    # ------------------------------------------------------------------
    def _build_operations_tab(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.operations_table = self._make_table(
            ["ID", "Операция", "Ставка, руб./час"])
        layout.addWidget(self.operations_table)

        form = QHBoxLayout()
        self.operation_name_input = QLineEdit()
        self.operation_rate_input = QLineEdit()
        form.addWidget(QLabel("Название:"))
        form.addWidget(self.operation_name_input)
        form.addWidget(QLabel("Ставка:"))
        form.addWidget(self.operation_rate_input)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        self.btn_add_operation = QPushButton("Добавить")
        self.btn_update_operation = QPushButton("Изменить")
        self.btn_delete_operation = QPushButton("Удалить")
        for btn in (self.btn_add_operation, self.btn_update_operation,
                    self.btn_delete_operation):
            buttons.addWidget(btn)
            if not self.editable:
                btn.setEnabled(False)
        layout.addLayout(buttons)

        self.btn_add_operation.clicked.connect(self.add_operation)
        self.btn_update_operation.clicked.connect(self.update_operation)
        self.btn_delete_operation.clicked.connect(self.delete_operation)
        self.operations_table.cellClicked.connect(self.fill_operation_inputs)
        widget.setLayout(layout)
        return widget

    def load_operations(self):
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("SELECT operation_id, operation_name, rate_hour "
                        "FROM operations ORDER BY operation_id;")
            rows = cur.fetchall()
            self.operations_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, value in enumerate(row):
                    self.operations_table.setItem(i, j, QTableWidgetItem(str(value)))
        finally:
            cur.close()
            conn.close()

    def fill_operation_inputs(self, row, _column):
        self.operation_name_input.setText(self.operations_table.item(row, 1).text())
        self.operation_rate_input.setText(self.operations_table.item(row, 2).text())

    def add_operation(self):
        if not self.editable:
            return
        name = self.operation_name_input.text().strip()
        try:
            rate = float(self.operation_rate_input.text().replace(",", "."))
        except ValueError:
            QMessageBox.warning(self, "Ошибка", "Некорректная ставка")
            return
        if not name or rate < 0:
            QMessageBox.warning(self, "Ошибка", "Проверьте название и ставку")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO operations (operation_name, rate_hour) VALUES (%s, %s);",
                (name, rate))
            recalculate_costs(cur)
            log_action(cur, self.user_id, "Добавление операции", name)
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_operations()
        self.load_operation_combo()
        self.load_services()

    def update_operation(self):
        if not self.editable:
            return
        operation_id = self._selected_id(self.operations_table)
        if operation_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите операцию")
            return
        try:
            rate = float(self.operation_rate_input.text().replace(",", "."))
        except ValueError:
            QMessageBox.warning(self, "Ошибка", "Некорректная ставка")
            return
        name = self.operation_name_input.text().strip()
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "UPDATE operations SET operation_name = %s, rate_hour = %s "
                "WHERE operation_id = %s;",
                (name, rate, operation_id))
            recalculate_costs(cur)
            log_action(cur, self.user_id, "Изменение операции", f"ID {operation_id}: {name}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self.load_operations()
        self.load_operation_combo()
        self.load_services()

    def delete_operation(self):
        if not self.editable:
            return
        operation_id = self._selected_id(self.operations_table)
        if operation_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите операцию")
            return
        if QMessageBox.question(self, "Подтверждение",
                                f"Удалить операцию ID {operation_id}?") != QMessageBox.Yes:
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM operations WHERE operation_id = %s;", (operation_id,))
            recalculate_costs(cur)
            log_action(cur, self.user_id, "Удаление операции", f"ID {operation_id}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(
                self, "Ошибка",
                "Операция используется или произошла ошибка: " + str(e))
        finally:
            cur.close()
            conn.close()
        self.load_operations()
        self.load_operation_combo()
        self.load_services()

    # ------------------------------------------------------------------
    # Нормы расхода и технологические операции услуги
    # ------------------------------------------------------------------
    def _build_norms_tab(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.norms_service_combo = QComboBox()
        self.norms_service_combo.currentIndexChanged.connect(self.load_norms)
        layout.addWidget(QLabel("Услуга:"))
        layout.addWidget(self.norms_service_combo)

        layout.addWidget(QLabel("Нормы расхода материалов:"))
        self.norms_materials_table = self._make_table(["ID", "Материал", "Норма"])
        layout.addWidget(self.norms_materials_table)
        m_form = QHBoxLayout()
        self.norm_material_combo = QComboBox()
        self.norm_value_spin = QDoubleSpinBox()
        self.norm_value_spin.setRange(0.001, 1000)
        self.norm_value_spin.setDecimals(3)
        self.btn_add_norm = QPushButton("Добавить норму")
        self.btn_remove_norm = QPushButton("Удалить норму")
        m_form.addWidget(QLabel("Материал:"))
        m_form.addWidget(self.norm_material_combo)
        m_form.addWidget(QLabel("Норма:"))
        m_form.addWidget(self.norm_value_spin)
        m_form.addWidget(self.btn_add_norm)
        m_form.addWidget(self.btn_remove_norm)
        layout.addLayout(m_form)

        layout.addWidget(QLabel("Технологические операции:"))
        self.norms_operations_table = self._make_table(["ID", "Операция", "Нормо-часы"])
        layout.addWidget(self.norms_operations_table)
        o_form = QHBoxLayout()
        self.norm_operation_combo = QComboBox()
        self.norm_hours_spin = QDoubleSpinBox()
        self.norm_hours_spin.setRange(0.01, 1000)
        self.norm_hours_spin.setDecimals(2)
        self.btn_add_op_norm = QPushButton("Добавить операцию")
        self.btn_remove_op_norm = QPushButton("Удалить операцию")
        o_form.addWidget(QLabel("Операция:"))
        o_form.addWidget(self.norm_operation_combo)
        o_form.addWidget(QLabel("Нормо-часы:"))
        o_form.addWidget(self.norm_hours_spin)
        o_form.addWidget(self.btn_add_op_norm)
        o_form.addWidget(self.btn_remove_op_norm)
        layout.addLayout(o_form)

        for btn in (self.btn_add_norm, self.btn_remove_norm,
                    self.btn_add_op_norm, self.btn_remove_op_norm):
            if not self.editable:
                btn.setEnabled(False)
                btn.setEnabled(False)
        self.btn_add_norm.clicked.connect(self.add_material_norm)
        self.btn_remove_norm.clicked.connect(self.remove_material_norm)
        self.btn_add_op_norm.clicked.connect(self.add_operation_norm)
        self.btn_remove_op_norm.clicked.connect(self.remove_operation_norm)
        widget.setLayout(layout)
        return widget

    def load_services_combo(self):
        current = self.norms_service_combo.currentData()
        self.norms_service_combo.blockSignals(True)
        self.norms_service_combo.clear()
        conn = get_connection()
        if conn is not None:
            cur = conn.cursor()
            try:
                cur.execute("SELECT service_id, service_name FROM services "
                            "ORDER BY service_id;")
                for sid, name in cur.fetchall():
                    self.norms_service_combo.addItem(name, sid)
            finally:
                cur.close()
                conn.close()
        if current is not None:
            index = self.norms_service_combo.findData(current)
            if index >= 0:
                self.norms_service_combo.setCurrentIndex(index)
        self.norms_service_combo.blockSignals(False)

    def load_material_combo(self):
        self.norm_material_combo.clear()
        conn = get_connection()
        if conn is not None:
            cur = conn.cursor()
            try:
                cur.execute("SELECT material_id, material_name FROM materials "
                            "ORDER BY material_name;")
                for mid, name in cur.fetchall():
                    self.norm_material_combo.addItem(name, mid)
            finally:
                cur.close()
                conn.close()

    def load_operation_combo(self):
        self.norm_operation_combo.clear()
        conn = get_connection()
        if conn is not None:
            cur = conn.cursor()
            try:
                cur.execute("SELECT operation_id, operation_name FROM operations "
                            "ORDER BY operation_name;")
                for oid, name in cur.fetchall():
                    self.norm_operation_combo.addItem(name, oid)
            finally:
                cur.close()
                conn.close()

    def load_norms(self):
        if not hasattr(self, "norms_materials_table"):
            return
        service_id = self.norms_service_combo.currentData()
        if service_id is None:
            self.norms_materials_table.setRowCount(0)
            self.norms_operations_table.setRowCount(0)
            return
        conn = get_connection()
        if conn is None:
            return
        cur = conn.cursor()
        try:
            cur.execute("""
                SELECT sm.id, m.material_name, sm.norm
                FROM service_materials sm
                JOIN materials m ON m.material_id = sm.material_id
                WHERE sm.service_id = %s
                ORDER BY sm.id;
            """, (service_id,))
            rows = cur.fetchall()
            self.norms_materials_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, value in enumerate(row):
                    self.norms_materials_table.setItem(i, j, QTableWidgetItem(str(value)))

            cur.execute("""
                SELECT so.id, o.operation_name, so.norm_hours
                FROM service_operations so
                JOIN operations o ON o.operation_id = so.operation_id
                WHERE so.service_id = %s
                ORDER BY so.id;
            """, (service_id,))
            rows = cur.fetchall()
            self.norms_operations_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, value in enumerate(row):
                    self.norms_operations_table.setItem(i, j, QTableWidgetItem(str(value)))
        finally:
            cur.close()
            conn.close()

    def _refresh_after_norm_change(self):
        conn = get_connection()
        cur = conn.cursor()
        try:
            recalculate_costs(cur)
            conn.commit()
        finally:
            cur.close()
            conn.close()
        self.load_services()
        self.load_norms()

    def add_material_norm(self):
        if not self.editable:
            return
        service_id = self.norms_service_combo.currentData()
        material_id = self.norm_material_combo.currentData()
        if service_id is None or material_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите услугу и материал")
            return
        norm = self.norm_value_spin.value()
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO service_materials (service_id, material_id, norm)
                VALUES (%s, %s, %s)
                ON CONFLICT (service_id, material_id)
                DO UPDATE SET norm = EXCLUDED.norm;
            """, (service_id, material_id, norm))
            log_action(cur, self.user_id, "Изменение спецификации",
                       f"Услуга {service_id}, материал {material_id}, норма {norm}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self._refresh_after_norm_change()

    def remove_material_norm(self):
        if not self.editable:
            return
        norm_id = self._selected_id(self.norms_materials_table)
        if norm_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите строку нормы")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM service_materials WHERE id = %s;", (norm_id,))
            log_action(cur, self.user_id, "Удаление нормы расхода", f"ID {norm_id}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self._refresh_after_norm_change()

    def add_operation_norm(self):
        if not self.editable:
            return
        service_id = self.norms_service_combo.currentData()
        operation_id = self.norm_operation_combo.currentData()
        if service_id is None or operation_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите услугу и операцию")
            return
        hours = self.norm_hours_spin.value()
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO service_operations (service_id, operation_id, norm_hours)
                VALUES (%s, %s, %s)
                ON CONFLICT (service_id, operation_id)
                DO UPDATE SET norm_hours = EXCLUDED.norm_hours;
            """, (service_id, operation_id, hours))
            log_action(cur, self.user_id, "Изменение технологических операций",
                       f"Услуга {service_id}, операция {operation_id}, часы {hours}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self._refresh_after_norm_change()

    def remove_operation_norm(self):
        if not self.editable:
            return
        norm_id = self._selected_id(self.norms_operations_table)
        if norm_id is None:
            QMessageBox.warning(self, "Ошибка", "Выберите строку операции")
            return
        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM service_operations WHERE id = %s;", (norm_id,))
            log_action(cur, self.user_id, "Удаление технологической операции", f"ID {norm_id}")
            conn.commit()
        except Exception as e:
            conn.rollback()
            QMessageBox.warning(self, "Ошибка", str(e))
        finally:
            cur.close()
            conn.close()
        self._refresh_after_norm_change()
