"""
Prueba de deterioro tonal (Tone Decay) - método de Carhart (1957).

Cómo funciona:
  1. Se presenta un tono CONTINUO en el umbral del paciente (en una frecuencia y un oído).
  2. El paciente mantiene el botón presionado mientras escucha el tono.
  3. Si deja de escucharlo antes de 60 segundos, se sube el nivel 5 dB
     (sin cortar el tono) y el reloj vuelve a empezar desde cero.
  4. La prueba termina cuando el paciente escucha el tono 60 segundos seguidos,
     o cuando ya se subió 30 dB por encima del umbral.

Resultado: deterioro = nivel final - umbral (en dB).
  0 a 5 dB   -> normal
  10 a 15 dB -> leve (puede ser coclear)
  20 a 25 dB -> moderado
  30 dB o más -> marcado: sugiere lesión retrococlear (nervio auditivo), derivar
"""

DURACION = 60         # segundos que el paciente debe oír el tono sin interrupción
PASO = 5              # dB que se sube cada vez que deja de oír
MAXIMO_SOBRE_UMBRAL = 30   # si llega a umbral + 30 dB, se detiene la prueba


class DeterioroTonal:
    def __init__(self, umbral, nivel_maximo=80):
        self.umbral = umbral                      # umbral del paciente en esa frecuencia (dB HL)
        self.nivel = umbral                       # nivel actual del tono
        self.nivel_maximo = nivel_maximo          # límite de seguridad del equipo
        self.segundos = 0                         # segundos oyendo al nivel actual
        self.terminado = False
        self.historial = []                       # (nivel, segundos que lo oyó)

    def avanzar(self, segundos, oye):
        """Se llama cada segundo: cuántos segundos pasaron y si el paciente sigue oyendo."""
        if self.terminado:
            return
        if oye:
            self.segundos += segundos
            if self.segundos >= DURACION:         # lo oyó 60 s seguidos: fin
                self.historial.append((self.nivel, self.segundos))
                self.terminado = True
        else:
            self.historial.append((self.nivel, self.segundos))
            limite = min(self.umbral + MAXIMO_SOBRE_UMBRAL, self.nivel_maximo)
            if self.nivel + PASO > limite:        # ya no se puede subir más
                self.terminado = True
            else:
                self.nivel += PASO                # sube 5 dB y el reloj vuelve a cero
                self.segundos = 0

    @property
    def deterioro(self):
        """dB que hubo que subir por encima del umbral."""
        return self.nivel - self.umbral

    def interpretacion(self):
        d = self.deterioro
        if d <= 5:
            return "Normal"
        if d <= 15:
            return "Leve"
        if d <= 25:
            return "Moderado"
        return "Marcado: sugiere lesión retrococlear, derivar"

    def a_dict(self, oido, frecuencia):
        """Resultado para guardar con la evaluación (y mostrar en resultados e informe)."""
        return {"oido": oido, "frecuencia": frecuencia, "umbral": self.umbral, "nivel_final": self.nivel,
                "deterioro": self.deterioro, "interpretacion": self.interpretacion(),
                "completo": self.terminado, "historial": self.historial}


def texto_resultado(r):
    """Ej.: 'Deterioro tonal OD 1000 Hz: 15 dB (Leve)'."""
    oido = "OD" if r["oido"] == "D" else "OI"
    extra = "" if r.get("completo", True) else ", prueba interrumpida"
    return f"Deterioro tonal {oido} {r['frecuencia']} Hz: {r['deterioro']} dB ({r['interpretacion']}{extra})"
