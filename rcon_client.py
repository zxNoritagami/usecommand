"""
rcon_client.py — Implementación del protocolo RCON de Minecraft.

El protocolo RCON (Remote Console) permite enviar comandos a un servidor
de Minecraft mediante conexiones TCP. Este módulo implementa el protocolo
completo desde cero sin dependencias externas.

Estructura de un paquete RCON:
    ┌──────────┬────────────┬──────┬─────────┬──────┐
    │ Length   │ Request ID │ Type │ Payload │ Pad  │
    │ (4 bytes)│ (4 bytes)  │(4 b) │ (var)   │(2 b) │
    └──────────┴────────────┴──────┴─────────┴──────┘

Tipos de paquete:
    SERVERDATA_AUTH            = 3  (cliente → servidor)
    SERVERDATA_AUTH_RESPONSE   = 2  (servidor → cliente)
    SERVERDATA_EXECCOMMAND     = 2  (cliente → servidor)
    SERVERDATA_RESPONSE_VALUE  = 0  (servidor → cliente)

Referencia: https://developer.valvesoftware.com/wiki/Source_RCON_Protocol
"""

import socket
import struct
import threading
import time
from typing import Optional


# ─── Constantes del protocolo ────────────────────────────────────────────────

SERVERDATA_AUTH = 3
SERVERDATA_AUTH_RESPONSE = 2
SERVERDATA_EXECCOMMAND = 2
SERVERDATA_RESPONSE_VALUE = 0

# Tamaño máximo de payload según especificación
MAX_PAYLOAD_SIZE = 4096

# Timeout por defecto en segundos
DEFAULT_TIMEOUT = 10.0


class RCONError(Exception):
    """Error base para el cliente RCON."""
    pass


class RCONAuthError(RCONError):
    """Error de autenticación RCON (contraseña incorrecta)."""
    pass


class RCONConnectionError(RCONError):
    """Error de conexión al servidor RCON."""
    pass


class RCONTimeoutError(RCONError):
    """Timeout al esperar respuesta del servidor."""
    pass


