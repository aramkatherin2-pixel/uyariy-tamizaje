"""
Pantalla: calibración biológica de los audífonos (Paso 10).

1. Se mide a un voluntario joven sin problemas de oído con la prueba automática
   (protocolo completo, ambos oídos, mínimo -40 dB HL).
2. Sus umbrales quedan en la tabla (en dB HL según la calibración actual).
3. Con los voluntarios medidos se calcula la mediana por frecuencia y oído; al aplicar,
   la calibración se corrige para que esa mediana sea 0 dB HL.
Se recomienda un mínimo de 5 voluntarios (ideal 10); con menos, la calibración es preliminar.
"""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from ..audio.calibracion_bio import FRECUENCIAS_CAL, IDEAL, MIN_RECOMENDADO, MuestrasCalibracion
from ..audio.calibracion import Calibracion
from . import estilo as E
from .registro import BarraPasos

ANCHO_NOMBRE, ANCHO_EDAD, ANCHO_OIDO, ANCHO_BORRAR = 0.18, 0.06, 0.06, 0.10
ANCHO_F = (1 - ANCHO_NOMBRE - ANCHO_EDAD - ANCHO_OIDO - ANCHO_BORRAR) / len(FRECUENCIAS_CAL)


def _f(f):
    return f"{f // 1000}k" if f >= 1000 else str(f)


def _celda(texto, ancho, color=E.TINTA, negrita=False, alto=dp(30), alinear="center"):
    lb = Label(text=texto, markup=True, font_size="14sp", color=color, bold=negrita, size_hint_x=ancho,
               size_hint_y=None, height=alto, halign=alinear, valign="middle")
    lb.bind(size=lambda w, s: setattr(w, "text_size", s))
    return lb


