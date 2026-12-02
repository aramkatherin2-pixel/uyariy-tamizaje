"""
Pantalla: prueba de deterioro tonal (Tone Decay, Carhart 1957).

Se elige oído y frecuencia (debe existir el umbral medido en el panel). Suena un tono continuo
en el umbral; el paciente MANTIENE PRESIONADO el botón mientras lo escucha. Cada segundo se
consulta si sigue presionando:
  - si lo suelta (dejó de oír), el tono sube 5 dB y el reloj vuelve a 0;
  - después de cada cambio de nivel hay 3 s de "gracia" para que vuelva a presionar.
Termina al oír 60 s seguidos o al llegar a umbral + 30 dB (o al límite del equipo).
"""
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.progressbar import ProgressBar
from kivy.uix.screenmanager import Screen

from ..audio.calibracion import NivelFueraDeRango
from ..audio.motor import Estimulo
from ..clinica import seguridad as S
from ..clinica.deterioro import DURACION, MAXIMO_SOBRE_UMBRAL, DeterioroTonal, texto_resultado
from .banco_audio import GrupoOpciones, boton, fondo, texto
from .estilo import AZUL, FONDO, GRIS_BTN, PANEL, ROJO, VERDE

FRECUENCIAS = [500, 1000, 2000, 4000]
GRACIA = 3          # s para volver a presionar después de cada cambio de nivel


