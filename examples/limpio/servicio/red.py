"""Cliente con timeouts bien convertidos, tasas y tamaños."""

import math
import os
import socket
import subprocess

import requests

from servicio.tiempos import a_ms, ahora_ms, dormir_ms, transcurrido


class Descarga:
    def __init__(self, timeout_ms=5000, tasa_bytes_per_s=1_000_000):
        self.timeout_ms = timeout_ms
        self.tasa_bytes_per_s = tasa_bytes_per_s
        self.intentos = 0
        self.limite = 30  # unit: s

    def bajar(self, url, inicio_s):
        respuesta = requests.get(url, timeout=self.timeout_ms / 1000)
        espera_ms = a_ms(transcurrido(inicio_s))
        if espera_ms > self.timeout_ms:
            dormir_ms(espera_ms - self.timeout_ms)
        self.intentos += 1
        return respuesta

    def eta_s(self, faltan_bytes):
        return faltan_bytes / self.tasa_bytes_per_s

    def bytes_en(self, duracion_s):
        return self.tasa_bytes_per_s * duracion_s

    def vencido(self, inicio_ms):
        return ahora_ms() - inicio_ms > self.timeout_ms or self.limite < 0


def bloque(tam_kib, archivo):
    tam_bytes = tam_kib * 1024
    real_bytes = os.path.getsize(archivo)
    bits = real_bytes * 8
    return real_bytes <= tam_bytes, bits


def conectar(host, timeout_ms):
    s = socket.create_connection((host, 80), timeout_ms / 1000)
    s.settimeout(timeout_ms / 1000)
    subprocess.run(["true"], timeout=timeout_ms / 1000, check=False)
    return s


def rumbo(rumbo_deg, otro_rad):
    x = math.sin(math.radians(rumbo_deg))
    y = math.cos(otro_rad)
    vuelta_deg = math.degrees(math.atan2(y, x))
    return (vuelta_deg + 360) % 360


def promedio(muestras_ms):
    total = 0
    for m in muestras_ms:
        total += m
    return total / max(len(muestras_ms), 1)


def ramas(rapido, base_ms):
    if rapido:
        espera = base_ms
    else:
        espera = base_ms * 3
    return espera + 10


def mezcla(flag, a_ms, b_s):
    valor = a_ms if flag else b_s
    return valor * 2


def proporcion(hecho_bytes, total_bytes):
    return hecho_bytes / total_bytes


def reloj(inicio_s, duracion_mins):
    fin_s = inicio_s + duracion_mins * 60
    return fin_s


def jitter(espera_s, factor):
    return espera_s * factor + espera_s / 2


def suprimido(intervalo_ms, espera_s):
    return intervalo_ms + espera_s  # noqa: UL001
