"""
server_detector.py — Auto-detección de servidores Minecraft en localhost.

Estrategia de detección:
  1. Escanear procesos Java buscando argumentos que indiquen un servidor MC.
  2. Extraer el directorio de trabajo del proceso.
  3. Leer server.properties para obtener configuración RCON.
  4. Verificar si el puerto RCON está abierto y accesible.

También permite parsear server.properties de rutas conocidas/personalizadas.
"""

import os
import re
import socket
import subprocess
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class ServerInfo:
    """Información de un servidor de Minecraft detectado."""

    # Identificación
    name: str = "Minecraft Server"
    motd: str = "A Minecraft Server"
    directory: str = ""

    # Conexión al juego
    host: str = "localhost"
    server_port: int = 25565

    # RCON
    rcon_enabled: bool = False
    rcon_port: int = 25575
    rcon_password: str = ""

    # Estado
    pid: int = 0
    online: bool = False

    # Metadata de server.properties
    properties: Dict[str, str] = field(default_factory=dict)

    def __str__(self) -> str:
        status = "🟢 Online" if self.online else "🔴 Offline"
        rcon = f"RCON:{self.rcon_port}" if self.rcon_enabled else "RCON:disabled"
        return f"[{status}] {self.name} ({self.host}:{self.server_port}) {rcon}"


