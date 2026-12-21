from PyQt5.QtWidgets import QMainWindow, QWidget, QVBoxLayout, QLabel, QPushButton

from ui.service_window import ServiceWindow
from ui.order_window import OrderWindow
from ui.clients_window import ClientsWindow
from ui.report_window import ReportWindow
from ui.admin_window import AdminWindow

ROLE_TITLES = {
    "admin": "Администратор",
    "manager": "Менеджер",
    "observer": "Наблюдатель",
}


class MainWindow(QMainWindow):
    def __init__(self, user_id, full_name, role):
        super().__init__()
        self.user_id = user_id
        self.full_name = full_name
        self.role = role
        self.editable = role in ("admin", "manager")
        self.setWindowTitle("Гостиница «Панорама» — главное окно")
        self.resize(520, 420)

        central = QWidget()
        layout = QVBoxLayout()
        title = QLabel(f"Пользователь: {full_name}")
        title.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(title)
        layout.addWidget(QLabel(f"Роль: {ROLE_TITLES.get(role, role)}"))

        btn_service = QPushButton("Услуги и спецификации")
        btn_service.clicked.connect(self.open_service_window)
        layout.addWidget(btn_service)

        btn_orders = QPushButton("Заказы")
        btn_orders.clicked.connect(self.open_order_window)
        layout.addWidget(btn_orders)

        btn_clients = QPushButton("Клиенты")
        btn_clients.clicked.connect(self.open_clients_window)
        layout.addWidget(btn_clients)

        btn_reports = QPushButton("Отчёты и аналитика")
        btn_reports.clicked.connect(self.open_report_window)
        layout.addWidget(btn_reports)

        if role == "admin":
            btn_admin = QPushButton("Администрирование")
            btn_admin.clicked.connect(self.open_admin_window)
            layout.addWidget(btn_admin)

        central.setLayout(layout)
        self.setCentralWidget(central)

    def _show_child(self, window):
        self.child = window
        window.show()

    def open_service_window(self):
        self._show_child(ServiceWindow(self.user_id, self.role == "admin"))

    def open_order_window(self):
        self._show_child(OrderWindow(self.user_id, self.editable, self.role))

    def open_clients_window(self):
        self._show_child(ClientsWindow(self.user_id, self.editable))

    def open_report_window(self):
        self._show_child(ReportWindow())

    def open_admin_window(self):
        self._show_child(AdminWindow(self.user_id))
