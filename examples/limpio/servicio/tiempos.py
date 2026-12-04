"""Conversiones correctas, constantes con nombre y retornos inferidos."""

import time
from datetime import timedelta
from typing import Annotated

MS_POR_S = 1000
SEGUNDOS_POR_MINUTO = 60


def a_ms(valor_s):
    return valor_s * MS_POR_S


def ahora_ms():
    return time.time() * 1000


def transcurrido(inicio_s):
    return time.monotonic() - inicio_s


def dormir_ms(espera_ms):
    time.sleep(espera_ms / 1000)


def ventana(intervalo_ms, minutos):
    return timedelta(milliseconds=intervalo_ms) + timedelta(minutes=minutos)


def presupuesto(total_mins) -> Annotated[float, "unit:s"]:
    return total_mins * SEGUNDOS_POR_MINUTO


def nanos(inicio_ns):
    fin = time.perf_counter_ns()
    delta_ms = (fin - inicio_ns) / 1_000_000
    return delta_ms


def tardanza(deadline_s):  # unit: return=ms
    restante = deadline_s - time.monotonic()
    return max(restante, 0) * 1000
