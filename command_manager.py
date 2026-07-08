"""
command_manager.py — Orquestador de comandos para Minecraft.

Combina la detección de servidores (ServerDetector) con el cliente RCON
(RCONClient) para proporcionar una interfaz simple:

    mgr = CommandManager()
    mgr.auto_connect()                              # Detecta y conecta
    mgr.console("gamemode creative Steve")           # CommandConsole
    mgr.player("Steve", "gamemode creative")         # CommandPlayer
    mgr.player("Steve", "give diamond 64")           # CommandPlayer

Modos de ejecución:
  - CommandConsole: Envía el comando tal cual al servidor.
  - CommandPlayer: Envía el comando contextualizándolo a un jugador
                   (usa /execute as <player> run <command>).
"""

import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from usecommand.rcon_client import (
    RCONClient,
    RCONAuthError,
    RCONConnectionError,
    RCONError,
    RCONTimeoutError,
)
from usecommand.server_detector import ServerDetector, ServerInfo


@dataclass
class CommandResult:
    """Resultado de la ejecución de un comando."""

    command: str
    response: str
    success: bool
    mode: str  # "console" o "player"
    player: str = ""
    timestamp: str = ""
    execution_time_ms: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def __str__(self) -> str:
        icon = "✅" if self.success else "❌"
        mode_str = f"[{self.mode.upper()}]"
        if self.player:
            mode_str += f" ({self.player})"
        return f"{icon} {mode_str} /{self.command} → {self.response}"


