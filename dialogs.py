from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QGridLayout, QPushButton, QMessageBox


class BlankLetterDialog(QDialog):
    """Окно выбора буквы для пустышки (*)."""
    ALPHABET = list("АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Выберите букву")
        self.setModal(True)
        self.selected_letter = None
        self.setStyleSheet("background-color: #143638;")

        grid = QGridLayout(self)
        grid.setSpacing(4)
        grid.setContentsMargins(10, 10, 10, 10)

        for idx, ch in enumerate(self.ALPHABET):
            btn = QPushButton(ch)
            btn.setFixedSize(38, 38)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #d49552;
                    color: #140c05;
                    font: bold 16px Arial;
                    border: 1.5px solid #3d220a;
                    border-radius: 4px;
                }
                QPushButton:hover { background-color: #eab06e; }
            """)
            btn.clicked.connect(lambda _, c=ch: self._pick(c))
            grid.addWidget(btn, idx // 8, idx % 8)

    def _pick(self, ch: str):
        self.selected_letter = ch
        self.accept()


def show_message(parent, title: str, text: str, icon=QMessageBox.Warning):
    msg = QMessageBox(parent)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setIcon(icon)
    msg.addButton("ОК", QMessageBox.AcceptRole)
    msg.setStyleSheet("""
        QMessageBox { background-color: #143638; }
        QLabel { color: #ffffff; font: bold 14px Arial; background: transparent; }
        QPushButton {
            background-color: #f5ebd6; color: #140c05; font: bold 14px Arial;
            border: 2px solid #3d220a; border-radius: 5px;
            padding: 6px 24px; min-width: 70px;
        }
        QPushButton:hover { background-color: #ffffff; }
    """)
    msg.exec_()


def ask_confirm(parent, title: str, text: str) -> bool:
    msg = QMessageBox(parent)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setIcon(QMessageBox.Question)
    btn_yes = msg.addButton("Да", QMessageBox.YesRole)
    btn_no = msg.addButton("Нет", QMessageBox.NoRole)
    msg.setDefaultButton(btn_no)

    msg.setStyleSheet("""
        QMessageBox { background-color: #143638; }
        QLabel { color: #ffffff; font: bold 18px Arial; background: transparent; }
    """)
    btn_tpl = """
        QPushButton {{
            background-color: #f5ebd6; color: {c}; font: bold 14px Arial;
            border: 2px solid #3d220a; border-radius: 5px;
            padding: 6px 20px; min-width: 65px;
        }}
        QPushButton:hover {{ background-color: #ffffff; }}
        QPushButton:pressed {{ background-color: #e0d0b0; }}
    """
    btn_yes.setStyleSheet(btn_tpl.format(c="#c62828"))
    btn_no.setStyleSheet(btn_tpl.format(c="#2e7d32"))

    msg.exec_()
    return msg.clickedButton() == btn_yes
