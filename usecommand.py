"""
usecommand.py — CLI interactiva para UseCommand.

Modos de uso:
  python -m usecommand                         # Modo interactivo (shell REPL)
  python -m usecommand detect                  # Detectar servidores
  python -m usecommand console "list"          # Ejecutar un comando en consola
   python -m usecommand player <jugador> "gamemode creative"  # Comando como jugador
  python -m usecommand connect --port 25575 --password xxx

Nota: Usa solo caracteres ASCII para compatibilidad con Windows cp1252.

Modo interactivo (shell):
  UseCommand> console list
   UseCommand> player <jugador> gamemode creative
  UseCommand> detect
  UseCommand> history
  UseCommand> help
  UseCommand> exit
"""

import io
import os
import re
import sys
import shlex
import argparse
from pathlib import Path
from typing import List, Optional

from usecommand.config import ConfigManager

# Forzar UTF-8 en stdout/stderr para evitar errores de encoding en Windows
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    except Exception:
        pass

from usecommand.rcon_client import RCONError, RCONConnectionError, RCONAuthError
from usecommand.server_detector import ServerDetector, ServerInfo
from usecommand.command_manager import CommandManager, CommandResult


# ─── Colores ANSI ────────────────────────────────────────────────────────────

class Colors:
    """Colores ANSI para la terminal."""

    # Habilitar ANSI en Windows
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        except Exception:
            pass

    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    ITALIC = "\033[3m"
    UNDERLINE = "\033[4m"

    # Colores
    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"

    # Colores brillantes
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"

    # Fondos
    BG_RED = "\033[41m"
    BG_GREEN = "\033[42m"
    BG_BLUE = "\033[44m"
    BG_MAGENTA = "\033[45m"
    BG_CYAN = "\033[46m"
    BG_DARK = "\033[48;5;236m"

    @staticmethod
    def strip(text: str) -> str:
        """Remueve secuencias ANSI de un texto."""
        import re
        return re.sub(r'\033\[[0-9;]*m', '', text)


C = Colors


# ─── Funciones de impresión ──────────────────────────────────────────────────

def print_banner():
    """Imprime el banner de UseCommand."""
    banner = f"""
{C.BRIGHT_CYAN}{C.BOLD}
  ██╗   ██╗███████╗███████╗ ██████╗ ██████╗ ███╗   ███╗███╗   ███╗ █████╗ ███╗   ██╗██████╗
  ██║   ██║██╔════╝██╔════╝██╔════╝██╔═══██╗████╗ ████║████╗ ████║██╔══██╗████╗  ██║██╔══██╗
  ██║   ██║███████╗█████╗  ██║     ██║   ██║██╔████╔██║██╔████╔██║███████║██╔██╗ ██║██║  ██║
  ██║   ██║╚════██║██╔══╝  ██║     ██║   ██║██║╚██╔╝██║██║╚██╔╝██║██╔══██║██║╚██╗██║██║  ██║
  ╚██████╔╝███████║███████╗╚██████╗╚██████╔╝██║ ╚═╝ ██║██║ ╚═╝ ██║██║  ██║██║ ╚████║██████╔╝
   ╚═════╝ ╚══════╝╚══════╝ ╚═════╝ ╚═════╝╚═╝     ╚═╝╚═╝     ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝╚═════╝
{C.RESET}
  {C.DIM}Minecraft Command Tool v1.0.0{C.RESET}
  {C.DIM}Envía comandos a tu servidor de Minecraft via RCON{C.RESET}
"""
    print(banner)


