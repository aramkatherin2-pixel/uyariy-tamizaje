"""
Micrófono para medir el ruido ambiental (Paso 9).

Tres "fuentes" de audio, igual que el reproductor:
  * Android -> AudioRecord (pyjnius), entrada VOICE_RECOGNITION (sin control
               automático de ganancia en la mayoría de tabletas).
  * PC      -> sounddevice (el micrófono de la laptop), para probar en VS Code.
  * Simulada -> una función que entrega muestras (pruebas automáticas).

Uso:
    mic = Microfono()
    mic.iniciar(duracion=10)      # mide en segundo plano, en bloques de 0,25 s
    mic.ultimo()                  # último nivel en dB(A), para el medidor en vivo
    mic.resultado()               # Leq, máximo, mínimo y semáforo
    mic.detener()

Prueba rápida en la laptop:  python -m uyariy.audio.microfono
"""
import os
import threading
import time

import numpy as np

from . import ruido as R

EN_ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ
BLOQUE_S = 0.25


class ErrorMicrofono(Exception):
    pass


def pedir_permiso(al_terminar):
    """Android 6+ pide el permiso de micrófono en tiempo de ejecución.
    al_terminar(True/False) se llama cuando el usuario responde (en otro hilo)."""
    if not EN_ANDROID:
        al_terminar(True)
        return
    from android.permissions import Permission, check_permission, request_permissions
    if check_permission(Permission.RECORD_AUDIO):
        al_terminar(True)
        return
    request_permissions([Permission.RECORD_AUDIO], lambda permisos, ok: al_terminar(all(ok)))


class _FuenteSimulada:
    nombre = "simulada"

    def __init__(self, generador):
        self.generador = generador          # función(n) -> muestras en escala -1..1

    def abrir(self, fs, n):
        self.n = n

    def leer(self):
        time.sleep(0.005)
        return np.asarray(self.generador(self.n), dtype=np.float64)

    def cerrar(self):
        pass


class _FuentePC:
    nombre = "sounddevice (PC)"

    def abrir(self, fs, n):
        import sounddevice as sd
        self.n = n
        self.flujo = sd.InputStream(samplerate=fs, channels=1, blocksize=n, dtype="float32")
        self.flujo.start()

    def leer(self):
        datos, _ = self.flujo.read(self.n)
        return datos[:, 0].astype(np.float64)

    def cerrar(self):
        self.flujo.stop()
        self.flujo.close()


class _FuenteAndroid:
    nombre = "AudioRecord (Android)"

    def abrir(self, fs, n):
        from jnius import autoclass
        AudioRecord = autoclass("android.media.AudioRecord")
        AudioFormat = autoclass("android.media.AudioFormat")
        Fuente = autoclass("android.media.MediaRecorder$AudioSource")
        canal, cod = AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT
        minimo = AudioRecord.getMinBufferSize(fs, canal, cod)
        if minimo <= 0:
            raise ErrorMicrofono("la tableta no acepta 44,1 kHz mono de 16 bits")
        self.rec = AudioRecord(Fuente.VOICE_RECOGNITION, fs, canal, cod, max(minimo, n * 4))
        if self.rec.getState() != AudioRecord.STATE_INITIALIZED:
            self.rec.release()
            raise ErrorMicrofono("no se pudo abrir el micrófono (¿se dio el permiso?)")
        self.rec.startRecording()
        self.buf = bytearray(n * 2)         # 16 bits = 2 bytes por muestra

    def leer(self):
        leidos = self.rec.read(self.buf, 0, len(self.buf))
        if leidos <= 0:
            return np.zeros(0)
        return np.frombuffer(bytes(self.buf[:leidos]), dtype="<i2").astype(np.float64) / 32768.0

    def cerrar(self):
        try:
            self.rec.stop()
        finally:
            self.rec.release()


class Microfono:
    def __init__(self, fuente=None, fs=R.FS_MIC, correccion=R.CORRECCION_MIC_DB, calibrado=False):
        self.fuente = fuente or (_FuenteAndroid() if EN_ANDROID else _FuentePC())
        self.fs, self.correccion, self.calibrado = fs, correccion, calibrado
        self.n = int(fs * BLOQUE_S)
        self.niveles = []
        self.error = None
        self._activo = False
        self._hilo = None
        self._fin = None

    @property
    def nombre(self):
        return self.fuente.nombre

    @property
    def activo(self):
        return self._activo

    def iniciar(self, duracion=None):
        """Empieza a medir en segundo plano. Devuelve False si el micrófono no se pudo abrir."""
        if self._activo:
            return True
        self.niveles, self.error = [], None
        try:
            self.fuente.abrir(self.fs, self.n)
        except Exception as e:                      # noqa: sin micrófono, sin permiso, etc.
            self.error = f"No se pudo usar el micrófono: {e}"
            return False
        self._fin = time.time() + duracion if duracion else None
        self._activo = True
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()
        return True

    def _bucle(self):
        try:
            while self._activo:
                x = self.fuente.leer()
                if x.size:
                    self.niveles.append(R.nivel_dba(x, self.fs, self.correccion))
                if self._fin and time.time() >= self._fin:
                    break
        except Exception as e:                      # noqa
            self.error = f"Se interrumpió la medición: {e}"
        finally:
            self._activo = False
            try:
                self.fuente.cerrar()
            except Exception:                       # noqa
                pass
            if EN_ANDROID:
                from jnius import detach
                detach()

    def ultimo(self):
        return self.niveles[-1] if self.niveles else None

    def resultado(self):
        r = R.resumen(self.niveles)
        r.update(R.evaluar(r["leq"]))
        r.update(calibrado=self.calibrado, fuente=self.nombre,
                 fecha=time.strftime("%Y-%m-%dT%H:%M"))
        return r

    def detener(self):
        self._activo = False
        if self._hilo and self._hilo is not threading.current_thread():
            self._hilo.join(timeout=1.0)


if __name__ == "__main__":
    print("Midiendo ruido 5 segundos con el micrófono de la laptop...")
    mic = Microfono()
    if not mic.iniciar(duracion=5):
        print(mic.error)
    else:
        while mic.activo:
            time.sleep(0.5)
            print(f"  {mic.ultimo()} dB(A)")
        r = mic.resultado()
        print(f"Leq = {r['leq']} dB(A)  (máx {r['lmax']}, mín {r['lmin']})  ->  {r['estado'].upper()}: {r['mensaje']}")
        print("(Valor aproximado: el micrófono todavía no está calibrado con un sonómetro.)")