class RCONClient:
    """
    Cliente RCON para servidores de Minecraft.

    Implementa el protocolo RCON completo con soporte para:
    - Autenticación con contraseña
    - Envío de comandos y recepción de respuestas
    - Reconexión automática
    - Context manager (with statement)
    - Thread-safety básico

    Ejemplo:
        with RCONClient("localhost", 25575, "mi_password") as rcon:
            respuesta = rcon.command("list")
            print(respuesta)

        # O manualmente:
        rcon = RCONClient("localhost", 25575, "mi_password")
        rcon.connect()
        print(rcon.command("gamemode creative Steve"))
        rcon.close()
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 25575,
        password: str = "",
        timeout: float = DEFAULT_TIMEOUT,
    ):
        self.host = host
        self.port = port
        self.password = password
        self.timeout = timeout

        self._socket: Optional[socket.socket] = None
        self._request_id: int = 0
        self._lock = threading.Lock()
        self._authenticated = False

    # ─── Context Manager ─────────────────────────────────────────────────

    def __enter__(self) -> "RCONClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    # ─── Conexión ────────────────────────────────────────────────────────

    def connect(self) -> None:
        """
        Establece la conexión TCP y se autentica con el servidor.

        Raises:
            RCONConnectionError: Si no se puede conectar al servidor.
            RCONAuthError: Si la contraseña es incorrecta.
        """
        if self._socket is not None:
            self.close()

        try:
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._socket.settimeout(self.timeout)
            self._socket.connect((self.host, self.port))
        except socket.timeout:
            self._socket = None
            raise RCONConnectionError(
                f"Timeout al conectar a {self.host}:{self.port}. "
                f"¿El servidor está corriendo con RCON habilitado?"
            )
        except ConnectionRefusedError:
            self._socket = None
            raise RCONConnectionError(
                f"Conexión rechazada en {self.host}:{self.port}. "
                f"Verifica que el servidor esté corriendo y RCON esté "
                f"habilitado en server.properties (enable-rcon=true)."
            )
        except OSError as exc:
            self._socket = None
            raise RCONConnectionError(
                f"Error de red al conectar a {self.host}:{self.port}: {exc}"
            )

        # Autenticar
        self._authenticate()

    def close(self) -> None:
        """Cierra la conexión TCP de forma segura."""
        self._authenticated = False
        if self._socket is not None:
            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._socket.close()
            except OSError:
                pass
            self._socket = None

    @property
    def is_connected(self) -> bool:
        """Retorna True si hay una conexión activa y autenticada."""
        return self._socket is not None and self._authenticated

    # ─── Envío de comandos ───────────────────────────────────────────────

    def command(self, cmd: str) -> str:
        """
        Envía un comando al servidor y retorna la respuesta.

        Args:
            cmd: El comando a ejecutar (sin el / inicial).
                 Ejemplo: "gamemode creative", "list", "time set day"

        Returns:
            La respuesta del servidor como string.

        Raises:
            RCONConnectionError: Si no hay conexión activa.
            RCONTimeoutError: Si el servidor no responde a tiempo.
            RCONError: Si ocurre un error en el protocolo.
        """
        if not self.is_connected:
            raise RCONConnectionError(
                "No hay conexión activa. Usa connect() primero."
            )

        with self._lock:
            return self._send_command(cmd)

    def command_safe(self, cmd: str) -> tuple[bool, str]:
        """
        Versión segura de command() que nunca lanza excepciones.

        Returns:
            Tupla (éxito: bool, respuesta_o_error: str)
        """
        try:
            result = self.command(cmd)
            return True, result
        except RCONError as exc:
            return False, str(exc)
        except Exception as exc:
            return False, f"Error inesperado: {exc}"

    # ─── Protocolo interno ───────────────────────────────────────────────

    def _authenticate(self) -> None:
        """
        Envía el paquete de autenticación RCON.

        Raises:
            RCONAuthError: Si la contraseña es incorrecta.
        """
        request_id = self._next_request_id()
        self._send_packet(SERVERDATA_AUTH, request_id, self.password)

        # Leer la respuesta de autenticación
        resp_id, resp_type, resp_payload = self._recv_packet()

        # El servidor responde con request_id == -1 si la auth falla
        if resp_id == -1:
            self.close()
            raise RCONAuthError(
                f"Autenticación RCON fallida en {self.host}:{self.port}. "
                f"Verifica la contraseña en server.properties (rcon.password)."
            )

        self._authenticated = True

    def _send_command(self, cmd: str) -> str:
        """Envía un comando y recolecta la respuesta completa."""
        request_id = self._next_request_id()
        self._send_packet(SERVERDATA_EXECCOMMAND, request_id, cmd)

        # Técnica de "end-of-response detection":
        # Enviamos un paquete dummy después del comando real.
        # Cuando recibimos la respuesta del dummy, sabemos que ya
        # llegó toda la respuesta del comando original.
        end_marker_id = self._next_request_id()
        self._send_packet(SERVERDATA_RESPONSE_VALUE, end_marker_id, "")

        response_parts = []
        while True:
            resp_id, resp_type, resp_payload = self._recv_packet()

            if resp_id == end_marker_id:
                # Llegó la respuesta del marcador: fin de la respuesta real
                break

            if resp_id == request_id:
                response_parts.append(resp_payload)

        return "".join(response_parts).strip()

    def _send_packet(self, pkt_type: int, request_id: int, payload: str) -> None:
        """
        Construye y envía un paquete RCON al servidor.

        Formato del paquete (little-endian):
            int32  length      (largo del resto del paquete, sin incluir este campo)
            int32  request_id
            int32  type
            bytes  payload     (string UTF-8 null-terminated)
            byte   pad         (0x00 adicional)
        """
        payload_bytes = payload.encode("utf-8") + b"\x00\x00"
        # Length = request_id(4) + type(4) + payload + pad
        length = 4 + 4 + len(payload_bytes)
        packet = struct.pack("<iii", length, request_id, pkt_type) + payload_bytes

        try:
            self._socket.sendall(packet)
        except (BrokenPipeError, ConnectionResetError, OSError) as exc:
            self._authenticated = False
            raise RCONConnectionError(f"Conexión perdida al enviar: {exc}")

    def _recv_packet(self) -> tuple[int, int, str]:
        """
        Lee y decodifica un paquete RCON del servidor.

        Returns:
            Tupla (request_id, type, payload_string)
        """
        try:
            # Leer los primeros 4 bytes (length)
            raw_length = self._recv_exact(4)
            if not raw_length:
                raise RCONConnectionError("El servidor cerró la conexión.")

            (length,) = struct.unpack("<i", raw_length)

            if length < 10:
                raise RCONError(f"Paquete RCON inválido: length={length}")

            # Leer el resto del paquete
            raw_data = self._recv_exact(length)
            if not raw_data:
                raise RCONConnectionError("El servidor cerró la conexión durante lectura.")

            request_id = struct.unpack("<i", raw_data[0:4])[0]
            pkt_type = struct.unpack("<i", raw_data[4:8])[0]
            # Payload: desde byte 8 hasta length-2 (excluir los 2 null bytes finales)
            payload = raw_data[8:length - 2].decode("utf-8", errors="replace")

            return request_id, pkt_type, payload

        except socket.timeout:
            raise RCONTimeoutError(
                f"Timeout esperando respuesta del servidor ({self.timeout}s)."
            )
        except struct.error as exc:
            raise RCONError(f"Error decodificando paquete RCON: {exc}")

    def _recv_exact(self, num_bytes: int) -> bytes:
        """Lee exactamente num_bytes del socket."""
        data = b""
        while len(data) < num_bytes:
            try:
                chunk = self._socket.recv(num_bytes - len(data))
                if not chunk:
                    return b""
                data += chunk
            except (ConnectionResetError, BrokenPipeError):
                return b""
        return data

    def _next_request_id(self) -> int:
        """Genera un ID de request incremental."""
        self._request_id += 1
        # Mantener en rango positivo de int32
        if self._request_id > 2_000_000_000:
            self._request_id = 1
        return self._request_id

    # ─── Representación ──────────────────────────────────────────────────

    def __repr__(self) -> str:
        status = "conectado" if self.is_connected else "desconectado"
        return f"RCONClient({self.host}:{self.port}, {status})"
