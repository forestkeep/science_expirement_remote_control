"""Демо-сессии: 2 прибора × 3 канала × уникальная математическая функция × 10 000 точек.

* live-демо:    каждую секунду добавляет по 100 точек на канал (100 тиков).
* статик-демо:  все 10 000 точек загружаются сразу и остаются в проекте.
"""
import logging

import numpy as np
from PyQt5.QtCore import QObject, QTimer, pyqtSignal

logger = logging.getLogger(__name__)


class DemoDataGenerator:
    NUM_POINTS = 10000
    TICK_SIZE = 100
    DEVICES = ("Демо A", "Демо B", "Демо С")
    CHANNELS = ("Канал 1", "Канал 2", "Канал 3")
    NOISE_RELATIVE = 0.025
    NOISE_SEED = 20240513
    CORR_TARGETS = (0.25, 0.6, 0.9)
    
    SERIES = {
        DEVICES[0]: {
            CHANNELS[0]: ("sin", lambda t: np.sin(2.0 * np.pi * t / 10.0)),
            CHANNELS[1]: ("cos", lambda t: 0.5 * np.cos(2.0 * np.pi * t / 5.0)),
            CHANNELS[2]: ("saw", lambda t: ((t / 10.0) % 1.0) - 0.5),
        },
        DEVICES[1]: {
            CHANNELS[0]: ("damped_sin", lambda t: np.exp(-0.05 * t) * np.sin(2.0 * np.pi * t / 4.0)),
            CHANNELS[1]: ("parabola", lambda t: 0.001 * (t - 50.0) ** 2),
            CHANNELS[2]: ("gaussian", lambda t: np.exp(-((t - 50.0) ** 2) / 200.0)),
        },
    }

    @staticmethod
    def _standardize(values):
        arr = np.asarray(values, dtype=float)
        arr = arr - np.mean(arr)
        std = float(np.std(arr))
        if std <= 0:
            std = 1.0
        return arr / std

    @staticmethod
    def _lennard_jones(t, epsilon=1.0, sigma=1.0):
        r = t / sigma
        r = np.where(r < 0.1, 0.1, r)
        return 4 * epsilon * ((1.0 / r) ** 12 - (1.0 / r) ** 6)

    @staticmethod
    def _sigmoid(t, k=0.5, t0=50.0):
        return 1.0 / (1.0 + np.exp(-k * (t - t0)))

    @staticmethod
    def _exponential_decay(t, tau=20.0):
        return np.exp(-t / tau)

    @staticmethod
    def _brachistochrone(t, a=1.0):
        theta = np.linspace(0, np.pi, len(t))
        x = a * (theta - np.sin(theta))
        y = a * (1 - np.cos(theta))
        return y

    @classmethod
    def generate(cls):
        t = np.linspace(0.0, 100.0, cls.NUM_POINTS)
        rng = np.random.default_rng(cls.NOISE_SEED)
        series = {}
        
        for device, channels in cls.SERIES.items():
            series[device] = {}
            for channel, (param, func) in channels.items():
                y_clean = np.asarray(func(t), dtype=float)
                ptp = float(np.ptp(y_clean))
                if ptp <= 0:
                    ptp = 1.0
                sigma = cls.NOISE_RELATIVE * ptp
                noise = rng.normal(0.0, sigma, size=y_clean.shape)
                series[device][channel] = (param, y_clean + noise)
        
        return t, series

    @classmethod
    def make_batch(cls, t_slice, series_slice):
        batch = {}
        for device, channels in series_slice.items():
            batch[device] = {}
            for channel, (param, y) in channels.items():
                batch[device][channel] = {
                    param: [list(y), list(t_slice)],
                }
        return batch

def auto_select_all_channels(session_controller,session_id):
	session=session_controller.graph_sessions.get(session_id)
	if session is None or not hasattr(session,"select_controller"):
		return
	try:
		all_params=session.data_manager.get_name_params()
		x_name=next((c for c in ("time","numbers")if c in all_params),None)
		if x_name is None:
			return
		y_params=[p for p in all_params if p not in ("time","numbers")]
		if not y_params:
			return
		ctrl=session.select_controller
		if len(y_params)>1:
			ctrl.paramSelector.set_multiple_mode_y1(True)
		ctrl.set_selections(x_param=x_name,y_first_params=y_params,y_second_params=[],is_signal=True,)
	except Exception:
		logger.exception("auto_select_all_channels failed")


class LiveDemoController(QObject):
	"""Ведущий live-сессии: 100 точек/сек, 100 тиков, потом stop."""

	finished = pyqtSignal()

	def __init__(self, session_controller, session_name="Демо (live)"):
		super().__init__()
		self._ctrl = session_controller
		self._name = session_name
		self._timer = QTimer(self)
		self._timer.timeout.connect(self._tick)
		self._cursor = 0
		self._session_id = None
		self._t = None
		self._series = None
		self._auto_select_done = False

	def start(self):
		self._t, self._series = DemoDataGenerator.generate()
		self._cursor = 0
		self._auto_select_done = False
		self._session_id = self._ctrl.start_new_session(
			session_name=self._name,
			use_timestamps=True,
			is_experiment_running=True,
		)
		if not self._session_id:
			logger.error("Live demo: failed to start session")
			return False
		self._timer.start(1000)
		return True

	def stop(self):
		self._timer.stop()
		if self._session_id is not None:
			try:
				self._ctrl.stop_session_running(self._session_id)
			except Exception:
				logger.exception("Live demo: stop failed")
			self._session_id = None

	def _tick(self):
		if self._session_id is None:
			self._timer.stop()
			return
		start=self._cursor
		end=min(start+DemoDataGenerator.TICK_SIZE,DemoDataGenerator.NUM_POINTS)
		if end<=start:
			self._finish()
			return
		t_slice=self._t[start:end]
		series_slice={d:{c:(param,y[start:end]) for c,(param,y) in chans.items()} for d,chans in self._series.items()}
		batch=DemoDataGenerator.make_batch(t_slice,series_slice)
		try:
			self._ctrl.update_session_data(self._session_id,batch)
		except Exception:
			logger.exception("Live demo: update_session_data failed")
			self._finish()
			return
		if not self._auto_select_done:
			self._auto_select_done=True
			QTimer.singleShot(0,lambda:auto_select_all_channels(self._ctrl,self._session_id),)
		self._cursor=end
		if self._cursor>=DemoDataGenerator.NUM_POINTS:
			self._finish()

	def _finish(self):
		self._timer.stop()
		if self._session_id is not None:
			try:
				self._ctrl.stop_session_running(self._session_id)
			except Exception:
				logger.exception("Live demo: stop_session_running failed")
			self._session_id = None
		self.finished.emit()


class StaticDemoLoader:
	"""Загружает полный набор 10 000 точек в остановленную (review) сессию."""

	def __init__(self, session_controller, session_name="Демо (статика)"):
		self._ctrl = session_controller
		self._name = session_name

	def load(self):
		t,series=DemoDataGenerator.generate()
		batch=DemoDataGenerator.make_batch(t,series)
		session_id=self._ctrl.start_new_session(session_name=self._name,use_timestamps=True,is_experiment_running=False,)
		if not session_id:
			logger.error("Static demo: failed to start session")
			return None
		try:
			self._ctrl.update_session_data(session_id,batch)
		except Exception:
			logger.exception("Static demo: update_session_data failed")
			return None
		QTimer.singleShot(0,lambda:auto_select_all_channels(self._ctrl,session_id),)
		return session_id