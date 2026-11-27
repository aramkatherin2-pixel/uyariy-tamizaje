"""
Pantalla 2: Ruido ambiental (Paso 9).

Antes de la audiometría se mide el ruido de la sala con el micrófono de la
tableta durante 10 segundos. Se muestra un medidor en vivo, el Leq en dB(A) y un
semáforo (verde / ámbar / rojo). El resultado viaja con la evaluación y sale en
el informe PDF.

Abajo hay un ajuste del micrófono: si se tiene un sonómetro, se mide a la vez con
los dos equipos y se pone la lectura del sonómetro con botones - / +; la app corrige
su valor y lo guarda en microfono.json (propio de cada tableta o laptop).
"""
import os

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.metrics import dp
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from ..audio import ruido as R
from ..audio.microfono import EN_ANDROID, Microfono, pedir_permiso
from . import estilo as E
from .registro import BarraPasos

DURACION_S = 10
ESCALA_MIN, ESCALA_MAX = 20.0, 90.0
COLOR_ESTADO = {"verde": E.VERDE, "ambar": E.AMBAR, "rojo": E.ROJO, "sin_dato": E.GRIS}
TITULO_ESTADO = {"verde": "AMBIENTE ADECUADO", "ambar": "AMBIENTE ACEPTABLE CON CUIDADO",
                 "rojo": "DEMASIADO RUIDO", "sin_dato": "SIN MEDICIÓN"}


