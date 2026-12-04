"""Reintentos con backoff: el módulo que llaman los demás."""

import time


def esperar(delay_s):
    time.sleep(delay_s)


def tiempo_transcurrido_ms(inicio_s):
    return time.monotonic() - inicio_s  # esperado: UL005


def backoff(intento, base_ms=100):
    return base_ms * 2**intento
