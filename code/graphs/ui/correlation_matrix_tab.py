import numpy as np
import pyqtgraph as pg
from scipy import stats
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QLineEdit, QPushButton, QComboBox, QDoubleSpinBox, QLabel, QGroupBox,
    QFormLayout, QToolTip, QAbstractItemView, QCheckBox, QStackedWidget
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCursor, QFont


class CorrelationMatrixTab:
    def __init__(self, session):
        self.session = session
        self.selected_arrays = []
        self.r_matrix = None
        self.p_matrix = None
        self.n_points = 0
        self.aligned_data = {}
        self.common_time = None
        self._last_selected_x = None
        self._last_selected_y = None

        self.selector_panel = QWidget()
        self.plot_panel = QWidget()
        self.inspector_panel = QWidget()

        self._build_selector_panel()
        self._build_plot_panel()
        self._build_inspector_panel()

    # -------------------- helpers --------------------
    @staticmethod
    def _letter_label(index: int) -> str:
        index = int(index)
        if index < 0:
            return "?"
        letters = ""
        i = index
        while True:
            letters = chr(65 + i % 26) + letters
            i = i // 26 - 1
            if i < 0:
                break
        return letters

    def _label_for(self, original_name: str) -> str:
        if original_name in self.selected_arrays:
            return self._letter_label(self.selected_arrays.index(original_name))
        return "?"

    # -------------------- LEFT: selector --------------------
    def _build_selector_panel(self):
        layout = QVBoxLayout(self.selector_panel)
        layout.setContentsMargins(0, 0, 0, 0)

        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Фильтр массивов...")
        self.filter_edit.textChanged.connect(self._apply_filter)
        layout.addWidget(self.filter_edit)

        btn_layout = QHBoxLayout()
        self.btn_select_all = QPushButton("Выбрать все")
        self.btn_select_all.clicked.connect(self._select_all)
        self.btn_deselect_all = QPushButton("Снять выделение")
        self.btn_deselect_all.clicked.connect(self._deselect_all)
        self.btn_from_graph = QPushButton("Как на графике Y")
        self.btn_from_graph.setToolTip("Отметить только те Y-массивы, которые видны на графике")
        self.btn_from_graph.clicked.connect(self._select_from_graph)
        btn_layout.addWidget(self.btn_select_all)
        btn_layout.addWidget(self.btn_deselect_all)
        btn_layout.addWidget(self.btn_from_graph)
        layout.addLayout(btn_layout)

        hint = QLabel("Буквы A, B, C… — порядок строк и столбцов матрицы")
        hint.setStyleSheet("color: #888; font-size: 11px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.array_list = QListWidget()
        self.array_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.array_list.model().rowsMoved.connect(self._on_list_reordered)
        self.array_list.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.array_list)

    def populate_list(self):
        self.array_list.blockSignals(True)
        try:
            self.array_list.clear()
            dm = getattr(self.session, 'data_manager', None)
            if dm is None:
                return
            try:
                params = dm.get_all_parameters_with_aliases()
            except (AttributeError, KeyError):
                params = {'main': [], 'osc': []}
            all_params = (params.get('main') or []) + (params.get('osc') or [])
            seen = set()
            for alias in all_params:
                if not alias or alias in seen:
                    continue
                seen.add(alias)
                original = dm.alias_manager.get_original_name(alias)
                item = QListWidgetItem(alias)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Unchecked)
                item.setData(Qt.UserRole, original)
                item.setData(Qt.UserRole + 1, alias)
                item.setToolTip(alias)
                self.array_list.addItem(item)
        finally:
            self.array_list.blockSignals(False)
        self._refresh_list_letters()

    def _refresh_list_letters(self):
        self.array_list.blockSignals(True)
        try:
            letter_index = 0
            for i in range(self.array_list.count()):
                item = self.array_list.item(i)
                alias = item.data(Qt.UserRole + 1) or ""
                if item.checkState() == Qt.Checked:
                    letter = self._letter_label(letter_index)
                    letter_index += 1
                    item.setText(f"{letter} — {alias}")
                    item.setToolTip(f"{letter}: {alias}")
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)
                else:
                    item.setText(alias)
                    item.setToolTip(alias)
                    f = item.font()
                    f.setBold(False)
                    item.setFont(f)
        finally:
            self.array_list.blockSignals(False)

    def _apply_filter(self, text):
        text = (text or "").lower()
        for i in range(self.array_list.count()):
            item = self.array_list.item(i)
            alias = (item.data(Qt.UserRole + 1) or "").lower()
            item.setHidden(text not in alias)

    def _select_all(self):
        for i in range(self.array_list.count()):
            item = self.array_list.item(i)
            if not item.isHidden():
                item.setCheckState(Qt.Checked)

    def _deselect_all(self):
        for i in range(self.array_list.count()):
            self.array_list.item(i).setCheckState(Qt.Unchecked)

    def _select_from_graph(self):
        self._deselect_all()
        selector = getattr(self.session, 'select_controller', None)
        if selector is None:
            return
        selected = set((selector.curent_y_first_parameters or []) + (selector.curent_y_second_parameters or []))
        for i in range(self.array_list.count()):
            item = self.array_list.item(i)
            if item.data(Qt.UserRole + 1) in selected or item.data(Qt.UserRole) in selected:
                item.setCheckState(Qt.Checked)

    def _on_item_changed(self, item):
        self._update_selected_arrays()
        self._refresh_list_letters()
        self._calculate_matrix()

    def _on_list_reordered(self):
        self._update_selected_arrays()
        self._refresh_list_letters()
        self._calculate_matrix()

    def _update_selected_arrays(self):
        self.selected_arrays = []
        for i in range(self.array_list.count()):
            item = self.array_list.item(i)
            if item.checkState() == Qt.Checked:
                self.selected_arrays.append(item.data(Qt.UserRole))

    def _highlight_pair(self, name_x, name_y):
        pair = {name_x, name_y}
        for i in range(self.array_list.count()):
            item = self.array_list.item(i)
            item.setSelected(item.data(Qt.UserRole) in pair)

    # -------------------- CENTER: matrix plot --------------------
    def _build_plot_panel(self):
        layout = QVBoxLayout(self.plot_panel)
        layout.setContentsMargins(0, 0, 0, 0)

        self.center_stack = QStackedWidget()
        layout.addWidget(self.center_stack)

        self.placeholder = QWidget()
        ph_layout = QVBoxLayout(self.placeholder)
        ph_layout.setAlignment(Qt.AlignCenter)
        ph_label = QLabel("Выберите минимум 2 массива слева\nдля построения корреляционной матрицы")
        ph_label.setAlignment(Qt.AlignCenter)
        ph_label.setStyleSheet("color: #888; font-size: 14px;")
        ph_label.setWordWrap(True)
        ph_layout.addWidget(ph_label)

        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setAspectLocked(True)
        self.plot_widget.showAxis('left')
        self.plot_widget.showAxis('bottom')
        self.plot_widget.plotItem.hideButtons()
        self.plot_widget.setMouseEnabled(x=False, y=False)
        self.plot_widget.setMenuEnabled(False)

        tick_font = QFont("Arial", 10)
        tick_font.setBold(True)
        for axis_name in ('left', 'bottom'):
            axis = self.plot_widget.getAxis(axis_name)
            axis.setTickFont(tick_font)
            axis.setStyle(showValues=True, autoExpandTextSpace=True)
            axis.setLabel("")
            axis.setGrid(False)

        self.image_item = pg.ImageItem()
        self.plot_widget.addItem(self.image_item)

        self.colorbar = pg.ColorBarItem(values=(-1.0, 1.0))
        self.colorbar.setImageItem(self.image_item)
        cmap = self._get_cmap('RdBu')
        if cmap is not None:
            self.colorbar.setColorMap(cmap)

        self.center_stack.addWidget(self.placeholder)
        self.center_stack.addWidget(self.plot_widget)
        self.center_stack.setCurrentWidget(self.placeholder)

        self.text_items = []
        self.highlight_rect = None

        self.plot_widget.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self.plot_widget.scene().sigMouseClicked.connect(self._on_mouse_clicked)

    def _cell_at(self, scene_pos):
        if self.r_matrix is None or self.r_matrix.ndim != 2:
            return None
        if self.center_stack.currentWidget() is not self.plot_widget:
            return None
        item_pos = self.image_item.mapFromScene(scene_pos)
        x, y = int(np.floor(item_pos.x())), int(np.floor(item_pos.y()))
        n = len(self.selected_arrays)
        if 0 <= x < n and 0 <= y < n:
            return x, y
        return None

    def _on_mouse_moved(self, pos):
        cell = self._cell_at(pos)
        if cell is None:
            QToolTip.hideText()
            return
        x, y = cell
        name_x = self.selected_arrays[x]
        name_y = self.selected_arrays[y]
        r_val = self.r_matrix[y, x]
        text = (f"{self._letter_label(y)} ({name_y})\n"
                f"{self._letter_label(x)} ({name_x})\n"
                f"r = {r_val:.4f}")
        QToolTip.showText(QCursor.pos(), text)

    def _on_mouse_clicked(self, event):
        cell = self._cell_at(event.scenePos())
        if cell is not None:
            self._select_cell(*cell)

    # -------------------- RIGHT: inspector --------------------
    def _build_inspector_panel(self):
        layout = QVBoxLayout(self.inspector_panel)
        layout.setContentsMargins(0, 0, 0, 0)

        top_group = QGroupBox("Параметры расчета")
        top_layout = QFormLayout(top_group)

        self.range_combo = QComboBox()
        self.range_combo.addItems(["Весь диапазон", "По выделению (Полоса)"])
        self.range_combo.currentIndexChanged.connect(self._calculate_matrix)
        top_layout.addRow("Диапазон данных:", self.range_combo)

        self.method_combo = QComboBox()
        self.method_combo.addItems(["Пирсон (линейный)", "Спирмен (ранговый)"])
        self.method_combo.currentIndexChanged.connect(self._calculate_matrix)
        top_layout.addRow("Метод расчета:", self.method_combo)

        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setRange(0.00, 0.95)
        self.threshold_spin.setSingleStep(0.05)
        self.threshold_spin.setValue(0.00)
        self.threshold_spin.valueChanged.connect(self._update_matrix_view)
        top_layout.addRow("Мин. |r| порог:", self.threshold_spin)

        self.chk_values = QCheckBox("Значения в ячейках")
        self.chk_values.setChecked(True)
        self.chk_values.stateChanged.connect(self._update_matrix_view)
        top_layout.addRow(self.chk_values)

        self.chk_hide_upper = QCheckBox("Скрыть верхний треугольник")
        self.chk_hide_upper.stateChanged.connect(self._update_matrix_view)
        top_layout.addRow(self.chk_hide_upper)

        self.chk_significant = QCheckBox("Только значимые (p < 0.05)")
        self.chk_significant.stateChanged.connect(self._update_matrix_view)
        top_layout.addRow(self.chk_significant)

        self.cmap_combo = QComboBox()
        self.cmap_combo.addItems(["RdBu", "Coolwarm", "Viridis"])
        self.cmap_combo.currentTextChanged.connect(self._update_cmap)
        top_layout.addRow("Цветовая карта:", self.cmap_combo)

        layout.addWidget(top_group)

        bottom_group = QGroupBox("Инспектор ячейки")
        bottom_layout = QVBoxLayout(bottom_group)

        self.inspector_header = QLabel("— ↔ —")
        self.inspector_header.setStyleSheet("font-weight: bold; font-size: 14px;")
        bottom_layout.addWidget(self.inspector_header)

        self.inspector_names = QLabel("Кликните по ячейке матрицы")
        self.inspector_names.setWordWrap(True)
        self.inspector_names.setStyleSheet("color: #aaa; font-size: 11px;")
        bottom_layout.addWidget(self.inspector_names)

        self.inspector_metrics = QLabel("r = ...\np = ...\nN = ...")
        bottom_layout.addWidget(self.inspector_metrics)

        self.scatter_plot = pg.PlotWidget()
        self.scatter_plot.setMaximumHeight(180)
        bottom_layout.addWidget(self.scatter_plot)

        layout.addWidget(bottom_group)

    # -------------------- computation --------------------
    def _calculate_matrix(self):
        if len(self.selected_arrays) < 2:
            self.center_stack.setCurrentWidget(self.placeholder)
            self.r_matrix = None
            self.p_matrix = None
            return

        self.center_stack.setCurrentWidget(self.plot_widget)

        dm = self.session.data_manager
        arrays_data = []
        all_data = dm.get_all_data()
        for orig_name in self.selected_arrays:
            found = False
            for dtype in ('main', 'osc'):
                session_data = all_data.get(dtype)
                if session_data is not None and orig_name in session_data.data:
                    mtd = session_data.data[orig_name]
                    arrays_data.append({
                        'name': orig_name,
                        'time': np.asarray(mtd.num_or_time, dtype=float),
                        'value': np.asarray(mtd.par_val, dtype=float)
                    })
                    found = True
                    break
            if not found:
                arrays_data.append({'name': orig_name, 'time': np.array([]), 'value': np.array([])})

        self.common_time, aligned_values = self._clean_and_align(arrays_data)
        n_arr = len(self.selected_arrays)
        aligned_values = np.asarray(aligned_values, dtype=float)

        if aligned_values.ndim != 2 or aligned_values.shape[0] != n_arr:
            self.r_matrix = np.full((n_arr, n_arr), np.nan)
            self.p_matrix = np.ones((n_arr, n_arr))
            self.n_points = 0
            self.aligned_data = {name: np.array([]) for name in self.selected_arrays}
            self._update_matrix_view()
            return

        self.n_points = aligned_values.shape[1]
        self.aligned_data = {name: aligned_values[i] for i, name in enumerate(self.selected_arrays)}

        if self.n_points < 3:
            self.r_matrix = np.full((n_arr, n_arr), np.nan)
            self.p_matrix = np.ones((n_arr, n_arr))
        else:
            method = 'pearson' if self.method_combo.currentIndex() == 0 else 'spearman'
            if method == 'spearman':
                r_mat, p_mat = stats.spearmanr(aligned_values, axis=1)
                self.r_matrix = np.atleast_2d(np.asarray(r_mat, dtype=float))
                self.p_matrix = np.atleast_2d(np.asarray(p_mat, dtype=float))
            else:
                self.r_matrix = np.atleast_2d(np.asarray(np.corrcoef(aligned_values), dtype=float))
                self.p_matrix = np.ones((n_arr, n_arr))
                for i in range(n_arr):
                    for j in range(i + 1, n_arr):
                        try:
                            _, p = stats.pearsonr(aligned_values[i], aligned_values[j])
                        except (ValueError, TypeError):
                            p = np.nan
                        self.p_matrix[i, j] = p
                        self.p_matrix[j, i] = p

        if self.r_matrix.shape != (n_arr, n_arr):
            self.r_matrix = np.full((n_arr, n_arr), np.nan)
        if self.p_matrix.shape != (n_arr, n_arr):
            self.p_matrix = np.ones((n_arr, n_arr))

        self._update_matrix_view()

    def _clean_and_align(self, arrays_data):
        cleaned = []
        for arr in arrays_data:
            t = np.asarray(arr['time'], dtype=float).ravel()
            v = np.asarray(arr['value'], dtype=float).ravel()
            n = min(len(t), len(v))
            t, v = t[:n], v[:n]
            mask = np.isfinite(t) & np.isfinite(v)
            t, v = t[mask], v[mask]
            if len(t) > 1:
                order = np.argsort(t, kind='mergesort')
                t, v = t[order], v[order]
                unique_mask = np.concatenate(([True], np.diff(t) > 0))
                t, v = t[unique_mask], v[unique_mask]
            cleaned.append({'name': arr['name'], 'time': t, 'value': v})

        if not cleaned or any(len(c['time']) < 2 for c in cleaned):
            return np.array([]), np.array([])

        common_time = np.unique(np.concatenate([c['time'] for c in cleaned]))
        valid_mask = np.ones(len(common_time), dtype=bool)
        aligned_values = []

        for c in cleaned:
            interp_val = np.interp(common_time, c['time'], c['value'])
            mask = (common_time >= c['time'][0]) & (common_time <= c['time'][-1])
            valid_mask &= mask
            aligned_values.append(np.where(mask, interp_val, np.nan))

        aligned_values = [val[valid_mask] for val in aligned_values]
        common_time = common_time[valid_mask]
        if len(common_time) == 0:
            return np.array([]), np.array([])

        final_mask = ~np.any(np.isnan(aligned_values), axis=0)
        common_time = common_time[final_mask]
        aligned_values = [val[final_mask] for val in aligned_values]

        return common_time, np.array(aligned_values)

    def _update_matrix_view(self):
        if self.r_matrix is None or self.r_matrix.ndim != 2:
            return

        n = len(self.selected_arrays)
        if self.r_matrix.shape != (n, n):
            return

        display_matrix = self.r_matrix.copy()
        threshold = self.threshold_spin.value()
        only_sig = self.chk_significant.isChecked()
        hide_upper = self.chk_hide_upper.isChecked()

        for i in range(n):
            for j in range(n):
                if hide_upper and j > i:
                    display_matrix[i, j] = np.nan
                    continue
                if abs(display_matrix[i, j]) < threshold:
                    display_matrix[i, j] = np.nan
                if only_sig and not (self.p_matrix[i, j] < 0.05):
                    display_matrix[i, j] = np.nan

        self.image_item.setImage(display_matrix, autoLevels=False)
        self.image_item.setLevels((-1.0, 1.0))

        ticks = [(i + 0.5, self._letter_label(i)) for i in range(n)]
        self.plot_widget.getAxis('bottom').setTicks([ticks])
        self.plot_widget.getAxis('left').setTicks([ticks])
        self.plot_widget.setXRange(0, n, padding=0)
        self.plot_widget.setYRange(0, n, padding=0)

        self._update_text_items(n, display_matrix)

        if self._last_selected_x and self._last_selected_y:
            if self._last_selected_x in self.selected_arrays and self._last_selected_y in self.selected_arrays:
                self._select_cell(self.selected_arrays.index(self._last_selected_x),
                                  self.selected_arrays.index(self._last_selected_y))
            else:
                self._clear_highlight()

    def _update_text_items(self, n, display_matrix):
        for item in self.text_items:
            self.plot_widget.removeItem(item)
        self.text_items = []

        if not self.chk_values.isChecked():
            return

        font = QFont("Arial", 9)
        for i in range(n):
            for j in range(n):
                val = display_matrix[i, j]
                if np.isnan(val):
                    continue
                color = 'white' if abs(val) > 0.55 else 'black'
                text_item = pg.TextItem(text=f"{val:.2f}", color=color, anchor=(0.5, 0.5))
                text_item.setFont(font)
                text_item.setPos(j + 0.5, i + 0.5)
                text_item.setZValue(10)
                self.plot_widget.addItem(text_item, ignoreBounds=True)
                self.text_items.append(text_item)

    def _update_cmap(self):
        cmap = self._get_cmap(self.cmap_combo.currentText())
        if cmap is not None:
            self.colorbar.setColorMap(cmap)
        self._update_matrix_view()

    def _get_cmap(self, name):
        from PyQt5.QtGui import QColor
        try:
            cmap = pg.colormap.get(name)
            if cmap is not None:
                return cmap
        except (FileNotFoundError, OSError, ValueError, KeyError):
            pass
        if name == 'RdBu':
            positions = np.array([0.0, 0.5, 1.0])
            colors = [QColor('#2166ac').getRgb(), QColor('#f7f7f7').getRgb(), QColor('#b2182b').getRgb()]
            return pg.ColorMap(positions, colors)
        if name == 'Coolwarm':
            positions = np.array([0.0, 0.5, 1.0])
            colors = [QColor('#3c4ec6').getRgb(), QColor('#eeeeee').getRgb(), QColor('#b40426').getRgb()]
            return pg.ColorMap(positions, colors)
        if name == 'Viridis':
            positions = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
            colors = [
                QColor('#440154').getRgb(), QColor('#3b528b').getRgb(), QColor('#21918c').getRgb(),
                QColor('#5ec962').getRgb(), QColor('#fde725').getRgb(),
            ]
            return pg.ColorMap(positions, colors)
        return None

    def _clear_highlight(self):
        if self.highlight_rect is not None:
            self.plot_widget.removeItem(self.highlight_rect)
            self.highlight_rect = None
        self._last_selected_x = None
        self._last_selected_y = None

    def _select_cell(self, x, y):
        self._last_selected_x = self.selected_arrays[x]
        self._last_selected_y = self.selected_arrays[y]

        if self.highlight_rect is not None:
            self.plot_widget.removeItem(self.highlight_rect)
        self.highlight_rect = pg.RectROI([x, y], [1, 1], pen=pg.mkPen('yellow', width=2), movable=False)
        self.highlight_rect.setZValue(20)
        self.plot_widget.addItem(self.highlight_rect)

        self._update_inspector(x, y)
        self._highlight_pair(self._last_selected_x, self._last_selected_y)

    def _update_inspector(self, x, y):
        name_x = self.selected_arrays[x]
        name_y = self.selected_arrays[y]
        letter_x = self._letter_label(x)
        letter_y = self._letter_label(y)

        self.inspector_header.setText(f"{letter_y} ↔ {letter_x}")
        self.inspector_names.setText(f"{letter_y} (строка): {name_y}\n{letter_x} (столбец): {name_x}")

        r_val = self.r_matrix[y, x]
        p_val = self.p_matrix[y, x]
        self.inspector_metrics.setText(f"r = {r_val:.4f}\np = {p_val:.4e}\nN = {self.n_points}")

        self.scatter_plot.clear()
        self.scatter_plot.setLabel('bottom', f"{letter_x} — {name_x}")
        self.scatter_plot.setLabel('left', f"{letter_y} — {name_y}")

        if self.n_points < 3 or np.isnan(r_val):
            return

        x_data = self.aligned_data.get(name_x, np.array([]))
        y_data = self.aligned_data.get(name_y, np.array([]))
        if len(x_data) == 0 or len(x_data) != len(y_data):
            return

        self.scatter_plot.plot(x_data, y_data, pen=None, symbol='o', symbolSize=4,
                               symbolBrush='#5b9bd5', symbolPen=None)
        if np.ptp(x_data) <= 0:
            return
        k, b = np.polyfit(x_data, y_data, 1)
        line_x = np.array([np.min(x_data), np.max(x_data)])
        self.scatter_plot.plot(line_x, np.polyval([k, b], line_x), pen=pg.mkPen('#ff4444', width=2))
        self.inspector_metrics.setText(
            f"r = {r_val:.4f}\np = {p_val:.4e}\nN = {self.n_points}\n"
            f"{letter_y} = {k:.4g}·{letter_x} + {b:.4g}"
        )


    # -------------------- activation hook --------------------
    def on_tab_activated(self):
        self.populate_list()
        self._update_selected_arrays()
        self._refresh_list_letters()
        self._calculate_matrix()