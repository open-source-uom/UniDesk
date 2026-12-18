"""@file academic_config_page.py
@brief Page for choosing the student's university and department."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QPushButton

from ...helpers.academic_config import load_academic_config, save_academic_config
from ...helpers.text_data import load
from ...styles.loader import load_qss
from ..widgets import qlabel, scroll_page


def _academic_combo(placeholder, items=()):
    """@brief Creates a styled combo box with nothing selected.
    @param placeholder Text shown while nothing is selected.
    @param items Entries to add to the list.
    @return The QComboBox.
    """
    combo = QComboBox()
    combo.setProperty("control", "academic")
    combo.setStyleSheet(load_qss("widgets/controls.qss"))
    combo.setPlaceholderText(placeholder)
    combo.addItems(list(items))
    combo.setCurrentIndex(-1)
    return combo

def _prefill_from_saved_config(university_combo, department_combo, universities):
    """@brief Selects the saved university and department in the combo boxes.

    Values we don't know are skipped, because UniBackpack may have entries we
    haven't mirrored yet.
    @param university_combo Combo box listing the universities.
    @param department_combo Combo box listing the departments of the chosen university.
    @param universities Dict of university name to its list of departments.
    """
    saved = load_academic_config()
    university = saved["universityName"]
    department = saved["departmentName"]
    if university in universities:
        university_combo.setCurrentText(university)
        if department in universities[university]:
            department_combo.setCurrentText(department)

def build_academic_config_page(on_back):
    """@brief Creates the academic profile page, pre-filled from the saved config.

    The department list follows the chosen university, and Save writes both to the shared config.
    @param on_back Callback run when Back is clicked.
    @return The page widget.
    """
    ui = load("ui_strings")
    universities = load("academic_institutions")["universities"]
    widget, cl = scroll_page(on_back, ui["academic_config_page_title"])

    intro = qlabel(ui["academic_config_intro"], role="body", wrap=True)
    cl.addWidget(intro)

    cl.addWidget(qlabel(ui["academic_university_label"], role="field-label"))
    university_combo = _academic_combo(
        ui["academic_university_placeholder"], universities.keys()
    )
    cl.addWidget(university_combo)

    cl.addWidget(qlabel(ui["academic_department_label"], role="field-label"))
    department_combo = _academic_combo(ui["academic_department_placeholder"])
    cl.addWidget(department_combo)

    status = qlabel("", role="muted", wrap=True)

    def set_status_error(error):
        status.setProperty("state", "error" if error else "")
        # Qt won't re-evaluate property selectors on a shown widget unless repolished.
        status.style().unpolish(status)
        status.style().polish(status)

    def refresh_departments():
        university = university_combo.currentText()
        department_combo.clear()
        if university in universities:
            department_combo.addItems(universities[university])
        department_combo.setCurrentIndex(-1)

    university_combo.currentIndexChanged.connect(lambda _: refresh_departments())

    _prefill_from_saved_config(university_combo, department_combo, universities)

    save_btn = QPushButton(ui["academic_save_button"])
    save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    save_btn.setProperty("button", "save")
    save_btn.setStyleSheet(load_qss("widgets/controls.qss"))

    def on_save():
        university = university_combo.currentText()
        department = department_combo.currentText()
        if not university or not department:
            status.setText(ui["academic_error_incomplete"])
            set_status_error(True)
            return
        save_academic_config(university, department)
        status.setText(
            ui["academic_saved_template"].format(
                university=university, department=department
            )
        )
        set_status_error(False)

    save_btn.clicked.connect(lambda _: on_save())

    cl.addSpacing(6)
    cl.addWidget(save_btn)
    cl.addWidget(status)
    cl.addStretch()
    return widget