def print_help():
    """Imprime la ayuda del modo interactivo."""
    help_text = f"""
  {C.BRIGHT_CYAN}{C.BOLD}═══ COMANDOS DISPONIBLES ═══{C.RESET}

  {C.BRIGHT_GREEN}Ejecución de comandos:{C.RESET}
    {C.BRIGHT_WHITE}console{C.RESET} {C.DIM}<comando>{C.RESET}           Ejecuta un comando en la consola del servidor
    {C.BRIGHT_WHITE}player{C.RESET} {C.DIM}<nombre> <comando>{C.RESET}   Ejecuta un comando como un jugador específico
    {C.BRIGHT_WHITE}/{C.RESET}{C.DIM}<comando>{C.RESET}                   Atajo: equivale a 'console <comando>'

  {C.BRIGHT_GREEN}Conexión:{C.RESET}
    {C.BRIGHT_WHITE}connect{C.RESET} {C.DIM}[host] [port] [pass]{C.RESET} Conecta a un servidor RCON manualmente
    {C.BRIGHT_WHITE}auto{C.RESET}                         Auto-detecta y conecta al servidor
    {C.BRIGHT_WHITE}detect{C.RESET}                       Lista servidores de Minecraft detectados
    {C.BRIGHT_WHITE}disconnect{C.RESET}                   Desconecta del servidor actual
    {C.BRIGHT_WHITE}status{C.RESET}                       Muestra estado de la conexión actual
    {C.BRIGHT_WHITE}properties{C.RESET} {C.DIM}<ruta>{C.RESET}            Conecta usando un server.properties

  {C.BRIGHT_GREEN}Atajos de comandos comunes:{C.RESET}
    {C.BRIGHT_WHITE}list{C.RESET}                         Lista jugadores conectados
    {C.BRIGHT_WHITE}say{C.RESET} {C.DIM}<mensaje>{C.RESET}                Envía un mensaje al chat
    {C.BRIGHT_WHITE}gamemode{C.RESET} {C.DIM}<player> <mode>{C.RESET}     Cambia modo de juego
    {C.BRIGHT_WHITE}tp{C.RESET} {C.DIM}<player> <x> <y> <z>{C.RESET}     Teletransporta a un jugador
    {C.BRIGHT_WHITE}give{C.RESET} {C.DIM}<player> <item> [n]{C.RESET}     Da un item a un jugador
    {C.BRIGHT_WHITE}time{C.RESET} {C.DIM}<value>{C.RESET}                 Establece la hora (day/night/noon)
    {C.BRIGHT_WHITE}weather{C.RESET} {C.DIM}<type>{C.RESET}               Cambia el clima (clear/rain/thunder)
    {C.BRIGHT_WHITE}kick{C.RESET} {C.DIM}<player> [razón]{C.RESET}        Expulsa a un jugador
    {C.BRIGHT_WHITE}ban{C.RESET} {C.DIM}<player> [razón]{C.RESET}         Banea a un jugador
    {C.BRIGHT_WHITE}op{C.RESET} {C.DIM}<player>{C.RESET}                  Da permisos de operador
    {C.BRIGHT_WHITE}deop{C.RESET} {C.DIM}<player>{C.RESET}                Quita permisos de operador

  {C.BRIGHT_GREEN}Chat como jugador:{C.RESET}
    {C.BRIGHT_WHITE}chat{C.RESET} {C.DIM}<jugador> <mensaje>{C.RESET}  Envia mensaje al chat como si el jugador lo escribiera

  {C.BRIGHT_GREEN}Otros:{C.RESET}
    {C.BRIGHT_WHITE}history{C.RESET}                      Muestra historial de comandos
    {C.BRIGHT_WHITE}clear{C.RESET}                        Limpia la pantalla
    {C.BRIGHT_WHITE}help{C.RESET}                         Muestra esta ayuda
    {C.BRIGHT_WHITE}exit{C.RESET} / {C.BRIGHT_WHITE}quit{C.RESET}                  Sale del programa
"""
    print(help_text)


def print_result(result: CommandResult, raw: bool = False):
    """Imprime un resultado de comando con formato bonito.

    Si raw=True, solo imprime la respuesta cruda del servidor, sin formato.
    """
    if raw:
        if result.response and result.response != "(Sin respuesta)":
            print(result.response)
        return

    if result.success:
        icon = f"{C.BRIGHT_GREEN}✔{C.RESET}"
        response_color = C.WHITE
    else:
        icon = f"{C.BRIGHT_RED}✘{C.RESET}"
        response_color = C.BRIGHT_RED

    mode_badge = ""
    if result.mode == "console":
        mode_badge = f"{C.BG_DARK}{C.BRIGHT_CYAN} CONSOLE {C.RESET}"
    elif result.mode == "player":
        mode_badge = f"{C.BG_DARK}{C.BRIGHT_MAGENTA} PLAYER:{result.player} {C.RESET}"

    time_str = f"{C.DIM}({result.execution_time_ms:.0f}ms){C.RESET}"

    print(f"  {icon} {mode_badge} {C.DIM}/{C.RESET}{C.BRIGHT_WHITE}{result.command}{C.RESET} {time_str}")
    if result.response and result.response != "(Sin respuesta)":
        # Respuesta cruda primero (sin indentar, sin colores)
        print(result.response)
    print()


def print_server_info(srv: ServerInfo, index: int = 0):
    """Imprime información de un servidor detectado."""
    status = f"{C.BRIGHT_GREEN}● ONLINE{C.RESET}" if srv.online else f"{C.BRIGHT_RED}● OFFLINE{C.RESET}"
    rcon_status = (
        f"{C.BRIGHT_GREEN}habilitado{C.RESET} (:{srv.rcon_port})"
        if srv.rcon_enabled
        else f"{C.BRIGHT_RED}deshabilitado{C.RESET}"
    )

    print(f"""
  {C.BRIGHT_CYAN}{C.BOLD}[{index + 1}]{C.RESET} {C.BRIGHT_WHITE}{srv.name}{C.RESET}  {status}
      {C.DIM}Directorio:{C.RESET}  {srv.directory}
      {C.DIM}Puerto:{C.RESET}      {srv.server_port}
      {C.DIM}RCON:{C.RESET}        {rcon_status}
      {C.DIM}MOTD:{C.RESET}        {srv.motd}
      {C.DIM}PID:{C.RESET}         {srv.pid if srv.pid else 'N/A'}
""")