class PantallaCalibracionBio(Screen):
    def __init__(self, motor, ruta_calibracion, ruta_muestras, al_volver, al_medir, **kw):
        super().__init__(**kw)
        self.motor = motor
        self.ruta_cal = ruta_calibracion
        self.muestras = MuestrasCalibracion(ruta_muestras)
        self.al_volver = al_volver
        self.al_medir = al_medir            # función(nombre, edad): abre la prueba automática
        self._popup = None

        raiz = BoxLayout(orientation="vertical")
        E.fondo(raiz, E.CLARO)
        raiz.add_widget(BarraPasos("Calibración de audífonos", -1))

        barra = BoxLayout(size_hint_y=None, height=dp(56), padding=(dp(14), dp(8)), spacing=dp(10))
        volver = E.boton("<  Volver al registro", E.BOTON_CLARO, E.TINTA, size_hint_x=None, width=dp(200))
        volver.bind(on_release=lambda *_: self.al_volver())
        self.lbl_cal = E.etiqueta("", "14sp", E.TINTA, alto=dp(40))
        barra.add_widget(volver)
        barra.add_widget(self.lbl_cal)
        raiz.add_widget(barra)

        ayuda = E.etiqueta(
            "Voluntarios de [b]18 a 30 años sin problemas de oído[/b]. Use un ambiente silencioso (verde en Ambiente), "
            "los audífonos [b]por cable, apagados, ANC en OFF[/b] y la tableta al [b]100 % de volumen[/b].",
            "13sp", E.GRIS, alto=dp(40), padding=(dp(16), 0))
        raiz.add_widget(ayuda)

        nuevo = BoxLayout(size_hint_y=None, height=dp(52), padding=(dp(14), dp(4)), spacing=dp(10))
        self.nombre = E.campo(pista="Nombre o iniciales del voluntario")
        self.edad = E.campo(pista="Edad", input_filter="int", size_hint_x=None, width=dp(90))
        medir = E.boton("Medir voluntario (prueba automática)  >", E.VERDE, bold=True, size_hint_x=None,
                        width=dp(360), size_hint_y=None, height=dp(40))
        medir.bind(on_release=lambda *_: self._medir())
        for w in (self.nombre, self.edad, medir):
            nuevo.add_widget(w)
        raiz.add_widget(nuevo)

        cab = BoxLayout(size_hint_y=None, height=dp(34), padding=(dp(14), 0))
        E.fondo(cab, (0.20, 0.24, 0.30, 1))
        cab.add_widget(_celda("[b]Voluntario[/b]", ANCHO_NOMBRE, E.BLANCO, alto=dp(34), alinear="left"))
        cab.add_widget(_celda("[b]Edad[/b]", ANCHO_EDAD, E.BLANCO, alto=dp(34)))
        cab.add_widget(_celda("[b]Oído[/b]", ANCHO_OIDO, E.BLANCO, alto=dp(34)))
        for f in FRECUENCIAS_CAL:
            cab.add_widget(_celda(f"[b]{_f(f)}[/b]", ANCHO_F, E.BLANCO, alto=dp(34)))
        cab.add_widget(_celda("", ANCHO_BORRAR, alto=dp(34)))
        raiz.add_widget(cab)

        scroll = ScrollView(do_scroll_x=False)
        self.tabla = GridLayout(cols=1, size_hint_y=None, spacing=dp(1), padding=(dp(14), dp(4)))
        self.tabla.bind(minimum_height=self.tabla.setter("height"))
        scroll.add_widget(self.tabla)
        raiz.add_widget(scroll)

        pie = BoxLayout(size_hint_y=None, height=dp(62), padding=(dp(14), dp(8)), spacing=dp(10))
        self.lbl_aviso = E.etiqueta("", "14sp", E.GRIS, alto=dp(46))
        self.btn_aplicar = E.boton("Aplicar calibración", E.AZUL, bold=True, size_hint_x=None, width=dp(250))
        self.btn_aplicar.bind(on_release=lambda *_: self._confirmar_aplicar())
        restablecer = E.boton("Valores iniciales", E.BOTON_CLARO, E.TINTA, size_hint_x=None, width=dp(170))
        restablecer.bind(on_release=lambda *_: self._confirmar_restablecer())
        for w in (self.lbl_aviso, restablecer, self.btn_aplicar):
            pie.add_widget(w)
        raiz.add_widget(pie)
        self.add_widget(raiz)
        self.refrescar()

    # ------------------------------------------------------------------ acciones
    def _medir(self):
        nombre = self.nombre.text.strip()
        if not nombre:
            self.lbl_aviso.text = "[color=c9353b]Escriba el nombre o las iniciales del voluntario.[/color]"
            return
        edad = int(self.edad.text) if self.edad.text.strip() else None
        if edad is not None and not 18 <= edad <= 30:
            self.lbl_aviso.text = ("[color=c9353b]Para calibrar se usan voluntarios de 18 a 30 años "
                                   "(a mayor edad, el umbral normal sube).[/color]")
            return
        self.al_medir(nombre, edad)

    def agregar_resultado(self, umbrales, info, nombre, edad):
        """Llega desde la prueba automática."""
        medidos = sum(1 for o in umbrales.values() for u in o.values() if not u.nr)
        if medidos == 0:
            self.lbl_aviso.text = "No se guardó: la prueba no tiene umbrales."
        else:
            self.muestras.agregar(nombre, edad, umbrales, self.motor.calibracion,
                                  confiable=info.get("confiable", True))
            self.nombre.text = self.edad.text = ""
        self.refrescar()

    def _eliminar(self, id_muestra):
        self.muestras.eliminar(id_muestra)
        self.refrescar()

    def _confirmar_aplicar(self):
        n = len(self.muestras.muestras)
        if n == 0:
            self.lbl_aviso.text = "[color=c9353b]Primero mida al menos un voluntario.[/color]"
            return
        aviso = ("" if n >= MIN_RECOMENDADO else
                 f"\n\n[color=e0a030]Con {n} voluntario{'s' if n > 1 else ''} la calibración es PRELIMINAR "
                 f"(se recomiendan {MIN_RECOMENDADO}, ideal {IDEAL}). Podrá volver a aplicarla al medir más.[/color]")
        self._preguntar("Aplicar calibración biológica",
                        f"Se corregirá cada frecuencia y oído para que la mediana de los {n} voluntario"
                        f"{'s' if n > 1 else ''} quede en 0 dB HL.{aviso}", self._aplicar)

    def _aplicar(self):
        corr = self.muestras.aplicar(self.motor.calibracion)
        self.motor.calibracion.guardar(self.ruta_cal)
        texto = "  ·  ".join(f"{o}: " + ", ".join(f"{_f(f)} {v:+.0f}" for f, v in sorted(c.items()))
                             for o, c in corr.items() if c)
        self.refrescar()
        self.lbl_aviso.text = f"[color=2e9a5a]Calibración aplicada.[/color] Correcciones (dB): {texto}"

    def _confirmar_restablecer(self):
        self._preguntar("Volver a los valores iniciales",
                        "La calibración de los audífonos volverá a los valores de fábrica (sin calibrar). "
                        "Los voluntarios medidos NO se borran.", self._restablecer)

    def _restablecer(self):
        self.motor.calibracion = Calibracion()
        self.motor.calibracion.guardar(self.ruta_cal)
        self.refrescar()
        self.lbl_aviso.text = "Calibración de fábrica restablecida."

    def _preguntar(self, titulo, mensaje, si):
        caja = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(12))
        lb = Label(text=mensaje, markup=True, font_size="16sp", halign="left", valign="top")
        lb.bind(size=lambda w, s: setattr(w, "text_size", s))
        caja.add_widget(lb)
        fila = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        b_si = E.boton("Sí, continuar", E.AZUL, bold=True)
        b_no = E.boton("Cancelar")
        b_si.bind(on_release=lambda *_: (self._popup.dismiss(), si()))
        b_no.bind(on_release=lambda *_: self._popup.dismiss())
        fila.add_widget(b_si)
        fila.add_widget(b_no)
        caja.add_widget(fila)
        self._popup = Popup(title=titulo, content=caja, size_hint=(None, None), size=(dp(620), dp(300)),
                            auto_dismiss=False, title_size="17sp")
        self._popup.open()

    # ------------------------------------------------------------------ pantalla
    def on_pre_enter(self, *_):
        self.refrescar()

    def refrescar(self):
        cal = self.motor.calibracion
        estado = ("[color=2e9a5a][b]calibrado[/b][/color]" if cal.metodo == "biologica" else
                  "[color=c98a12][b]sin calibrar[/b][/color] (valores iniciales)")
        self.lbl_cal.text = f"Audífonos: {estado}  ·  {cal.nombre}" + (f"  ·  {cal.fecha}" if cal.fecha else "")

        self.tabla.clear_widgets()
        lista = self.muestras.muestras
        if not lista:
            self.tabla.add_widget(_celda("Todavía no hay voluntarios medidos.", 1, E.GRIS, alto=dp(40),
                                         alinear="left"))
        for i, m in enumerate(lista):
            for o in ("D", "I"):
                fila = BoxLayout(size_hint_y=None, height=dp(30))
                E.fondo(fila, (1, 1, 1, 1) if i % 2 == 0 else (0.95, 0.96, 0.97, 1))
                if o == "D":
                    marca = "" if m.get("confiable", True) else "  [color=c9353b](!)[/color]"
                    fila.add_widget(_celda(f"{m['nombre']}{marca}", ANCHO_NOMBRE, alinear="left"))
                    fila.add_widget(_celda(str(m.get("edad") or "—"), ANCHO_EDAD))
                else:
                    fila.add_widget(_celda(f"[color=8a96a3]{m['fecha']}[/color]", ANCHO_NOMBRE, alinear="left"))
                    fila.add_widget(_celda("", ANCHO_EDAD))
                fila.add_widget(_celda("[color=c9353b][b]D[/b][/color]" if o == "D" else
                                       "[color=2864c9][b]I[/b][/color]", ANCHO_OIDO))
                for f in FRECUENCIAS_CAL:
                    v = self.muestras.umbral_hl(m, o, f, cal)
                    fila.add_widget(_celda("—" if v is None else f"{v:.0f}", ANCHO_F))
                if o == "D":
                    b = E.boton("Quitar", E.BOTON_CLARO, E.TINTA, font_size="13sp", size_hint_x=ANCHO_BORRAR)
                    b.bind(on_release=lambda *_, i=m["id"]: self._eliminar(i))
                    fila.add_widget(b)
                else:
                    fila.add_widget(_celda("", ANCHO_BORRAR))
                self.tabla.add_widget(fila)

        # fila de la mediana (= corrección que se aplicaría)
        if lista:
            corr = self.muestras.correcciones(cal)
            for o in ("D", "I"):
                fila = BoxLayout(size_hint_y=None, height=dp(32))
                E.fondo(fila, (0.86, 0.91, 0.97, 1))
                fila.add_widget(_celda("[b]Mediana (dB HL)[/b]" if o == "D" else "", ANCHO_NOMBRE, alinear="left"))
                fila.add_widget(_celda("", ANCHO_EDAD))
                fila.add_widget(_celda(f"[b]{o}[/b]", ANCHO_OIDO))
                for f in FRECUENCIAS_CAL:
                    v = corr[o].get(f)
                    fila.add_widget(_celda("—" if v is None else f"[b]{v:+.0f}[/b]", ANCHO_F))
                fila.add_widget(_celda("", ANCHO_BORRAR))
                self.tabla.add_widget(fila)

        n = len(lista)
        if n == 0:
            self.lbl_aviso.text = "Mida al primer voluntario para empezar."
        elif n < MIN_RECOMENDADO:
            self.lbl_aviso.text = (f"{n} voluntario{'s' if n > 1 else ''} medido{'s' if n > 1 else ''}: calibración "
                                   f"[color=c98a12]preliminar[/color] (mínimo {MIN_RECOMENDADO}, ideal {IDEAL}).")
        else:
            self.lbl_aviso.text = f"{n} voluntarios medidos: listo para aplicar la calibración."
