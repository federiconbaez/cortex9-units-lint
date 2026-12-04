"""Cliente HTTP con timeouts y reintentos."""

import math
import time
from datetime import timedelta

import requests

from servicio.reintentos import backoff, esperar


class Cliente:
    def __init__(self, timeout_s, reintentos=3):
        self.timeout_s = timeout_s
        self.reintentos = reintentos
        self.limite_ms = timeout_s  # esperado: UL003

    def pedir(self, url, timeout_ms):
        deadline = time.time() + timeout_ms  # esperado: UL001
        respuesta = requests.get(url, timeout=timeout_ms)  # esperado: UL004
        for intento in range(self.reintentos):
            espera_ms = backoff(intento)
            esperar(espera_ms)  # esperado: UL004
            time.sleep(espera_ms)  # esperado: UL004
        return respuesta, deadline

    def vencido(self, inicio_ns, presupuesto_ms):
        transcurrido = time.monotonic_ns() - inicio_ns
        return transcurrido > presupuesto_ms  # esperado: UL001

    def ventana(self, intervalo_ms):
        return timedelta(seconds=intervalo_ms)  # esperado: UL004


def subir(tam_bytes, limite_kib):
    if tam_bytes > limite_kib:  # esperado: UL001
        raise ValueError("archivo grande")
    return tam_bytes


def costo(payload_bytes, espera_s):
    return payload_bytes + espera_s  # esperado: UL002


def acumular(muestras):
    total_s = 0.0
    for muestra_ms in muestras:
        total_s += muestra_ms  # esperado: UL001
    return total_s


def convertir(timeout_s):
    timeout_ms = timeout_s / 1000  # esperado: UL003
    return timeout_ms


def rumbo(angulo_deg, poll_ms, espera_max_s):
    x = math.sin(angulo_deg)  # esperado: UL004
    y = math.radians(math.atan2(1.0, x))  # esperado: UL004
    paso = min(poll_ms, espera_max_s)  # esperado: UL001
    return x, y, paso
