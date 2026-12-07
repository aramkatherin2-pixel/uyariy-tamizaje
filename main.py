"""
Uyariy - Audiómetro de tamizaje para tableta.

Paso 9: Registro -> Ruido ambiental -> Audiometría manual o automática -> Resultados e informe PDF
        + Historial con exportar / importar respaldos (tablet <-> laptop).
Paso 10: Calibración biológica de los audífonos (voluntarios con la prueba automática).
Paso 11: Prueba de deterioro tonal (Carhart) desde el panel manual.
Paso 12: Correcciones de campo (01/12/2026): REPETIR si la prueba es poco confiable,
         el enmascaramiento se apaga al cambiar de paciente y "ruido no medido" en resultados.
Ejecutar:  python main.py
"""
import os

from kivy.app import App
from kivy.core.window import Window
from kivy.uix.screenmanager import NoTransition, ScreenManager
from kivy.utils import platform

from uyariy.audio.calibracion import Calibracion
from uyariy.audio.motor import MotorAudio
from uyariy.datos.pacientes import BaseDatos
from uyariy.ui.ambiente import PantallaAmbiente
from uyariy.ui.automatica import PantallaAutomatica
from uyariy.ui.banco_audio import PantallaAudio
from uyariy.ui.calibracion_bio import PantallaCalibracionBio
from uyariy.ui.deterioro import PantallaDeterioro
from uyariy.ui.historial import PantallaHistorial
from uyariy.ui.registro import PantallaRegistro
from uyariy.ui.resultados import PantallaResultados

if platform not in ("android", "ios"):
    Window.size = (1280, 800)
Window.softinput_mode = "below_target"   # el teclado no tapa el campo que se escribe


class UyariyApp(App):
    title = "Uyariy"
    icon = "icono.png"   # logo de Uyariy en la ventana (en Android lo pone buildozer.spec)

    def build(self):
        ruta_cal = os.path.join(self.user_data_dir, "calibracion.json")
        self.motor = MotorAudio(Calibracion.cargar(ruta_cal))
        self.bd = BaseDatos(os.path.join(self.user_data_dir, "uyariy.db"))
        self.paciente = None
        self.ruido = None                       # resultado de la medición de ruido ambiental

        self.sm = ScreenManager(transition=NoTransition())
        self.registro = PantallaRegistro(self.bd, self.ir_audio, lambda: self.ir("historial"),
                                         al_calibrar=lambda: self.ir("calibracion"),
                                         texto_calibracion=lambda: self.texto_calibracion(corto=True), name="registro")
        self.historial = PantallaHistorial(self.bd, self.user_data_dir, lambda: self.ir("registro"), self.nuevo_control,
                                           name="historial")
        self.ambiente = PantallaAmbiente(self.user_data_dir, lambda: self.ir("registro"), self.fin_ambiente,
                                         name="ambiente")
        self.audio = PantallaAudio(self.motor, lambda: self.ir("registro"), self.guardar_y_ver,
                                   self.ir_automatica, self.ir_deterioro, name="audio")
        self.deterioro = PantallaDeterioro(self.motor, self.guardar_deterioro, lambda: self.ir("audio"),
                                           name="deterioro")
        self.auto = PantallaAutomatica(self.motor, self.fin_automatica, self.volver_de_automatica, name="auto")
        self.calbio = PantallaCalibracionBio(self.motor, ruta_cal, os.path.join(self.user_data_dir,
                                             "calibracion_voluntarios.json"), lambda: self.ir("registro"),
                                             self.medir_voluntario, name="calibracion")
        self.voluntario = None                  # (nombre, edad) mientras se mide para calibrar
        self.resultados = PantallaResultados(self.bd, self.user_data_dir, lambda: self.ir("audio"),
                                             lambda: self.ir("registro"), name="resultados")
        self.codigo_auto = None
        for p in (self.registro, self.historial, self.ambiente, self.audio, self.auto, self.resultados,
                  self.calbio, self.deterioro):
            self.sm.add_widget(p)
        return self.sm

    def ir(self, nombre):
        self.sm.current = nombre

    def nuevo_control(self, paciente):
        """Desde el historial: abre el registro ya lleno para una nueva evaluación."""
        self.ir("registro")
        self.registro.preparar_control(paciente)

    def ir_audio(self, paciente, codigo):
        self.paciente = (paciente, codigo)
        self.audio.banco.mostrar_paciente(paciente, codigo)
        self.registro.limpiar()
        self.ruido = None
        self.ambiente.preparar(paciente)
        self.ir("ambiente")

    def fin_ambiente(self, resultado):
        """Vuelve de la pantalla de ruido (resultado = None si se omitió la medición)."""
        self.ruido = resultado
        self.ir("audio")

    def ir_automatica(self):
        paciente, codigo = self.paciente
        if self.codigo_auto != codigo:          # paciente nuevo: prueba automática desde cero
            self.auto.preparar(paciente)
            self.codigo_auto = codigo
        self.ir("auto")

    def fin_automatica(self, umbrales, info):
        if self.voluntario:                     # calibración de audífonos
            nombre, edad = self.voluntario
            self.voluntario = None
            self.calbio.agregar_resultado(umbrales, info, nombre, edad)
            self.ir("calibracion")
            return
        self.audio.banco.cargar_automatico(umbrales, info)
        self.ir("audio")

    def ir_deterioro(self):
        """Desde el panel: prueba de deterioro tonal con los umbrales ya medidos."""
        paciente, _ = self.paciente
        b = self.audio.banco
        self.deterioro.preparar(paciente, b.umbrales, b.deterioro)
        self.ir("deterioro")

    def guardar_deterioro(self, resultado):
        self.audio.banco.estado("Deterioro tonal guardado. Se incluirá al presionar Guardar resultados.")

    def volver_de_automatica(self):
        if self.voluntario:
            self.voluntario = None
            self.ir("calibracion")
        else:
            self.ir("audio")

    def medir_voluntario(self, nombre, edad):
        """Desde la calibración: prueba automática completa a un voluntario."""
        self.voluntario = (nombre, edad)
        self.codigo_auto = None                 # el próximo paciente vuelve a empezar desde cero
        self.auto.preparar({"nombres": nombre}, calibracion=True)
        self.ir("auto")

    def guardar_y_ver(self, codigo, datos):
        """Guarda los resultados y abre la pantalla de resultados e informe."""
        datos = dict(datos, ambiente=self.ruido, audifonos=self.texto_calibracion(corto=True))
        ok = self.bd.guardar_resultados(codigo, datos)
        if ok:
            paciente, _ = self.paciente
            self.resultados.mostrar(paciente, codigo, datos)
            self.ir("resultados")
        return ok

    def texto_calibracion(self, corto=False):
        """Estado de la calibración de los audífonos (registro y, en corto, informe PDF)."""
        cal = self.motor.calibracion
        if cal.metodo != "biologica":
            return "Sin calibrar" if corto else "Sin calibrar (valores iniciales)"
        fecha = cal.fecha[:10] if cal.fecha else ""
        if corto:                                     # cabe en la columna del PDF
            n = "".join(c for c in cal.nombre if c.isdigit()) or "?"
            return f"Cal. biológica, {n} vol. ({fecha})"
        return f"{cal.nombre} · {fecha}" if fecha else cal.nombre

    def on_pause(self):
        self.motor.detener()
        return True

    def on_stop(self):
        self.motor.detener()
        self.bd.cerrar()


if __name__ == "__main__":
    UyariyApp().run()