def print_error(message: str):
    """Imprime un mensaje de error."""
    print(f"\n  {C.BRIGHT_RED}✘ Error:{C.RESET} {message}\n")


def print_success(message: str):
    """Imprime un mensaje de éxito."""
    print(f"\n  {C.BRIGHT_GREEN}✔{C.RESET} {message}\n")


def print_info(message: str):
    """Imprime un mensaje informativo."""
    print(f"  {C.BRIGHT_CYAN}ℹ{C.RESET} {message}")


def print_warning(message: str):
    """Imprime un mensaje de advertencia."""
    print(f"  {C.BRIGHT_YELLOW}⚠{C.RESET} {message}")


# ─── Shell Interactivo ───────────────────────────────────────────────────────

class UseCommandShell:
    """Shell interactivo de UseCommand."""

    # Atajos de comandos MC que se envian directamente como console
    DIRECT_COMMANDS = {
        "list", "say", "tell", "msg", "gamemode", "tp", "teleport",
        "give", "time", "weather", "kick", "ban", "pardon", "op",
        "deop", "whitelist", "seed", "difficulty", "effect", "enchant",
        "kill", "summon", "setblock", "fill", "clear", "xp",
        "experience", "gamerule", "scoreboard", "title", "bossbar",
        "execute", "data", "function", "schedule", "stop",
    }

    # Comandos internos del shell
    SHELL_COMMANDS = {
        "console", "player", "chat", "connect", "auto", "detect",
        "disconnect", "status", "properties", "history", "clear",
        "help", "exit", "quit", "discover", "discover2", "setup",
    }

    def __init__(self, mgr: CommandManager):
        self.mgr = mgr
        self._discovered_commands: List[str] = []
        self._setup_readline()

    def _setup_readline(self):
        """Configura tabulacion con readline."""
        try:
            import readline
            readline.set_completer(self._completer)
            readline.set_completer_delims(" \t\n")
            readline.parse_and_bind("tab: complete")
        except (ImportError, ModuleNotFoundError):
            pass  # readline no disponible (Windows sin pyreadline)

    def _completer(self, text: str, state: int) -> Optional[str]:
        """Completer para tabulacion: comandos MC + comandos shell."""
        # Obtener el buffer completo de entrada
        try:
            import readline
            buffer = readline.get_line_buffer()
        except (ImportError, ModuleNotFoundError):
            return None

        words = buffer.split()
        
        # Si es la primera palabra, completar comandos shell + MC
        if len(words) == 0 or (len(words) == 1 and not buffer.endswith(" ")):
            options = sorted(self.SHELL_COMMANDS | self.DIRECT_COMMANDS | set(self._discovered_commands))
        else:
            # Para args del comando, intentar descubrir subcomandos
            cmd = words[0]
            if cmd in ("console",):
                # Completar comandos MC
                options = sorted(set(self._discovered_commands) | self.DIRECT_COMMANDS)
            elif cmd == "chat":
                # Completar nombres de jugador (placeholder)
                options = []
            else:
                options = list(self.DIRECT_COMMANDS)

        # Filtrar por el texto ingresado
        matches = [opt for opt in options if opt.startswith(text.lower())]
        if state < len(matches):
            return matches[state]
        return None

    def run(self):
        """Ejecuta el loop del shell interactivo."""
        print_banner()

        # Intentar auto-conexión al inicio
        print_info("Buscando servidores de Minecraft en localhost...")
        try:
            srv = self.mgr.auto_connect()
            print_success(
                f"Conectado a {C.BRIGHT_WHITE}{srv.name}{C.RESET} "
                f"({srv.host}:{srv.rcon_port})"
            )
        except RCONError as exc:
            print_warning(f"No se pudo conectar automáticamente: {exc}")

            # Si no hay configuración previa, ofrecer el wizard
            cfg = ConfigManager()
            player = cfg.get("player.name", "")
            srv_pass = cfg.get("server.password", "")
            props = cfg.get("server.properties_path", "")

            if not player and not srv_pass and not props:
                print()
                print_info("Parece que es tu primera vez usando UseCommand.")
                ans = input(f"  {C.BRIGHT_CYAN}?»{C.RESET} ¿Deseas ejecutar el asistente de configuración? (s/n): ").strip().lower()
                if ans == "s":
                    self._run_setup()
                    # Intentar conectar de nuevo después del setup
                    try:
                        srv = self.mgr.auto_connect()
                        print_success(
                            f"Conectado a {C.BRIGHT_WHITE}{srv.name}{C.RESET} "
                            f"({srv.host}:{srv.rcon_port})"
                        )
                    except RCONError as exc2:
                        print_warning(f"No se pudo conectar: {exc2}")
                else:
                    print_info(
                        f"Puedes configurar después con {C.BRIGHT_WHITE}install.bat{C.RESET} "
                        f"o el comando {C.BRIGHT_WHITE}setup{C.RESET}."
                    )
            else:
                print_info(
                    f"Usa {C.BRIGHT_WHITE}connect{C.RESET} o "
                    f"{C.BRIGHT_WHITE}auto{C.RESET} para conectar manualmente."
                )
            print()

        print_info(
            f"Escribe {C.BRIGHT_WHITE}help{C.RESET} para ver los comandos disponibles."
        )
        print()

        # Loop principal
        while True:
            try:
                # Prompt con indicador de conexión
                if self.mgr.is_connected:
                    prompt = f"  {C.BRIGHT_GREEN}●{C.RESET} {C.BRIGHT_CYAN}UseCommand{C.RESET}{C.DIM}>{C.RESET} "
                else:
                    prompt = f"  {C.BRIGHT_RED}●{C.RESET} {C.BRIGHT_CYAN}UseCommand{C.RESET}{C.DIM}>{C.RESET} "

                raw = input(prompt)
                line = raw.strip()

                if not line:
                    continue

                self._process_line(line)

            except KeyboardInterrupt:
                print(f"\n\n  {C.DIM}Usa 'exit' para salir.{C.RESET}\n")
            except EOFError:
                print()
                self._cmd_exit()
                break

    def _process_line(self, line: str):
        """Procesa una línea de entrada del usuario."""
        # Atajo: si empieza con /, es un comando console directo
        if line.startswith("/"):
            self._cmd_console(line[1:])
            return

        # Parsear el comando y argumentos
        try:
            parts = shlex.split(line)
        except ValueError:
            parts = line.split()

        if not parts:
            return

        cmd = parts[0].lower()
        args = parts[1:]

        # Dispatcher
        handlers = {
            "console": lambda: self._cmd_console(" ".join(args)),
            "player": lambda: self._cmd_player(args),
            "chat": lambda: self._cmd_chat(args),
            "connect": lambda: self._cmd_connect(args),
            "auto": lambda: self._cmd_auto(),
            "detect": lambda: self._cmd_detect(),
            "disconnect": lambda: self._cmd_disconnect(),
            "status": lambda: self._cmd_status(),
            "properties": lambda: self._cmd_properties(args),
            "history": lambda: self._cmd_history(),
            "clear": lambda: self._cmd_clear(),
            "discover": lambda: self._cmd_discover(),
            "setup": lambda: self._cmd_setup(),
            "help": lambda: print_help(),
            "exit": lambda: self._cmd_exit(),
            "quit": lambda: self._cmd_exit(),
        }

        if cmd in handlers:
            handlers[cmd]()
        elif cmd in self.DIRECT_COMMANDS:
            # Atajo: enviar como console command directamente
            self._cmd_console(line)
        else:
            # Intentar como console command genérico
            print_warning(
                f"Comando '{cmd}' no reconocido como comando UseCommand. "
                f"Enviando como comando de consola..."
            )
            self._cmd_console(line)

    # ─── Handlers de comandos ────────────────────────────────────────────

    def _cmd_console(self, command: str):
        """Ejecuta un CommandConsole."""
        if not command:
            print_error("Uso: console <comando>")
            return
        if not self.mgr.is_connected:
            print_error("No hay conexión activa. Usa 'connect' o 'auto' primero.")
            return

        result = self.mgr.console(command)
        print_result(result)

    def _cmd_player(self, args: List[str]):
        """Ejecuta un CommandPlayer."""
        if len(args) < 2:
            print_error("Uso: player <nombre> <comando>")
            print_info("Ejemplo: player <jugador> gamemode creative")
            return
        if not self.mgr.is_connected:
            print_error("No hay conexión activa. Usa 'connect' o 'auto' primero.")
            return

        player_name = args[0]
        command = " ".join(args[1:])
        result = self.mgr.player(player_name, command)
        print_result(result)

    def _cmd_chat(self, args: List[str]):
        """Envia un mensaje al chat como si lo hubiera escrito un jugador."""
        if len(args) < 2:
            print_error("Uso: chat <jugador> <mensaje>")
            print_info("Ejemplo: chat <jugador> Hola a todos!")
            return
        if not self.mgr.is_connected:
            print_error("No hay conexión activa. Usa 'connect' o 'auto' primero.")
            return

        player_name = args[0]
        message = " ".join(args[1:])
        result = self.mgr.chat_as_player(player_name, message)
        print_result(result)

    def _cmd_connect(self, args: List[str]):
        """Conecta manualmente a un servidor RCON."""
        host = "localhost"
        port = 25575
        password = ""

        if len(args) >= 1:
            host = args[0]
        if len(args) >= 2:
            try:
                port = int(args[1])
            except ValueError:
                print_error(f"Puerto inválido: {args[1]}")
                return
        if len(args) >= 3:
            password = args[2]

        if not password:
            try:
                password = input(f"  {C.DIM}Contraseña RCON:{C.RESET} ")
            except (KeyboardInterrupt, EOFError):
                print()
                return

        print_info(f"Conectando a {host}:{port}...")
        try:
            self.mgr.connect(host, port, password)
            print_success(f"Conectado a {host}:{port}")
        except RCONAuthError:
            print_error("Contraseña RCON incorrecta.")
        except RCONConnectionError as exc:
            print_error(str(exc))

    def _cmd_auto(self):
        """Auto-detección y conexión."""
        print_info("Buscando servidores de Minecraft...")
        try:
            srv = self.mgr.auto_connect()
            print_success(
                f"Conectado a {C.BRIGHT_WHITE}{srv.name}{C.RESET} "
                f"({srv.host}:{srv.rcon_port})"
            )
        except RCONError as exc:
            print_error(str(exc))

    def _cmd_detect(self):
        """Detecta servidores en localhost."""
        print_info("Escaneando servidores de Minecraft en localhost...")
        detector = ServerDetector()
        servers = detector.detect_servers()

        if not servers:
            print_warning("No se encontraron servidores de Minecraft.")
            print_info(
                "Asegúrate de que el servidor esté corriendo y tenga "
                "server.properties en su directorio."
            )
            return

        print(f"\n  {C.BRIGHT_CYAN}{C.BOLD}═══ SERVIDORES DETECTADOS ({len(servers)}) ═══{C.RESET}")
        for i, srv in enumerate(servers):
            print_server_info(srv, i)

    def _cmd_disconnect(self):
        """Desconecta del servidor actual."""
        if self.mgr.is_connected:
            self.mgr.disconnect()
            print_success("Desconectado del servidor.")
        else:
            print_warning("No hay conexión activa.")

    def _cmd_status(self):
        """Muestra el estado de la conexión actual."""
        if self.mgr.is_connected and self.mgr.server:
            srv = self.mgr.server
            print(f"""
  {C.BRIGHT_CYAN}{C.BOLD}═══ ESTADO DE CONEXIÓN ═══{C.RESET}
    {C.BRIGHT_GREEN}● Conectado{C.RESET}
    {C.DIM}Servidor:{C.RESET}    {srv.name}
    {C.DIM}Host:{C.RESET}        {srv.host}:{srv.rcon_port}
    {C.DIM}Puerto MC:{C.RESET}   {srv.server_port}
    {C.DIM}Directorio:{C.RESET}  {srv.directory}
    {C.DIM}Comandos:{C.RESET}    {len(self.mgr.history)} ejecutados
""")
        else:
            print(f"""
  {C.BRIGHT_CYAN}{C.BOLD}═══ ESTADO DE CONEXIÓN ═══{C.RESET}
    {C.BRIGHT_RED}● Desconectado{C.RESET}
    {C.DIM}Usa 'connect' o 'auto' para conectar.{C.RESET}
""")

    def _cmd_properties(self, args: List[str]):
        """Conecta usando un archivo server.properties."""
        if not args:
            print_error("Uso: properties <ruta/a/server.properties>")
            return

        props_path = " ".join(args)
        print_info(f"Leyendo {props_path}...")

        try:
            srv = self.mgr.connect_from_properties(props_path)
            print_success(
                f"Conectado a {C.BRIGHT_WHITE}{srv.name}{C.RESET} "
                f"({srv.host}:{srv.rcon_port})"
            )
        except FileNotFoundError:
            print_error(f"No se encontró el archivo: {props_path}")
        except RCONError as exc:
            print_error(str(exc))

    def _cmd_history(self):
        """Muestra el historial de comandos."""
        history = self.mgr.history
        if not history:
            print_info("No hay comandos en el historial.")
            return

        print(f"\n  {C.BRIGHT_CYAN}{C.BOLD}═══ HISTORIAL DE COMANDOS ({len(history)}) ═══{C.RESET}\n")
        for i, result in enumerate(history[-20:], 1):  # Últimos 20
            icon = f"{C.BRIGHT_GREEN}✔{C.RESET}" if result.success else f"{C.BRIGHT_RED}✘{C.RESET}"
            mode_color = C.BRIGHT_CYAN if result.mode == "console" else C.BRIGHT_MAGENTA
            player_str = f" ({result.player})" if result.player else ""
            print(
                f"  {C.DIM}{i:3d}{C.RESET} {icon} "
                f"{mode_color}[{result.mode.upper()}]{player_str}{C.RESET} "
                f"/{result.command} "
                f"{C.DIM}→ {result.response[:60]}{C.RESET}"
            )
        print()

    def _cmd_clear(self):
        """Limpia la pantalla."""
        os.system("cls" if os.name == "nt" else "clear")
        print_banner()

    def _cmd_discover(self):
        """Descubre comandos disponibles en el servidor."""
        if not self.mgr.is_connected:
            print_error("No hay conexion activa. Usa 'connect' o 'auto' primero.")
            return

        print_info("Descubriendo comandos del servidor... (puede tardar unos segundos)")
        try:
            cmds = self.mgr.discover_commands()
            self._discovered_commands = cmds
            print_success(f"Descubiertos {len(cmds)} comandos. Tabulacion activada!")
            print_info("Ahora puedes presionar TAB para autocompletar comandos MC.")
        except Exception as exc:
            print_error(f"Error al descubrir comandos: {exc}")

    def _cmd_setup(self):
        """Ejecuta el asistente de configuración interactivo."""
        self._run_setup()

    def _run_setup(self):
        """Asistente de configuración interactivo (mismo que install.bat)."""
        import os
        from usecommand.config import ConfigManager
        from usecommand.server_detector import ServerDetector, ServerInfo

        print()
        print(f"  {C.BRIGHT_MAGENTA}═══ ASISTENTE DE CONFIGURACIÓN ═══{C.RESET}")
        print()

        cfg = ConfigManager()

        # 1. Player Name
        default_name = cfg.get("player.name", "")
        prompt_str = f"  {C.BRIGHT_CYAN}?»{C.RESET} ¿Cuál es tu nombre de jugador en Minecraft?"
        if default_name:
            prompt_str += f" (Enter para '{default_name}')"
        prompt_str += ": "
        player_name = input(prompt_str).strip()
        if not player_name and default_name:
            player_name = default_name

        new_config = {"player.name": player_name}

        # 2. Server Detection
        print_info("Buscando servidores de Minecraft locales...")
        detector = ServerDetector()
        servers = detector.detect_servers()

        selected_server = None

        if servers:
            print(f"\n  Se encontraron {len(servers)} servidor(es):")
            for i, s in enumerate(servers):
                color = C.BRIGHT_GREEN if s.rcon_enabled else C.BRIGHT_RED
                state = "RCON OK" if s.rcon_enabled else "RCON Inactivo"
                name = os.path.basename(s.directory) or "server"
                print(f"  {C.BRIGHT_YELLOW}[{i+1}]{C.RESET} {name} ({color}{state}{C.RESET})")
            print(f"  {C.BRIGHT_YELLOW}[0]{C.RESET} Ninguno / Ingresar manualmente")

            while True:
                choice = input(f"\n  {C.BRIGHT_CYAN}?»{C.RESET} Elige el servidor por defecto (número): ").strip()
                try:
                    choice_idx = int(choice)
                    if choice_idx == 0:
                        break
                    if 1 <= choice_idx <= len(servers):
                        selected_server = servers[choice_idx - 1]
                        break
                except ValueError:
                    pass
                print_warning("Opción inválida.")
        else:
            print_warning("No se detectaron servidores corriendo en este momento.")

        if not selected_server:
            ans = input(f"  {C.BRIGHT_CYAN}?»{C.RESET} ¿Ingresar ruta manual a un servidor? (s/n): ").strip().lower()
            if ans == "s":
                print(f"\n  {C.BRIGHT_WHITE}GUÍA:{C.RESET} Necesito la ruta donde está tu servidor.")
                print("        Es la carpeta donde está tu archivo 'server.properties'.")
                print("        Ejemplo: C:\\Users\\<TuUsuario>\\Desktop\\mi-servidor")
                path = input(f"  {C.BRIGHT_CYAN}?»{C.RESET} Arrastra aquí la carpeta o el server.properties: ").strip()
                path = path.strip('"\'')
                if os.path.isdir(path):
                    prop_path = os.path.join(path, "server.properties")
                else:
                    prop_path = path

                if os.path.exists(prop_path):
                    with open(prop_path, "r", encoding="utf-8") as f:
                        content = f.read()
                        enabled = "enable-rcon=true" in content
                        port = 25575
                        pwd = ""
                        for line in content.splitlines():
                            if line.startswith("rcon.port="):
                                port = int(line.split("=")[1].strip())
                            elif line.startswith("rcon.password="):
                                pwd = line.split("=")[1].strip()

                    selected_server = ServerInfo(
                        properties_path=prop_path,
                        rcon_enabled=enabled,
                        rcon_port=port,
                        rcon_password=pwd
                    )
                else:
                    print_warning(f"No se encontró server.properties en {prop_path}")

        # 3. RCON Setup
        if selected_server:
            if not selected_server.rcon_enabled:
                print_warning("El servidor seleccionado no tiene RCON activado.")
                ans = input(f"  {C.BRIGHT_CYAN}?»{C.RESET} ¿Deseas activarlo automáticamente? (s/n): ").strip().lower()
                if ans == "s":
                    pwd = input(f"  {C.BRIGHT_CYAN}?»{C.RESET} Ingresa una contraseña para RCON: ").strip()
                    port_str = input(f"  {C.BRIGHT_CYAN}?»{C.RESET} Ingresa el puerto RCON (Enter para 25575): ").strip()
                    port = int(port_str) if port_str.isdigit() else 25575

                    if detector.enable_rcon_in_properties(selected_server.properties_path, pwd, port):
                        print_success("RCON habilitado. ¡DEBES REINICIAR EL SERVIDOR!")
                        selected_server.rcon_port = port
                        selected_server.rcon_password = pwd
                    else:
                        print_error("No se pudo modificar el archivo.")

            new_config.update({
                "server.properties_path": selected_server.properties_path,
                "server.port": selected_server.rcon_port,
                "server.password": selected_server.rcon_password,
                "server.host": "localhost"
            })

        cfg.save(new_config)
        print_success(f"Configuración guardada en: {cfg.config_file}")
        print()

        # Intentar conectar con lo recién configurado
        if selected_server:
            try:
                    self.mgr.connect(
                        host="localhost",
                        port=selected_server.rcon_port,
                        password=selected_server.rcon_password,
                    )
                    print_success("Conectado al servidor con la nueva configuración.")
            except RCONError as exc:
                print_warning(f"No se pudo conectar: {exc}")

    def _cmd_exit(self):
        """Sale del programa."""
        self.mgr.disconnect()
        print(f"\n  {C.DIM}¡Hasta luego! 👋{C.RESET}\n")
        sys.exit(0)