class PantallaDeterioro(Screen):
    def __init__(self, motor, al_guardar, al_volver, **kw):
        super().__init__(**kw)
        self.motor = motor
        self.al_guardar = al_guardar          # función(resultado_dict)
        self.al_volver = al_volver
        self.umbrales = {"D": {}, "I": {}}
        self.guardados = []
        self.oido, self.frecuencia = "D", 1000
        self.prueba, self.reloj = None, None
        self.presionado, self.gracia = False, 0

        raiz = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        fondo(raiz, FONDO)

        cab = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        volver = boton("<  Panel", size_hint_x=None, width=dp(120))
        volver.bind(on_release=lambda *_: self._salir())
        self.lbl_titulo = texto("", "17sp", (1, 1, 1, 1))
        cab.add_widget(volver)
        cab.add_widget(self.lbl_titulo)
        raiz.add_widget(cab)

        sel = BoxLayout(size_hint_y=None, height=dp(62), spacing=dp(10))
        self.grupo_oido = GrupoOpciones("OÍDO", [("D", "Derecho"), ("I", "Izquierdo")], "D", self._cambiar_oido,
                                        colores={"D": ROJO, "I": AZUL}, size_hint_x=0.32)
        self.grupo_f = GrupoOpciones("FRECUENCIA", [(f, f"{f} Hz") for f in FRECUENCIAS], 1000,
                                     self._cambiar_frecuencia, size_hint_x=0.48)
        self.lbl_umbral = texto("", "15sp", (1, 1, 1, 1), size_hint_x=0.20)
        for w in (self.grupo_oido, self.grupo_f, self.lbl_umbral):
            sel.add_widget(w)
        raiz.add_widget(sel)

        # nivel actual y reloj
        info = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(130), padding=dp(10), spacing=dp(6))
        fondo(info, PANEL)
        self.lbl_nivel = texto("", "34sp", (1, 1, 1, 1), size_hint_y=None, height=dp(48))
        self.barra = ProgressBar(max=DURACION, value=0, size_hint_y=None, height=dp(20))
        self.lbl_reloj = texto("", "15sp", (1, 1, 1, 1), size_hint_y=None, height=dp(24))
        for w in (self.lbl_nivel, self.barra, self.lbl_reloj):
            info.add_widget(w)
        raiz.add_widget(info)

        # botón del paciente: se MANTIENE presionado mientras escucha
        self.btn_paciente = boton("MANTENGA PRESIONADO MIENTRAS ESCUCHE EL TONO", (0.12, 0.42, 0.62, 1),
                                  font_size="24sp", bold=True)
        self.btn_paciente.bind(on_press=lambda *_: self._presion(True), on_release=lambda *_: self._presion(False))
        raiz.add_widget(self.btn_paciente)

        self.lbl_estado = texto("", "15sp", (1, 1, 1, 1), size_hint_y=None, height=dp(30))
        self.fondo_estado = fondo(self.lbl_estado, PANEL)
        raiz.add_widget(self.lbl_estado)

        ctrl = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
        self.btn_inicio = boton("INICIAR", VERDE, font_size="19sp", bold=True)
        self.btn_inicio.bind(on_release=lambda *_: self._iniciar_o_detener())
        self.btn_guardar = boton("Guardar resultado", AZUL, font_size="17sp", bold=True)
        self.btn_guardar.bind(on_release=lambda *_: self._guardar())
        for w in (self.btn_inicio, self.btn_guardar):
            ctrl.add_widget(w)
        raiz.add_widget(ctrl)

        self.lbl_guardados = texto("", "14sp", (0.80, 0.85, 0.90, 1), size_hint_y=None, height=dp(44))
        raiz.add_widget(self.lbl_guardados)
        self.add_widget(raiz)
        self._mostrar()

    # ------------------------------------------------------------ datos
    def preparar(self, paciente, umbrales, guardados):
        """Llega desde el panel: umbrales ya medidos y resultados de deterioro ya guardados."""
        self._detener()
        self.umbrales, self.guardados = umbrales, guardados
        self.prueba = None
        nombre = " ".join(x for x in (paciente.get("nombres"), paciente.get("ap_paterno")) if x)
        self.lbl_titulo.text = (f"[b]Deterioro tonal[/b] (Carhart)  ·  [color=8fa0b0]{nombre}[/color]")
        self.grupo_oido.elegir(self.oido)
        self.grupo_f.elegir(self.frecuencia)
        self._mostrar()

    def _umbral(self):
        u = self.umbrales.get(self.oido, {}).get(self.frecuencia)
        return None if u is None or getattr(u, "nr", False) else u.db

    # ------------------------------------------------------------ control
    def _cambiar_oido(self, o):
        if self.reloj is None:
            self.oido, self.prueba = o, None
            if hasattr(self, "btn_inicio"):
                self._mostrar()
        elif hasattr(self, "grupo_oido") and o != self.oido:
            self.grupo_oido.elegir(self.oido)

    def _cambiar_frecuencia(self, f):
        if self.reloj is None:
            self.frecuencia, self.prueba = f, None
            if hasattr(self, "btn_inicio"):
                self._mostrar()
        elif hasattr(self, "grupo_f") and f != self.frecuencia:
            self.grupo_f.elegir(self.frecuencia)

    def _iniciar_o_detener(self):
        if self.reloj is not None:
            self._detener()
            self._mostrar("Prueba detenida por el evaluador.", GRIS_BTN)
            return
        umbral = self._umbral()
        if umbral is None:
            self._mostrar("Primero mida el umbral de este oído y frecuencia en el panel.", ROJO)
            return
        maximo = min(self.motor.maximo(self.frecuencia, self.oido), S.LIMITE_SEGURO)
        self.prueba = DeterioroTonal(umbral, nivel_maximo=maximo)
        self.presionado, self.gracia = False, GRACIA
        if not self._sonar():
            return
        self.reloj = Clock.schedule_interval(self._cada_segundo, 1)
        self._mostrar()

    def _sonar(self):
        """Tono continuo al nivel actual de la prueba."""
        try:
            self.motor.presentar(Estimulo(frecuencia=self.frecuencia, dbhl=self.prueba.nivel, oido=self.oido,
                                          tipo="tono"), continuo=True)
            return True
        except NivelFueraDeRango:
            self._detener()
            self._mostrar("El equipo no alcanza ese nivel en esta frecuencia.", ROJO)
            return False

    def _presion(self, presionado):
        self.presionado = presionado
        if presionado:
            self.gracia = 0                      # ya respondió: empieza a contar

    def _cada_segundo(self, _dt):
        p = self.prueba
        if self.presionado:
            p.avanzar(1, True)
        elif self.gracia > 0:
            self.gracia -= 1                     # tiempo para que vuelva a presionar
        else:
            antes = p.nivel
            p.avanzar(1, False)
            if not p.terminado and p.nivel != antes:
                self.gracia = GRACIA
                self._sonar()
        if p.terminado:
            self._detener()
            self._mostrar(f"Terminado: {texto_resultado(p.a_dict(self.oido, self.frecuencia))}. "
                          "Presione Guardar resultado.", VERDE)
        else:
            self._mostrar()

    def _detener(self):
        if self.reloj is not None:
            self.reloj.cancel()
            self.reloj = None
        self.motor.detener()
        self.presionado = False

    def _guardar(self):
        if not self.prueba or not self.prueba.historial:
            self._mostrar("Todavía no hay un resultado para guardar.", ROJO)
            return
        r = self.prueba.a_dict(self.oido, self.frecuencia)
        # una sola medición por oído y frecuencia: la nueva reemplaza a la anterior
        self.guardados[:] = [g for g in self.guardados
                             if (g["oido"], g["frecuencia"]) != (self.oido, self.frecuencia)] + [r]
        self.al_guardar(r)
        self.prueba = None
        self._mostrar("Resultado guardado. Puede medir otra frecuencia u oído, o volver al panel.", VERDE)

    def _salir(self):
        self._detener()
        self.al_volver()

    def on_leave(self, *_):
        self._detener()

    # ------------------------------------------------------------ pantalla
    def _mostrar(self, mensaje=None, color=None):
        umbral = self._umbral()
        self.lbl_umbral.text = (f"Umbral: [b]{umbral:.0f} dB HL[/b]" if umbral is not None
                                else "[color=ff8a80]Sin umbral[/color]")
        p, corriendo = self.prueba, self.reloj is not None
        if p:
            self.lbl_nivel.text = (f"[b]{p.nivel:.0f} dB HL[/b]  [size=18sp][color=8fa0b0]"
                                   f"+{p.deterioro:.0f} dB sobre el umbral (máx. +{MAXIMO_SOBRE_UMBRAL})[/color][/size]")
            self.barra.value = min(p.segundos, DURACION)
            espera = f"  ·  esperando respuesta ({self.gracia} s)" if corriendo and not self.presionado \
                and self.gracia > 0 else ""
            self.lbl_reloj.text = f"Oyendo sin interrupción: {p.segundos:.0f} de {DURACION} s{espera}"
        else:
            self.lbl_nivel.text = "[b]-- dB HL[/b]"
            self.barra.value = 0
            self.lbl_reloj.text = f"El paciente debe oír el tono {DURACION} s seguidos"
        if mensaje is None:
            if corriendo:
                mensaje, color = ("Sonando. El paciente mantiene presionado mientras escucha; si lo suelta, "
                                  "el tono sube 5 dB."), (ROJO if self.oido == "D" else AZUL)
            else:
                mensaje, color = ("Explique: «Mantenga presionado el botón mientras escuche el tono; suéltelo "
                                  "cuando deje de oírlo». Luego presione INICIAR."), PANEL
        self.lbl_estado.text = mensaje
        self.fondo_estado.rgba = color or PANEL
        self.btn_inicio.text = "DETENER" if corriendo else "INICIAR"
        self.btn_inicio.background_color = ROJO if corriendo else VERDE
        self.btn_guardar.disabled = corriendo or not (p and p.historial)
        self.btn_paciente.background_color = (0.20, 0.62, 0.35, 1) if self.presionado else (0.12, 0.42, 0.62, 1)
        self.lbl_guardados.text = ("Guardados: " + "   ·   ".join(texto_resultado(g) for g in self.guardados)
                                   if self.guardados else "Guardados: ninguno todavía")
