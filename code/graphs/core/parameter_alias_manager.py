import re
from typing import Dict, List, Tuple
from PyQt5.QtCore import pyqtSignal, QObject, Qt
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, 
                            QTableWidgetItem, QPushButton, QHeaderView, QMessageBox,
                            QLineEdit, QStyledItemDelegate)
import logging

logger = logging.getLogger(__name__)

class ParameterAliasManager(QObject):
    """Менеджер псевдонимов параметров"""
    aliases_updated = pyqtSignal(str, str, str)
    
    def __init__(self):
        super().__init__()
        self._original_to_alias: Dict[str, str] = {}
        self._alias_to_original: Dict[str, str] = {}
        self._validation_pattern = re.compile(r'^[A-Za-z0-9А-Яа-я ]+$')

    def add_param(self, original_name: str):
        if original_name in self._original_to_alias:
            return
        self._original_to_alias[original_name] = original_name
        self._alias_to_original[original_name] = original_name

    def get_original_name(self, alias_or_original: str) -> str:
        """Возвращает оригинальное имя по псевдониму или оригинальному имени"""
        return self._alias_to_original.get(alias_or_original, alias_or_original)

    def get_original_names(self) -> List[str]:
        """Возвращает список оригинальных имен"""
        return list(self._original_to_alias.keys())
    
    def has_alias(self, original_name: str) -> bool:
        """Проверяет есть ли псевдоним у параметра"""
        return original_name in self._original_to_alias
    
    def set_alias(self, original_name: str, alias: str) -> Tuple[bool, str]:
        if not self._is_valid_alias(alias):
            return False, "Имя может содержать только буквы, цифры и пробелы"
        
        if alias in self._alias_to_original and self._alias_to_original[alias] != original_name:
            return False, "Это имя уже используется для другого параметра"
        
        if original_name in self._original_to_alias:
            old_alias = self._original_to_alias[original_name]
            if old_alias != alias:
                del self._alias_to_original[old_alias]
        else:
            old_alias = original_name
        
        self._original_to_alias[original_name] = alias
        self._alias_to_original[alias] = original_name
        self.aliases_updated.emit(original_name, old_alias, alias)
        return True, "Успешно"
    
    def remove_alias(self, original_name: str):
        """Удаляет псевдоним, возвращая оригинальное имя"""
        if original_name in self._original_to_alias:
            alias = self._original_to_alias[original_name]
            del self._original_to_alias[original_name]
            del self._alias_to_original[alias]
            self.aliases_updated.emit(original_name, alias, original_name)

    def reset_all_aliases(self):
        """Сбрасывает все псевдонимы к оригинальным именам"""
        originals = list(self._original_to_alias.keys())
        for orig in originals:
            self.remove_alias(orig)
    
    def get_alias(self, original_name: str) -> str:
        return self._original_to_alias.get(original_name, original_name)
    
    def get_all_aliases(self) -> Dict[str, str]:
        return self._original_to_alias.copy()
    
    def _is_valid_alias(self, alias: str) -> bool:
        return not alias or (bool(self._validation_pattern.fullmatch(alias)) and any(c not in ' ' for c in alias))


class AliasDelegate(QStyledItemDelegate):
    """Делегат для валидации ввода псевдонимов"""
    def __init__(self, alias_manager: ParameterAliasManager, parent=None):
        super().__init__(parent)
        self.dialog = parent
        self.alias_manager = alias_manager
    
    def createEditor(self, parent, option, index):
        editor = QLineEdit(parent)
        editor.textChanged.connect(lambda text: self.validate_text(editor, text, index.row()))
        return editor
    
    def validate_text(self, editor, text, row):
        is_valid = self.alias_manager._is_valid_alias(text)
        if is_valid:
            if not self.is_alias_unique(text, row):
                editor.setStyleSheet("border: 2px solid orange;")
                editor.setToolTip("Предупреждение: такое имя уже используется другим параметром")
            else:
                editor.setStyleSheet("border: 2px solid green;")
                editor.setToolTip("")
        else:
            editor.setStyleSheet("border: 2px solid red;")
            editor.setToolTip("Ошибка: недопустимое имя")
    
    def is_alias_unique(self, alias: str, current_row: int) -> bool:
        return self.dialog.check_available_name(alias, exclude_row=current_row)