# ─── CLI con argparse ────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    """Construye el parser de argumentos CLI."""
    cfg = ConfigManager()
    
    parser = argparse.ArgumentParser(
        prog="usecommand",
        description="UseCommand — Ejecuta comandos en servidores de Minecraft via RCON.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python -m usecommand                                  # Modo interactivo
  python -m usecommand detect                           # Detectar servidores
  python -m usecommand console "list"                   # Listar jugadores
   python -m usecommand console "gamemode creative <jugador>"
   python -m usecommand player <jugador> "gamemode creative"
  python -m usecommand connect --host localhost --port 25575 --password xxx
        """,
    )

    subparsers = parser.add_subparsers(dest="action", help="Acción a ejecutar")

    # Subcomando: detect
    subparsers.add_parser("detect", help="Detecta servidores de Minecraft en localhost")

    # Subcomando: console
    p_console = subparsers.add_parser("console", help="Ejecuta un comando en la consola del servidor")
    p_console.add_argument("command", help="Comando a ejecutar (ej: 'list', 'gamemode creative <jugador>')")
    p_console.add_argument("--host", default=cfg.get("server.host", "localhost"), help="Host del servidor (default: localhost)")
    p_console.add_argument("--port", type=int, default=cfg.get("server.port", 25575), help="Puerto RCON (default: 25575)")
    p_console.add_argument("--password", default=cfg.get("server.password", ""), help="Contraseña RCON")
    p_console.add_argument("--properties", default=cfg.get("server.properties_path", ""), help="Ruta a server.properties")
    p_console.add_argument("--raw", action="store_true", help="Mostrar solo la respuesta cruda del servidor")

    # Subcomando: chat
    p_chat = subparsers.add_parser("chat", help="Envía un mensaje al chat como si lo hubiera escrito un jugador")
    p_chat.add_argument("args", nargs="+", help="Nombre del jugador + mensaje (ej: '<jugador> Hola a todos!')")
    p_chat.add_argument("--host", default=cfg.get("server.host", "localhost"), help="Host del servidor")
    p_chat.add_argument("--port", type=int, default=cfg.get("server.port", 25575), help="Puerto RCON")
    p_chat.add_argument("--password", default=cfg.get("server.password", ""), help="Contraseña RCON")
    p_chat.add_argument("--properties", default=cfg.get("server.properties_path", ""), help="Ruta a server.properties")
    p_chat.add_argument("--tellraw", action="store_true", help="Usa tellraw (solo visual) en vez de sudo c: (chat real)")
    p_chat.add_argument("--raw", action="store_true", help="Mostrar solo la respuesta cruda del servidor")

    # Subcomando: player
    p_player = subparsers.add_parser("player", help="Ejecuta un comando como un jugador")
    p_player.add_argument("args", nargs="+", help="Nombre del jugador + comando (ej: '<jugador> gamemode creative')")
    p_player.add_argument("--host", default=cfg.get("server.host", "localhost"), help="Host del servidor")
    p_player.add_argument("--port", type=int, default=cfg.get("server.port", 25575), help="Puerto RCON")
    p_player.add_argument("--password", default=cfg.get("server.password", ""), help="Contraseña RCON")
    p_player.add_argument("--properties", default=cfg.get("server.properties_path", ""), help="Ruta a server.properties")
    p_player.add_argument("--sudo", action="store_true", help="Usa el comando /sudo en lugar de /execute")
    p_player.add_argument("--raw", action="store_true", help="Mostrar solo la respuesta cruda del servidor")

    # Subcomando: connect (inicia shell interactivo con conexión)
    p_connect = subparsers.add_parser("connect", help="Conecta a un servidor e inicia el shell")
    p_connect.add_argument("--host", default=cfg.get("server.host", "localhost"), help="Host del servidor")
    p_connect.add_argument("--port", type=int, default=cfg.get("server.port", 25575), help="Puerto RCON")
    p_connect.add_argument("--password", default=cfg.get("server.password", ""), help="Contraseña RCON")
    p_connect.add_argument("--properties", default=cfg.get("server.properties_path", ""), help="Ruta a server.properties")

    # Subcomando: enable-rcon
    p_enable = subparsers.add_parser("enable-rcon", help="Habilita RCON en un server.properties")
    p_enable.add_argument("path", help="Ruta al archivo server.properties")
    p_enable.add_argument("--password", required=True, help="Contraseña RCON")
    p_enable.add_argument("--port", type=int, default=25575, help="Puerto RCON (default: 25575)")

    return parser


def _connect_manager(args) -> CommandManager:
    """Crea y conecta un CommandManager basándose en los argumentos CLI."""
    mgr = CommandManager()

    if hasattr(args, "properties") and args.properties:
        mgr.connect_from_properties(args.properties)
    elif hasattr(args, "password") and args.password:
        mgr.connect(
            host=getattr(args, "host", "localhost"),
            port=getattr(args, "port", 25575),
            password=args.password,
        )
    else:
        # Intentar auto-detección
        mgr.auto_connect()

    return mgr


def main():
    """Entry point principal de UseCommand."""
    parser = build_parser()
    args = parser.parse_args()

    if args.action is None:
        # Sin argumentos → modo interactivo
        mgr = CommandManager()
        shell = UseCommandShell(mgr)
        shell.run()
        return

    if args.action == "detect":
        # Detectar servidores
        print_info("Escaneando servidores de Minecraft en localhost...")
        detector = ServerDetector()
        servers = detector.detect_servers()

        if not servers:
            print_warning("No se encontraron servidores de Minecraft.")
            sys.exit(1)

        print(f"\n  {C.BRIGHT_CYAN}{C.BOLD}═══ SERVIDORES DETECTADOS ({len(servers)}) ═══{C.RESET}")
        for i, srv in enumerate(servers):
            print_server_info(srv, i)

    elif args.action == "console":
        try:
            mgr = _connect_manager(args)
            result = mgr.console(args.command)
            print_result(result, raw=getattr(args, "raw", False))
            mgr.disconnect()
            sys.exit(0 if result.success else 1)
        except RCONError as exc:
            print_error(str(exc))
            sys.exit(1)

    elif args.action == "player":
        cfg = ConfigManager()
        if len(args.args) == 1:
            player_name = cfg.get("player.name")
            if not player_name:
                print_error("Debes especificar tu nombre o configurar player.name con el instalador.")
                sys.exit(1)
            command = args.args[0]
        else:
            player_name = args.args[0]
            command = " ".join(args.args[1:])

        try:
            mgr = _connect_manager(args)
            result = mgr.player(player_name, command, use_sudo=args.sudo)
            print_result(result, raw=getattr(args, "raw", False))
            mgr.disconnect()
            sys.exit(0 if result.success else 1)
        except RCONError as exc:
            print_error(str(exc))
            sys.exit(1)

    elif args.action == "chat":
        cfg = ConfigManager()
        if len(args.args) == 1:
            player_name = cfg.get("player.name")
            if not player_name:
                print_error("Debes especificar tu nombre o configurar player.name con el instalador.")
                sys.exit(1)
            message = args.args[0]
        else:
            player_name = args.args[0]
            message = " ".join(args.args[1:])

        use_tellraw = getattr(args, "tellraw", False)

        try:
            mgr = _connect_manager(args)
            result = mgr.chat_as_player(player_name, message, use_tellraw=use_tellraw)
            print_result(result, raw=getattr(args, "raw", False))
            mgr.disconnect()
            sys.exit(0 if result.success else 1)
        except RCONError as exc:
            print_error(str(exc))
            sys.exit(1)

    elif args.action == "connect":
        mgr = CommandManager()
        try:
            if args.properties:
                mgr.connect_from_properties(args.properties)
            elif args.password:
                mgr.connect(args.host, args.port, args.password)
            else:
                mgr.auto_connect()
            print_success("Conectado. Iniciando shell interactivo...")
        except RCONError as exc:
            print_warning(str(exc))

        shell = UseCommandShell(mgr)
        shell.run()

    elif args.action == "enable-rcon":
        print_info(f"Habilitando RCON en: {args.path}")
        detector = ServerDetector()
        if detector.enable_rcon_in_properties(args.path, args.password, args.port):
            print_success(
                f"RCON habilitado.\n"
                f"  Puerto: {args.port}\n"
                f"  Contraseña: {args.password}\n\n"
                f"  {C.BRIGHT_YELLOW}⚠ Reinicia el servidor para aplicar los cambios.{C.RESET}"
            )
        else:
            print_error(f"No se pudo modificar: {args.path}")
            sys.exit(1)


if __name__ == "__main__":
    main()
