import copy
import logging
import re
import time

from PyQt5.QtWidgets import QApplication

from Devices.base.Classes import (
    base_ch,
    base_device,
    ch_response_to_step,
    not_ready_style_border,
    which_part_in_ch,
)
from Devices.interfase.magnitopolarimeter_tme_window import magnitopolarimeterTMEWindow

logger = logging.getLogger(__name__)


class chMeasMagnitopolarimeterTME(base_ch):
    def __init__(self, number, device_class_name, message_broker) -> None:
        super().__init__(
            number,
            ch_type="meas",
            device_class_name=device_class_name,
            message_broker=message_broker,
        )
        self.base_duration_step = 10
        self.dict_buf_parameters["timeout_connect"] = 1000
        self.dict_settable_parameters = copy.deepcopy(self.dict_buf_parameters)


class magnitopolarimeterTME(base_device):
    POLL_TIMEOUT_MS = 1000
    MIN_POLL_TIME_S = 1.0

    def __init__(self, name, installation_class) -> None:
        super().__init__(name, "serial", installation_class)
        self.part_ch = which_part_in_ch.only_meas
        self.__num_parse_args = None

        self.ch1_meas = chMeasMagnitopolarimeterTME(1, self.name, self.message_broker)
        self.channels = self.create_channel_array()
        self.setting_window = magnitopolarimeterTMEWindow()
        self.base_settings_window()

        self.setting_window.num_act_label.setParent(None)
        self.setting_window.num_act_enter.setParent(None)

    @base_device.base_show_window
    def show_setting_window(self, number_of_channel):
        self.switch_channel(number=number_of_channel)
        self.key_to_signal_func = True

        self._action_when_select_trigger()
        self._is_correct_parameters()
        self.setting_window.show()

    @base_device.base_is_correct_parameters
    def _check_base_parameters(self) -> bool:
        return True

    def _is_correct_parameters(self) -> bool:
        base_ok = self._check_base_parameters()
        poll_time_ok = True

        if self.key_to_signal_func:
            if (
                self.setting_window.triger_meas_enter.currentText()
                == QApplication.translate("Device", "Таймер")
            ):
                try:
                    poll_time = float(self.setting_window.sourse_meas_enter.currentText())
                    if poll_time < self.MIN_POLL_TIME_S:
                        poll_time_ok = False
                except Exception:
                    poll_time_ok = False

                if not poll_time_ok:
                    self.setting_window.sourse_meas_enter.setStyleSheet(not_ready_style_border)

        return base_ok and poll_time_ok

    def check_connect(self) -> bool:
        response = "not defined check connect"
        return response

    @base_device.base_add_parameters_from_window
    def add_parameters_from_window(self):
        if self.key_to_signal_func:
            self.active_channel_meas.dict_buf_parameters["timeout_connect"] = self.POLL_TIMEOUT_MS

    def send_signal_ok(self):
        self.add_parameters_from_window()

        self.dict_settable_parameters = copy.deepcopy(self.dict_buf_parameters)
        self.active_channel_meas.dict_settable_parameters = copy.deepcopy(
            self.active_channel_meas.dict_buf_parameters
        )
        is_parameters_correct = True

        if self.dict_buf_parameters["COM"] == QApplication.translate("Device", "Нет подключенных портов"):
            is_parameters_correct = False
        self.timer_for_scan_com_port.stop()

        if is_parameters_correct:
            is_parameters_correct = self._is_correct_parameters()

        self.installation_class.message_from_device_settings(
            name_device=self.name,
            num_channel=self.active_channel_meas.number,
            status_parameters=is_parameters_correct,
            list_parameters_device=self.dict_settable_parameters,
            list_parameters_meas=self.active_channel_meas.dict_settable_parameters,
        )

    def action_before_experiment(self, number_of_channel) -> bool:
        self.__num_parse_args = None
        self.switch_channel(number_of_channel)
        return True

    def action_end_experiment(self, ch) -> bool:
        self.__num_parse_args = None
        self.switch_channel(ch_name=ch.get_name())
        return True

    def do_meas(self, ch):
        start_time = time.perf_counter()
        parameters = [self.name + " " + str(ch.get_name())]
        if ch.get_type() == "meas":
            is_correct = True
            timeout = self.POLL_TIMEOUT_MS

            answer = self.client.query("", timeout)
            if answer:
                val = ["raw=" + str(answer)]
                parameters.append(val)
                parameters.extend(
                    self._extract_parameters_from_answer(
                        answer, command_prefix=""
                    )
                )
            else:
                is_correct = False

            if is_correct:
                ans = ch_response_to_step.Step_done
            else:
                ans = ch_response_to_step.Step_fail

            if self.__num_parse_args is not None:
                if self.__num_parse_args != len(parameters):
                    logger.warning(
                        f"несоответствие количества параметров в ответе "
                        f"прибора {self.name} и количества параметров в предыдущем шаге "
                        f"{self.__num_parse_args=} != {len(parameters)=}"
                    )
                    ans = ch_response_to_step.Step_fail
                else:
                    self.__num_parse_args = len(parameters)

            return ans, parameters, time.perf_counter() - start_time

        return ch_response_to_step.Incorrect_ch, parameters, time.perf_counter() - start_time

    @staticmethod
    def _extract_parameters_from_answer(answer, command_prefix=""):
        number_pattern = r'-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?'
        pattern = re.compile(
            r'(?:(?P<name>[A-Za-z_][A-Za-z0-9_]*)'
            r'(?:\s*[:=\-]\s*|\s+))?'
            r'(?P<num>' + number_pattern + r')'
        )

        parameters = []
        unnamed_index = 0

        for m in pattern.finditer(str(answer)):
            num_str = m.group('num')
            name = m.group('name')

            try:
                nm = float(num_str)
            except Exception:
                logger.info(
                    f"не удалось преобразовать {num_str} в float "
                    f"при ответе magnitopolarimeter_tme"
                )
                nm = num_str

            if name:
                val = [f"{name}=" + str(nm)]
            else:
                val = [f"{command_prefix}{unnamed_index}=" + str(nm)]
                unnamed_index += 1

            parameters.append(val)

        return parameters

    def set_test_mode(self):
        self.is_test = True

    def reset_test_mode(self):
        self.is_test = False