class ParameterAliasDialog(QDialog):
    """Диалоговое окно для управления псевдонимами параметров"""
    def __init__(self, alias_manager: ParameterAliasManager, parent=None):
        super().__init__(parent)
        self.alias_manager = alias_manager
        self.available_parameters = {}
        for key, data in alias_manager.get_all_aliases().items():
            self.available_parameters[key] = data if key != data else ""
        self.setup_ui()
        self.load_parameters()
        
    def setup_ui(self):
        self.setWindowTitle("Управление псевдонимами параметров")
        self.setModal(True)
        self.resize(700, 400)
        
        layout = QVBoxLayout()
        
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Оригинальное имя", "Псевдоним", "Действие"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        
        self.table.setItemDelegateForColumn(1, AliasDelegate(self.alias_manager, self))
        layout.addWidget(self.table)
        
        button_layout = QHBoxLayout()
        
        self.reset_all_btn = QPushButton("Сбросить все")
        self.reset_all_btn.clicked.connect(self.reset_all)
        self.reset_all_btn.setStyleSheet("color: red;")
        
        self.save_button = QPushButton("Сохранить")
        self.save_button.clicked.connect(self.save_all)
        
        self.cancel_button = QPushButton("Отмена")
        self.cancel_button.clicked.connect(self.reject)
        
        button_layout.addWidget(self.reset_all_btn)
        button_layout.addStretch()
        button_layout.addWidget(self.save_button)
        button_layout.addWidget(self.cancel_button)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def load_parameters(self):
        self.table.setRowCount(0)
        for param, alias in self.available_parameters.items():
            self.add_table_row(param, alias)
    
    def add_table_row(self, original_name: str, alias: str):
        row = self.table.rowCount()
        self.table.insertRow(row)
        
        orig_item = QTableWidgetItem(original_name)
        orig_item.setFlags(orig_item.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, 0, orig_item)
        
        alias_item = QTableWidgetItem(alias)
        self.table.setItem(row, 1, alias_item)
        
        reset_btn = QPushButton("Сброс")
        reset_btn.clicked.connect(lambda checked, r=row: self.reset_row(r))
        self.table.setCellWidget(row, 2, reset_btn)

    def check_available_name(self, name: str, exclude_row: int = -1) -> bool:
        if not name:
            return True
        count = 0
        for r in range(self.table.rowCount()):
            if r == exclude_row:
                continue
            alias_item = self.table.item(r, 1)
            if alias_item and alias_item.text().strip() == name:
                count += 1
        return count == 0
    
    def reset_row(self, row: int):
        orig_item = self.table.item(row, 0)
        alias_item = self.table.item(row, 1)
        if orig_item and alias_item:
            alias_item.setText(orig_item.text().strip())
            # Триггерим валидацию вручную для обновления цвета рамки
            editor = self.table.itemDelegateForColumn(1).createEditor(self.table, None, self.table.model().index(row, 1))
            self.table.itemDelegateForColumn(1).validate_text(editor, orig_item.text().strip(), row)
            editor.deleteLater()

    def reset_all(self):
        for row in range(self.table.rowCount()):
            self.reset_row(row)
    
    def save_all(self):
        changes = []
        for row in range(self.table.rowCount()):
            orig_item = self.table.item(row, 0)
            alias_item = self.table.item(row, 1)
            if not orig_item or not alias_item:
                continue
            
            orig = orig_item.text().strip()
            new_alias = alias_item.text().strip()
            
            if new_alias and not self.alias_manager._is_valid_alias(new_alias):
                QMessageBox.warning(self, "Ошибка", f"Недопустимый псевдоним в строке {row + 1}: '{new_alias}'")
                return
            changes.append((orig, new_alias))

        # Проверка на дубликаты в предлагаемых изменениях
        non_empty_aliases = [alias for _, alias in changes if alias]
        if len(non_empty_aliases) != len(set(non_empty_aliases)):
            QMessageBox.warning(self, "Ошибка", "Обнаружены дублирующиеся псевдонимы. Убедитесь, что все имена уникальны.")
            return

        # Двухфазное применение: сначала снимаем все изменяемые алиасы (это решает проблему swap)
        for orig, new_alias in changes:
            current_alias = self.alias_manager.get_alias(orig)
            if current_alias != new_alias:
                self.alias_manager.remove_alias(orig)

        # Затем устанавливаем новые
        for orig, new_alias in changes:
            if new_alias:
                success, msg = self.alias_manager.set_alias(orig, new_alias)
                if not success:
                    QMessageBox.warning(self, "Ошибка", f"Не удалось сохранить '{orig}': {msg}")
                    return
                    
        self.accept()