class Medidor(Widget):
    """Barra horizontal de 20 a 90 dB(A) con zonas verde / ámbar / roja y la aguja del nivel actual."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.nivel = None
        self.leq = None
        self.bind(pos=self._dibujar, size=self._dibujar)

    def poner(self, nivel, leq=None):
        self.nivel, self.leq = nivel, leq
        self._dibujar()

    def _x(self, db):
        db = max(ESCALA_MIN, min(ESCALA_MAX, db))
        return self.x + (db - ESCALA_MIN) / (ESCALA_MAX - ESCALA_MIN) * self.width

    def _dibujar(self, *_):
        self.canvas.clear()
        alto = self.height * 0.45
        y = self.y + self.height * 0.35
        with self.canvas:
            for a, b, c in ((ESCALA_MIN, R.LIMITE_VERDE, E.VERDE), (R.LIMITE_VERDE, R.LIMITE_AMBAR, E.AMBAR),
                            (R.LIMITE_AMBAR, ESCALA_MAX, E.ROJO)):
                Color(*c[:3], 0.35)
                Rectangle(pos=(self._x(a), y), size=(self._x(b) - self._x(a), alto))
            if self.nivel is not None:
                Color(*E.BLANCO)
                Rectangle(pos=(self.x, y + alto * 0.3), size=(self._x(self.nivel) - self.x, alto * 0.4))
            if self.leq is not None:
                Color(1, 1, 1, 1)
                Line(points=[self._x(self.leq), y - dp(6), self._x(self.leq), y + alto + dp(6)], width=dp(2))
            Color(*E.TEXTO_SUAVE)
            for db in range(int(ESCALA_MIN), int(ESCALA_MAX) + 1, 10):
                Line(points=[self._x(db), y - dp(4), self._x(db), y], width=1)
        # números de la escala (etiquetas simples)
        for hijo in list(self.children):
            self.remove_widget(hijo)
        for db in range(int(ESCALA_MIN), int(ESCALA_MAX) + 1, 10):
            lb = Label(text=str(db), font_size="12sp", color=E.TEXTO_SUAVE, size_hint=(None, None),
                       size=(dp(30), dp(16)), pos=(self._x(db) - dp(15), y - dp(24)))
            self.add_widget(lb)


class Semaforo(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.estado = None
        self.bind(pos=self._dibujar, size=self._dibujar)

    def poner(self, estado):
        self.estado = estado
        self._dibujar()

    def _dibujar(self, *_):
        self.canvas.clear()
        d = min(self.height / 3.3, self.width * 0.8)
        cx = self.center_x - d / 2
        with self.canvas:
            Color(0.10, 0.11, 0.12, 1)
            Rectangle(pos=(cx - d * 0.15, self.y), size=(d * 1.3, d * 3.3))
            for i, (nombre, c) in enumerate((("rojo", E.ROJO), ("ambar", E.AMBAR), ("verde", E.VERDE))):
                Color(*(c if self.estado == nombre else (c[0] * 0.25, c[1] * 0.25, c[2] * 0.25, 1)))
                Ellipse(pos=(cx, self.y + d * (2.2 - i * 1.05)), size=(d, d))


class PantallaAmbiente(Screen):
    def __init__(self, carpeta_datos, al_volver, al_continuar, **kw):
        super().__init__(**kw)
        self.ruta_ajuste = os.path.join(carpeta_datos, "microfono.json")
        self.al_volver = al_volver
        self.al_continuar = al_continuar          # función(resultado_dict o None)
        self.mic = None
        self.resultado = None
        self._reloj = None
        self.ajuste_abierto = False

        raiz = BoxLayout(orientation="vertical")
        E.fondo(raiz, E.FONDO)
        raiz.add_widget(BarraPasos("Ruido ambiental", 1))

        cuerpo = BoxLayout(padding=dp(18), spacing=dp(18))
        # ---- izquierda: número grande, medidor, mensaje
        izq = BoxLayout(orientation="vertical", spacing=dp(10))
        self.lbl_paciente = E.etiqueta("", "15sp", E.TEXTO_SUAVE, alto=dp(24))
        izq.add_widget(self.lbl_paciente)
        izq.add_widget(E.etiqueta("Coloque la tableta donde se sentará el paciente, pida silencio y presione "
                                  "MEDIR. La medición dura 10 segundos.", "15sp", E.BLANCO, alto=dp(46)))
        self.lbl_nivel = Label(text="--", font_size="86sp", bold=True, color=E.BLANCO, size_hint_y=0.42)
        izq.add_widget(self.lbl_nivel)
        self.lbl_detalle = Label(text="dB(A)", font_size="18sp", color=E.TEXTO_SUAVE, size_hint_y=None,
                                 height=dp(26))
        izq.add_widget(self.lbl_detalle)
        self.medidor = Medidor(size_hint_y=None, height=dp(70))
        izq.add_widget(self.medidor)
        self.lbl_estado = Label(text="", markup=True, font_size="20sp", bold=True, size_hint_y=None, height=dp(34))
        izq.add_widget(self.lbl_estado)
        self.lbl_mensaje = E.etiqueta("", "15sp", E.BLANCO, alto=dp(46))
        self.lbl_mensaje.halign = "center"
        izq.add_widget(self.lbl_mensaje)
        cuerpo.add_widget(izq)

        # ---- derecha: semáforo y ajuste
        der = BoxLayout(orientation="vertical", spacing=dp(10), size_hint_x=None, width=dp(300))
        caja = AnchorLayout(size_hint_y=0.62)
        self.semaforo = Semaforo(size_hint=(None, None), size=(dp(110), dp(250)))
        caja.add_widget(self.semaforo)
        der.add_widget(caja)
        self.lbl_mic = E.etiqueta("", "13sp", E.TEXTO_SUAVE, alto=dp(40))
        der.add_widget(self.lbl_mic)
        self.btn_ajuste = E.boton("Ajustar micrófono con sonómetro", E.GRIS_BTN, font_size="14sp",
                                  size_hint_y=None, height=dp(40))
        self.btn_ajuste.bind(on_release=lambda *_: self._mostrar_ajuste(not self.ajuste_abierto))
        der.add_widget(self.btn_ajuste)
        # el ajuste se agrega o se quita de la columna (si solo se oculta, sus botones invisibles tapan a los demás)
        self.der = der
        self.caja_ajuste = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None, height=dp(130))
        # lectura del sonómetro con botones - / + (sin teclado: en la tableta el campo de texto no respondía)
        self.lectura = 40.0
        self.lbl_lectura = Label(text="40.0 dB(A)", font_size="22sp", bold=True, color=E.BLANCO,
                                 size_hint_y=None, height=dp(34))
        botones = BoxLayout(spacing=dp(4), size_hint_y=None, height=dp(40))
        for paso in (-1, -0.1, 0.1, 1):
            b = E.boton(f"{paso:+g}", E.GRIS_BTN, font_size="15sp")
            b.bind(on_release=lambda _b, p=paso: self._cambiar_lectura(p))
            botones.add_widget(b)
        self.btn_aplicar = E.boton("Aplicar ajuste", E.AZUL, font_size="14sp", size_hint_y=None, height=dp(38))
        self.btn_aplicar.bind(on_release=self._aplicar_ajuste)
        self.caja_ajuste.add_widget(self.lbl_lectura)
        self.caja_ajuste.add_widget(botones)
        self.caja_ajuste.add_widget(self.btn_aplicar)
        cuerpo.add_widget(der)
        raiz.add_widget(cuerpo)

        # ---- acciones
        acciones = BoxLayout(size_hint_y=None, height=dp(64), padding=(dp(14), dp(8)), spacing=dp(10))
        b_volver = E.boton("<  Volver al registro", E.GRIS_BTN, size_hint_x=None, width=dp(210))
        b_volver.bind(on_release=lambda *_: self._volver())
        self.btn_medir = E.boton("MEDIR RUIDO (10 s)", E.AZUL, bold=True)
        self.btn_medir.bind(on_release=lambda *_: self.medir())
        self.btn_omitir = E.boton("Omitir medición", E.GRIS_BTN, size_hint_x=None, width=dp(170))
        self.btn_omitir.bind(on_release=lambda *_: self._continuar(omitir=True))
        self.btn_continuar = E.boton("Continuar a audiometría  >", E.VERDE, bold=True, size_hint_x=None,
                                     width=dp(270), disabled=True)
        self.btn_continuar.background_disabled_normal = ""
        self.btn_continuar.bind(on_release=lambda *_: self._continuar())
        for w in (b_volver, self.btn_medir, self.btn_omitir, self.btn_continuar):
            acciones.add_widget(w)
        raiz.add_widget(acciones)
        self.add_widget(raiz)
        self.preparar({})

    # ------------------------------------------------------------ flujo
    def preparar(self, paciente):
        """Se llama al llegar desde el registro: deja la pantalla lista para un paciente nuevo."""
        self._parar()
        self.resultado = None
        nombre = " ".join(x for x in (paciente.get("nombres"), paciente.get("ap_paterno"),
                                      paciente.get("ap_materno")) if x)
        self.lbl_paciente.text = f"Paciente: [b]{nombre}[/b]" if nombre else ""
        self.lbl_nivel.text = "--"
        self.lbl_detalle.text = "dB(A)"
        self.lbl_estado.text = ""
        self.lbl_mensaje.text = ""
        self.medidor.poner(None)
        self.semaforo.poner(None)
        self.btn_medir.text = "MEDIR RUIDO (10 s)"
        self.btn_continuar.disabled = True
        self.btn_continuar.background_color = E.GRIS_BTN
        self._mostrar_ajuste(False)
        self._texto_mic()

    def _texto_mic(self):
        corr, cal = R.cargar_ajuste(self.ruta_ajuste)
        self.lbl_mic.text = ("Micrófono [color=5fd38d]calibrado[/color]" if cal else
                             "Micrófono [color=ffc35a]sin calibrar[/color]: el valor es aproximado") + \
                            f"\n[size=11sp]corrección {corr:.1f} dB[/size]"

    def medir(self):
        if self.mic and self.mic.activo:
            self._parar()
            self._terminar()
            return
        # limpia el resultado anterior para que no parezca que sigue en pantalla
        self.resultado = None
        self.lbl_nivel.text = "--"
        self.lbl_detalle.text = "dB(A)"
        self.lbl_estado.text = ""
        self.medidor.poner(None)
        self.semaforo.poner(None)
        self.btn_continuar.disabled = True
        self.btn_continuar.background_color = E.GRIS_BTN
        self.lbl_mensaje.text = "Pidiendo permiso del micrófono..." if EN_ANDROID else "Iniciando el micrófono..."
        pedir_permiso(lambda ok: Clock.schedule_once(lambda dt: self._empezar(ok), 0))

    def _empezar(self, permiso):
        if not permiso:
            self._error("No se dio permiso para usar el micrófono. Puede omitir la medición.")
            return
        corr, cal = R.cargar_ajuste(self.ruta_ajuste)
        self.mic = Microfono(correccion=corr, calibrado=cal)
        if not self.mic.iniciar(duracion=DURACION_S):
            self._error(self.mic.error)
            return
        self.resultado = None
        self.btn_medir.text = "DETENER"
        self.btn_continuar.disabled = True
        self.lbl_estado.text = ""
        self.lbl_mensaje.text = "Midiendo... mantenga silencio."
        self.semaforo.poner(None)
        self._reloj = Clock.schedule_interval(self._tick, 0.1)

    def _tick(self, _dt):
        nivel = self.mic.ultimo()
        if nivel is not None:
            self.lbl_nivel.text = f"{nivel:.0f}"
            self.medidor.poner(nivel)
            restante = max(0, DURACION_S - len(self.mic.niveles) * 0.25)
            self.lbl_detalle.text = f"dB(A) en este momento  ·  faltan {restante:.0f} s"
        if not self.mic.activo:
            self._terminar()
            return False

    def _terminar(self):
        if self._reloj:
            self._reloj.cancel()
            self._reloj = None
        self.btn_medir.text = "REPETIR MEDICIÓN"
        if self.mic and self.mic.error and not self.mic.niveles:
            self._error(self.mic.error)
            return
        r = self.mic.resultado()
        self.resultado = r if r["leq"] is not None else None
        if not self.resultado:
            self._error("No llegó sonido del micrófono. Puede repetir u omitir la medición.")
            return
        self.lbl_nivel.text = f"{r['leq']:.0f}"
        self.lbl_detalle.text = f"Leq dB(A)  ·  máx {r['lmax']:.0f}  ·  mín {r['lmin']:.0f}"
        self.medidor.poner(None, r["leq"])
        self.semaforo.poner(r["estado"])
        c = COLOR_ESTADO[r["estado"]]
        self.lbl_estado.color = c
        self.lbl_estado.text = TITULO_ESTADO[r["estado"]]
        self.lbl_mensaje.text = r["mensaje"]
        self.btn_continuar.disabled = False
        self.btn_continuar.background_color = E.VERDE if r["estado"] != "rojo" else E.AMBAR
        self.btn_continuar.text = "Continuar a audiometría  >" if r["estado"] != "rojo" else "Continuar igual  >"

    def _error(self, texto):
        self.btn_medir.text = "MEDIR RUIDO (10 s)"
        self.lbl_estado.text = ""
        self.lbl_mensaje.text = f"[color=ff8a80]{texto}[/color]"
        self.semaforo.poner("sin_dato")

    def _parar(self):
        if self._reloj:
            self._reloj.cancel()
            self._reloj = None
        if self.mic:
            self.mic.detener()

    def _continuar(self, omitir=False):
        self._parar()
        self.al_continuar(None if omitir else self.resultado)

    def _volver(self):
        self._parar()
        self.al_volver()

    def on_leave(self, *_):
        self._parar()

    # ------------------------------------------------------------ ajuste con sonómetro
    def _cambiar_lectura(self, paso):
        self.lectura = round(min(120.0, max(20.0, self.lectura + paso)), 1)
        self.lbl_lectura.text = f"{self.lectura:.1f} dB(A)"

    def _mostrar_ajuste(self, abrir):
        self.ajuste_abierto = abrir
        if abrir and self.caja_ajuste.parent is None:
            self.der.add_widget(self.caja_ajuste)
        elif not abrir and self.caja_ajuste.parent is not None:
            self.der.remove_widget(self.caja_ajuste)
        if abrir:
            if self.resultado:                      # parte del valor que midió la app
                self.lectura = round(self.resultado["leq"], 1)
                self._cambiar_lectura(0)
            self.lbl_mensaje.text = ("Mida el ruido con la app y, al mismo tiempo y en el mismo lugar, con el "
                                     "sonómetro (ponderación A). Con los botones - / + ponga la lectura del "
                                     "sonómetro y presione Aplicar ajuste.")

    def _aplicar_ajuste(self, *_):
        if not self.resultado:
            self.lbl_mensaje.text = "[color=ffc35a]Primero haga una medición con la app.[/color]"
            return
        lectura = self.lectura
        corr, _ = R.cargar_ajuste(self.ruta_ajuste)
        nueva = R.nueva_correccion(corr, self.resultado["leq"], lectura)
        R.guardar_ajuste(self.ruta_ajuste, nueva, True)
        self._mostrar_ajuste(False)
        self._texto_mic()
        self.lbl_mensaje.text = (f"Ajuste guardado (corrección {nueva:.1f} dB). Repita la medición para "
                                 "comprobar que la app y el sonómetro coinciden.")