"""Gemeinde-Übersetzer – Backend.

Netzwerk: IPv4-Adressen zuerst probieren. In manchen (Gemeinde-)Netzen ist IPv6 nur halb eingerichtet: Die Namen
liefern IPv6-Adressen, aber Verbindungen dorthin hängen bis zum Zeitlimit. Browser und curl merken das sofort
(„Happy Eyeballs“), Python nicht – dann dauerte eine Liedersuche Minuten. IPv6 bleibt als zweite Wahl erhalten.
"""
import socket

_getaddrinfo = socket.getaddrinfo


def _ipv4_zuerst(*args, **kwargs):
    return sorted(_getaddrinfo(*args, **kwargs), key=lambda a: a[0] != socket.AF_INET)


socket.getaddrinfo = _ipv4_zuerst
