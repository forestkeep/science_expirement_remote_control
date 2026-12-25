import logging

from PyQt5 import QtCore

from Devices.interfase.base_set_window import base_settings_window

logger = logging.getLogger(__name__)


class magnitopolarimeterTMEWindow(base_settings_window):
    def __init__(self) -> None:
        super().__init__()

    def setupUi(self):
        self.remove_act()

        self.resize(450, 350)
        self.retranslateUi(self)

    def retranslateUi(self, window):
        _translate = QtCore.QCoreApplication.translate
        window.setWindowTitle(
            _translate("MagnitopolarimeterTME", "Настройка прибора Magnitopolarimeter_TME")
        )
        self.sourse_meas_enter.setToolTip(
            _translate(
                "MagnitopolarimeterTME",
                "Время опроса прибора в секундах (не менее 1 с) при триггере по таймеру",
            )
        )


if __name__ == "__main__":
    import sys

    import qdarktheme
    from PyQt5 import QtWidgets

    app = QtWidgets.QApplication(sys.argv)
    qdarktheme.setup_theme(corner_shape="sharp")
    a = magnitopolarimeterTMEWindow()
    a.setupUi()
    a.show()
    sys.exit(app.exec_())