class CommandManager:
    """
    Gestiona la ejecución de comandos en servidores de Minecraft.

    Proporciona dos interfaces principales:
      - console(command): Ejecuta un comando en la consola del servidor.
      - player(name, command): Ejecuta un comando como si fuera un jugador.

    Features:
      - Auto-detección de servidores en localhost
      - Historial de comandos ejecutados
      - Reconexión automática si se pierde la conexión
      - Validación básica de comandos

    Ejemplo:
        mgr = CommandManager()
        mgr.auto_connect()

        # CommandConsole
        print(mgr.console("list"))
        print(mgr.console("time set day"))

        # CommandPlayer
        print(mgr.player("Steve", "gamemode creative"))
        print(mgr.player("Steve", "give minecraft:diamond 64"))
    """

    def __init__(self):
        self._rcon: Optional[RCONClient] = None
        self._server_info: Optional[ServerInfo] = None
        self._detector = ServerDetector()
        self._history: List[CommandResult] = []
        self._connected = False

    # ─── Conexión ────────────────────────────────────────────────────────

    def auto_connect(self) -> ServerInfo:
        """
        Detecta automáticamente un servidor de Minecraft en localhost y se conecta.

        Estrategia:
          1. Buscar servidores corriendo con RCON habilitado.
          2. Si hay uno solo, conectar directamente.
          3. Si hay múltiples, conectar al primero con RCON activo.
          4. Si no hay ninguno, lanzar error descriptivo.

        Returns:
            ServerInfo del servidor al que se conectó.

        Raises:
            RCONConnectionError: Si no se puede conectar a ningún servidor.
        """
        servers = self._detector.detect_servers()

        if not servers:
            raise RCONConnectionError(
                "No se detectó ningún servidor de Minecraft en localhost.\n"
                "Asegúrate de que:\n"
                "  1. El servidor está corriendo.\n"
                "  2. server.properties tiene enable-rcon=true\n"
                "  3. Reiniciaste el servidor después de habilitar RCON.\n"
                "\nTambién puedes conectar manualmente con:\n"
                "  mgr.connect('localhost', 25575, 'tu_password')"
            )

        # Filtrar servidores con RCON habilitado y online
        rcon_servers = [s for s in servers if s.rcon_enabled and s.online]

        if not rcon_servers:
            # Intentar con cualquier servidor que tenga RCON configurado
            rcon_servers = [s for s in servers if s.rcon_enabled]

        if not rcon_servers:
            # No hay RCON en ninguno
            dirs = "\n".join(f"  - {s.directory}" for s in servers)
            raise RCONConnectionError(
                f"Se encontraron {len(servers)} servidor(es) pero ninguno tiene RCON habilitado:\n"
                f"{dirs}\n\n"
                f"Habilita RCON en server.properties:\n"
                f"  enable-rcon=true\n"
                f"  rcon.port=25575\n"
                f"  rcon.password=tu_password\n"
                f"\nLuego reinicia el servidor."
            )

        # Intentar conectar al primer servidor disponible
        last_error = None
        for srv in rcon_servers:
            try:
                self.connect(srv.host, srv.rcon_port, srv.rcon_password)
                self._server_info = srv
                return srv
            except RCONError as exc:
                last_error = exc
                continue

        raise RCONConnectionError(
            f"No se pudo conectar a ningún servidor RCON:\n{last_error}"
        )

    def connect(
        self,
        host: str = "localhost",
        port: int = 25575,
        password: str = "",
    ) -> None:
        """
        Conexión manual a un servidor RCON.

        Args:
            host: Dirección del servidor.
            port: Puerto RCON.
            password: Contraseña RCON.
        """
        self.disconnect()

        self._rcon = RCONClient(host, port, password)
        self._rcon.connect()
        self._connected = True

        # Crear ServerInfo básico si no se auto-detectó
        if self._server_info is None:
            self._server_info = ServerInfo(
                host=host,
                rcon_port=port,
                rcon_password=password,
                rcon_enabled=True,
                online=True,
            )

    def connect_from_properties(self, props_path: str) -> ServerInfo:
        """
        Conecta a un servidor leyendo su server.properties.

        Args:
            props_path: Ruta al archivo server.properties.

        Returns:
            ServerInfo del servidor conectado.
        """
        srv = self._detector.parse_server_properties(props_path)

        if not srv.rcon_enabled:
            raise RCONConnectionError(
                f"RCON no está habilitado en {props_path}.\n"
                "Añade o modifica estas líneas:\n"
                "  enable-rcon=true\n"
                "  rcon.port=25575\n"
                "  rcon.password=tu_password"
            )

        self.connect(srv.host, srv.rcon_port, srv.rcon_password)
        self._server_info = srv
        return srv

    def disconnect(self) -> None:
        """Desconecta del servidor RCON actual."""
        if self._rcon is not None:
            self._rcon.close()
            self._rcon = None
        self._connected = False
        self._server_info = None

    @property
    def is_connected(self) -> bool:
        """True si hay una conexión RCON activa."""
        return self._rcon is not None and self._rcon.is_connected

    @property
    def server(self) -> Optional[ServerInfo]:
        """Información del servidor conectado."""
        return self._server_info

    # ─── Ejecución de Comandos ───────────────────────────────────────────

    def console(self, command: str) -> CommandResult:
        """
        CommandConsole — Ejecuta un comando directamente en la consola del servidor.

        El comando se envía tal cual al servidor, como si lo escribieras en la
        consola del servidor directamente.

        Args:
            command: Comando a ejecutar (sin / inicial).
                     Ejemplos: "list", "gamemode creative Steve",
                               "ban BadPlayer", "whitelist add Friend"

        Returns:
            CommandResult con la respuesta del servidor.
        """
        command = self._clean_command(command)
        self._ensure_connected()

        start = time.perf_counter()
        try:
            response = self._rcon.command(command)
            elapsed = (time.perf_counter() - start) * 1000

            result = CommandResult(
                command=command,
                response=response or "(Sin respuesta)",
                success=True,
                mode="console",
                execution_time_ms=elapsed,
            )
        except RCONError as exc:
            elapsed = (time.perf_counter() - start) * 1000
            result = CommandResult(
                command=command,
                response=str(exc),
                success=False,
                mode="console",
                execution_time_ms=elapsed,
            )

        self._history.append(result)
        return result

    def player(self, player_name: str, command: str, use_sudo: bool = False) -> CommandResult:
        """
        CommandPlayer — Ejecuta un comando como si lo escribiera un jugador.

        Por defecto usa `/execute as <player> run <command>`.
        Si `use_sudo` es True, usa `/sudo <player> <command>` (requiere plugin como Essentials).

        Args:
            player_name: Nombre del jugador.
            command: Comando a ejecutar.
            use_sudo: Si es True, ignora las reglas estrictas de vanilla y usa sudo.
        """
        command = self._clean_command(command)
        player_name = player_name.strip()

        if not player_name:
            return CommandResult(
                command=command,
                response="Error: nombre de jugador vacío.",
                success=False,
                mode="player",
            )

        if use_sudo:
            full_command = f"sudo {player_name} {command}"
        else:
            full_command = f"execute as {player_name} run {command}"

        self._ensure_connected()

        start = time.perf_counter()
        try:
            response = self._rcon.command(full_command)
            elapsed = (time.perf_counter() - start) * 1000

            result = CommandResult(
                command=command,
                response=response or "(Sin respuesta)",
                success=True,
                mode="player",
                player=player_name,
                execution_time_ms=elapsed,
            )
        except RCONError as exc:
            elapsed = (time.perf_counter() - start) * 1000
            result = CommandResult(
                command=command,
                response=str(exc),
                success=False,
                mode="player",
                player=player_name,
                execution_time_ms=elapsed,
            )

        self._history.append(result)
        return result

    # ─── Comandos de utilidad ────────────────────────────────────────────

    def list_players(self) -> CommandResult:
        """Obtiene la lista de jugadores conectados."""
        return self.console("list")

    def say(self, message: str) -> CommandResult:
        """Envía un mensaje al chat del servidor."""
        return self.console(f"say {message}")

    def tell(self, player: str, message: str) -> CommandResult:
        """Envía un mensaje privado a un jugador."""
        return self.console(f"tell {player} {message}")

    def gamemode(self, player: str, mode: str) -> CommandResult:
        """Cambia el modo de juego de un jugador."""
        return self.console(f"gamemode {mode} {player}")

    def teleport(self, player: str, x: int, y: int, z: int) -> CommandResult:
        """Teletransporta a un jugador a coordenadas específicas."""
        return self.console(f"tp {player} {x} {y} {z}")

    def give(self, player: str, item: str, amount: int = 1) -> CommandResult:
        """Da un item a un jugador."""
        return self.console(f"give {player} {item} {amount}")

    def time_set(self, value: str) -> CommandResult:
        """Establece la hora del mundo (day, night, noon, midnight, o ticks)."""
        return self.console(f"time set {value}")

    def weather(self, weather_type: str) -> CommandResult:
        """Cambia el clima (clear, rain, thunder)."""
        return self.console(f"weather {weather_type}")

    def op(self, player: str) -> CommandResult:
        """Da permisos de operador a un jugador."""
        return self.console(f"op {player}")

    def deop(self, player: str) -> CommandResult:
        """Quita permisos de operador a un jugador."""
        return self.console(f"deop {player}")

    def kick(self, player: str, reason: str = "") -> CommandResult:
        """Expulsa a un jugador del servidor."""
        cmd = f"kick {player}"
        if reason:
            cmd += f" {reason}"
        return self.console(cmd)

    def ban(self, player: str, reason: str = "") -> CommandResult:
        """Banea a un jugador del servidor."""
        cmd = f"ban {player}"
        if reason:
            cmd += f" {reason}"
        return self.console(cmd)

    def chat_as_player(self, player_name: str, message: str, use_tellraw: bool = False) -> CommandResult:
        """
        Envia un mensaje al chat como si lo hubiera escrito un jugador.

        Por defecto usa /sudo <jugador> c:<mensaje> (EssentialsX) que envia
        un mensaje de chat real detectado por otros plugins (Shopkeepers, etc).

        Si use_tellraw=True, usa /tellraw (solo visual, no detectado por plugins).
        """
        if use_tellraw:
            import json
            tellraw_json = json.dumps([
                "",
                {"text": "<", "color": "dark_gray"},
                {"text": player_name, "color": "white"},
                {"text": "> ", "color": "dark_gray"},
                {"text": message, "color": "white"},
            ])
            return self.console(f"tellraw @a {tellraw_json}")
        else:
            return self.console(f"sudo {player_name} c:{message}")

    def seed(self) -> CommandResult:
        """Obtiene la seed del mundo."""
        return self.console("seed")

    # ─── Descubrimiento de comandos ──────────────────────────────────────

    def discover_commands(self) -> List[str]:
        """
        Descubre todos los comandos disponibles en el servidor.

        Consulta el sistema de ayuda del servidor (comando '?') para obtener
        la lista completa de comandos registrados.

        Returns:
            Lista de nombres de comandos disponibles.
        """
        self._ensure_connected()
        
        # Obtener pagina 1 para contar el total
        result = self._rcon.command("? 1")
        total_pages = 1
        for line in result.split("\n"):
            if "Index (" in line and "/" in line:
                try:
                    total_pages = int(line.split("/")[1].split(")")[0])
                except (ValueError, IndexError):
                    pass
                break

        commands = []
        # Limitar a 10 paginas maximo para no saturar
        max_pages = min(total_pages, 10)
        for page in range(1, max_pages + 1):
            try:
                page_result = self._rcon.command(f"? {page}")
                for line in page_result.split("\n"):
                    line = line.strip()
                    # Extraer nombre de comando: formato "§6Nombre: §f..."
                    if "\u00a76" in line and ":" in line:
                        # Limpiar codigos de color
                        clean = re.sub(r'\u00a7.', '', line)
                        if ":" in clean:
                            cmd_name = clean.split(":")[0].strip()
                            if cmd_name and not cmd_name.startswith("\u00a7"):
                                commands.append(cmd_name.lower())
            except Exception:
                pass  # Pagina no disponible

        return sorted(set(commands))

    def get_command_help(self, command: str) -> str:
        """
        Obtiene la ayuda detallada de un comando especifico.

        Args:
            command: Nombre del comando.

        Returns:
            Texto de ayuda del comando.
        """
        self._ensure_connected()
        return self._rcon.command(f"? {command}")

    def difficulty(self, level: str) -> CommandResult:
        """Cambia la dificultad (peaceful, easy, normal, hard)."""
        return self.console(f"difficulty {level}")

    # ─── Historial ───────────────────────────────────────────────────────

    @property
    def history(self) -> List[CommandResult]:
        """Retorna el historial de comandos ejecutados."""
        return list(self._history)

    def clear_history(self) -> None:
        """Limpia el historial de comandos."""
        self._history.clear()

    # ─── Detección ───────────────────────────────────────────────────────

    def detect_servers(self) -> List[ServerInfo]:
        """Retorna la lista de servidores detectados en localhost."""
        return self._detector.detect_servers()

    # ─── Internos ────────────────────────────────────────────────────────

    def _ensure_connected(self) -> None:
        """Verifica la conexión y reconecta si es necesario."""
        if not self.is_connected:
            if self._server_info and self._server_info.rcon_enabled:
                # Intentar reconexión automática
                try:
                    self.connect(
                        self._server_info.host,
                        self._server_info.rcon_port,
                        self._server_info.rcon_password,
                    )
                    return
                except RCONError:
                    pass

            raise RCONConnectionError(
                "No hay conexión RCON activa. Usa auto_connect() o connect() primero."
            )

    @staticmethod
    def _clean_command(command: str) -> str:
        """Limpia un comando (remueve / inicial si existe, espacios extra)."""
        command = command.strip()
        if command.startswith("/"):
            command = command[1:]
        return command

    # ─── Representación ──────────────────────────────────────────────────

    def __repr__(self) -> str:
        if self.is_connected and self._server_info:
            return (
                f"CommandManager(connected={self._server_info.host}:"
                f"{self._server_info.rcon_port})"
            )
        return "CommandManager(disconnected)"

    def __del__(self):
        """Cleanup: cerrar conexión al destruir."""
        try:
            self.disconnect()
        except Exception:
            pass
