"""
UseCommand — Herramienta de ejecución de comandos para Minecraft.

Permite enviar comandos a un servidor de Minecraft local usando el protocolo
RCON (Remote Console). Soporta dos modos:
  - CommandConsole: Ejecuta comandos directamente en la consola del servidor.
  - CommandPlayer: Ejecuta comandos contextualizados a un jugador específico.

Uso rápido:
    from usecommand import CommandManager

    mgr = CommandManager()
    mgr.auto_connect()
    print(mgr.console("list"))
    print(mgr.player("Steve", "gamemode creative"))
"""

from usecommand.rcon_client import RCONClient
from usecommand.server_detector import ServerDetector, ServerInfo
from usecommand.command_manager import CommandManager

__version__ = "1.0.0"
__all__ = [
    "RCONClient",
    "ServerDetector",
    "ServerInfo",
    "CommandManager",
]