class ServerDetector:
    """
    Detecta servidores de Minecraft corriendo en localhost.

    Métodos principales:
      - detect_servers() → Lista de servidores encontrados
      - parse_server_properties(path) → ServerInfo de un server.properties
      - check_rcon_port(host, port) → True si el puerto está abierto
    """

    # Patrones que indican un proceso de servidor Minecraft
    SERVER_PATTERNS = [
        "minecraft_server",
        "server.jar",
        "paper.jar",
        "spigot.jar",
        "purpur.jar",
        "velocity.jar",
        "bungeecord.jar",
        "fabric-server",
        "forge",
        "nogui",
    ]

    # Rutas comunes donde se ejecutan servidores
    COMMON_SERVER_PATHS = [
        Path.home() / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
        Path.home() / "minecraft_server",
        Path.home() / "servers",
        Path("C:/") / "minecraft_server",
        Path("C:/") / "servers",
    ]

    def detect_servers(self) -> List[ServerInfo]:
        """
        Detecta todos los servidores de Minecraft corriendo en localhost.

        Combina detección por procesos activos y escaneo de rutas conocidas.

        Returns:
            Lista de ServerInfo con los servidores encontrados.
        """
        servers: List[ServerInfo] = []
        seen_dirs: set = set()

        # 1. Detección por procesos Java activos
        process_servers = self._detect_from_processes()
        for srv in process_servers:
            if srv.directory not in seen_dirs:
                servers.append(srv)
                seen_dirs.add(srv.directory)

        # 2. Escaneo de rutas comunes (para servidores no corriendo)
        path_servers = self._detect_from_common_paths()
        for srv in path_servers:
            if srv.directory not in seen_dirs:
                servers.append(srv)
                seen_dirs.add(srv.directory)

        # 3. Verificar estado de RCON para cada servidor
        for srv in servers:
            if srv.rcon_enabled:
                srv.online = self.check_rcon_port(srv.host, srv.rcon_port)

        return servers

    def detect_running(self) -> List[ServerInfo]:
        """Detecta solo servidores que están actualmente corriendo."""
        all_servers = self.detect_servers()
        return [s for s in all_servers if s.online or s.pid > 0]

    @staticmethod
    def parse_server_properties(props_path: str | Path) -> ServerInfo:
        """
        Parsea un archivo server.properties y retorna un ServerInfo.

        Args:
            props_path: Ruta absoluta al archivo server.properties.

        Returns:
            ServerInfo con los datos extraídos.

        Raises:
            FileNotFoundError: Si el archivo no existe.
        """
        props_path = Path(props_path)
        if not props_path.exists():
            raise FileNotFoundError(f"No se encontró: {props_path}")

        properties: Dict[str, str] = {}
        try:
            with open(props_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, _, value = line.partition("=")
                        properties[key.strip()] = value.strip()
        except OSError as exc:
            raise FileNotFoundError(f"Error leyendo {props_path}: {exc}")

        server = ServerInfo(
            directory=str(props_path.parent),
            host="localhost",
            server_port=int(properties.get("server-port", "25565")),
            motd=properties.get("motd", "A Minecraft Server"),
            rcon_enabled=properties.get("enable-rcon", "false").lower() == "true",
            rcon_port=int(properties.get("rcon.port", "25575")),
            rcon_password=properties.get("rcon.password", ""),
            properties=properties,
        )

        # Nombre amigable basado en el directorio
        server.name = props_path.parent.name or "Minecraft Server"

        return server

    @staticmethod
    def check_rcon_port(host: str = "localhost", port: int = 25575, timeout: float = 2.0) -> bool:
        """
        Verifica si un puerto RCON está abierto y aceptando conexiones.

        Args:
            host: Dirección del servidor.
            port: Puerto RCON.
            timeout: Segundos máximos de espera.

        Returns:
            True si el puerto está abierto.
        """
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except (ConnectionRefusedError, socket.timeout, OSError):
            return False

    @staticmethod
    def enable_rcon_in_properties(
        props_path: str | Path,
        password: str = "",
        port: int = 25575,
    ) -> bool:
        """
        Modifica server.properties para habilitar RCON.

        Args:
            props_path: Ruta al server.properties.
            password: Contraseña RCON a establecer.
            port: Puerto RCON.

        Returns:
            True si se modificó exitosamente.
        """
        props_path = Path(props_path)
        if not props_path.exists():
            return False

        try:
            with open(props_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except OSError:
            return False

        # Campos a establecer/modificar
        rcon_settings = {
            "enable-rcon": "true",
            "rcon.port": str(port),
            "rcon.password": password,
        }

        found_keys = set()
        new_lines = []

        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                key = stripped.split("=", 1)[0].strip()
                if key in rcon_settings:
                    new_lines.append(f"{key}={rcon_settings[key]}\n")
                    found_keys.add(key)
                    continue
            new_lines.append(line)

        # Añadir las propiedades que no existían
        for key, value in rcon_settings.items():
            if key not in found_keys:
                new_lines.append(f"{key}={value}\n")

        try:
            with open(props_path, "w", encoding="utf-8") as f:
                f.writelines(new_lines)
            return True
        except OSError:
            return False

    # ─── Detección interna ───────────────────────────────────────────────

    def _detect_from_processes(self) -> List[ServerInfo]:
        """Detecta servidores analizando procesos Java en ejecución."""
        servers = []

        if platform.system() == "Windows":
            servers = self._detect_windows_processes()
        else:
            servers = self._detect_unix_processes()

        return servers

    def _detect_windows_processes(self) -> List[ServerInfo]:
        """Detección de procesos en Windows usando WMIC/PowerShell."""
        servers = []

        try:
            # Usar PowerShell para obtener procesos Java con sus líneas de comando
            cmd = (
                'powershell -NoProfile -Command "'
                "Get-CimInstance Win32_Process -Filter "
                "\\\"Name LIKE '%java%'\\\" | "
                "Select-Object ProcessId, CommandLine, "
                "ExecutablePath | ConvertTo-Json -Compress"
                '"'
            )
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
                shell=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

            if result.returncode != 0 or not result.stdout.strip():
                return servers

            import json
            data = json.loads(result.stdout)

            # PowerShell retorna un objeto si solo hay 1, array si hay múltiples
            if isinstance(data, dict):
                data = [data]

            for proc in data:
                cmd_line = proc.get("CommandLine", "") or ""
                pid = proc.get("ProcessId", 0) or 0

                # Verificar si es un servidor MC
                cmd_lower = cmd_line.lower()
                is_mc_server = any(
                    pat in cmd_lower for pat in self.SERVER_PATTERNS
                )

                if not is_mc_server:
                    continue

                # Intentar extraer el directorio de trabajo
                server_dir = self._extract_server_dir_from_cmdline(cmd_line)
                if not server_dir:
                    continue

                # Buscar server.properties en ese directorio
                props_path = Path(server_dir) / "server.properties"
                if props_path.exists():
                    try:
                        srv = self.parse_server_properties(props_path)
                        srv.pid = pid
                        srv.online = True
                        servers.append(srv)
                    except Exception:
                        # Si no se puede parsear, crear un ServerInfo básico
                        servers.append(ServerInfo(
                            name=Path(server_dir).name,
                            directory=server_dir,
                            pid=pid,
                            online=True,
                        ))

        except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
            pass

        return servers

    def _detect_unix_processes(self) -> List[ServerInfo]:
        """Detección de procesos en Linux/macOS usando /proc o ps."""
        servers = []

        try:
            result = subprocess.run(
                ["ps", "aux"],
                capture_output=True,
                text=True,
                timeout=5,
            )

            for line in result.stdout.splitlines():
                line_lower = line.lower()
                if "java" not in line_lower:
                    continue

                is_mc = any(pat in line_lower for pat in self.SERVER_PATTERNS)
                if not is_mc:
                    continue

                # Extraer PID
                parts = line.split()
                pid = int(parts[1]) if len(parts) > 1 else 0

                # Intentar obtener cwd del proceso
                server_dir = ""
                try:
                    cwd_link = Path(f"/proc/{pid}/cwd")
                    if cwd_link.exists():
                        server_dir = str(cwd_link.resolve())
                except (PermissionError, OSError):
                    server_dir = self._extract_server_dir_from_cmdline(line)

                if server_dir:
                    props_path = Path(server_dir) / "server.properties"
                    if props_path.exists():
                        try:
                            srv = self.parse_server_properties(props_path)
                            srv.pid = pid
                            srv.online = True
                            servers.append(srv)
                        except Exception:
                            servers.append(ServerInfo(
                                name=Path(server_dir).name,
                                directory=server_dir,
                                pid=pid,
                                online=True,
                            ))

        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

        return servers

    def _detect_from_common_paths(self) -> List[ServerInfo]:
        """Busca server.properties en rutas comunes del sistema."""
        servers = []

        for base_path in self.COMMON_SERVER_PATHS:
            if not base_path.exists():
                continue

            try:
                # Buscar server.properties directamente en la ruta
                direct = base_path / "server.properties"
                if direct.exists():
                    try:
                        srv = self.parse_server_properties(direct)
                        servers.append(srv)
                    except Exception:
                        pass

                # Buscar en subdirectorios (1 nivel)
                if base_path.is_dir():
                    for child in base_path.iterdir():
                        if child.is_dir():
                            props = child / "server.properties"
                            if props.exists():
                                try:
                                    srv = self.parse_server_properties(props)
                                    servers.append(srv)
                                except Exception:
                                    pass
            except PermissionError:
                continue

        return servers

    @staticmethod
    def _extract_server_dir_from_cmdline(cmd_line: str) -> str:
        """
        Intenta extraer el directorio del servidor desde la línea de comandos.
        Busca el argumento -jar y obtiene la ruta del JAR.
        """
        # Buscar patrones -jar <path>
        jar_match = re.search(r'-jar\s+["\']?([^"\'\s]+)["\']?', cmd_line, re.IGNORECASE)
        if jar_match:
            jar_path = Path(jar_match.group(1))
            if jar_path.is_absolute():
                return str(jar_path.parent)
            # Ruta relativa: buscar -Duser.dir o asumir cwd
            dir_match = re.search(r'-Duser\.dir=([^\s]+)', cmd_line)
            if dir_match:
                return dir_match.group(1)

        # Buscar -Duser.dir directamente
        dir_match = re.search(r'-Duser\.dir=([^\s]+)', cmd_line)
        if dir_match:
            return dir_match.group(1)

        return ""

    def __repr__(self) -> str:
        return "ServerDetector()"
