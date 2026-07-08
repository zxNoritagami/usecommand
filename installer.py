import os
import sys
import shutil
from pathlib import Path

# Add parent directory to path so it can import usecommand
sys.path.insert(0, str(Path(__file__).parent.parent.absolute()))

from usecommand.config import ConfigManager
from usecommand.server_detector import ServerDetector
from usecommand.usecommand import C, print_success, print_error, print_info, print_warning

def prompt(msg: str) -> str:
    print(f"  {C.BRIGHT_CYAN}?»{C.RESET} {msg}", end=" ")
    return input().strip()

def add_to_path(new_path: str):
    """Agrega un directorio al PATH del usuario de Windows de forma permanente."""
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_ALL_ACCESS)
        current_path, _ = winreg.QueryValueEx(key, "Path")
        
        paths = [p.strip() for p in current_path.split(";") if p.strip()]
        if new_path not in paths:
            paths.append(new_path)
            new_path_str = ";".join(paths)
            winreg.SetValueEx(key, "Path", 0, winreg.REG_EXPAND_SZ, new_path_str)
            print_success(f"Se agregó {new_path} al PATH de tu sistema.")
        else:
            print_info(f"El directorio {new_path} ya estaba en tu PATH.")
        winreg.CloseKey(key)
    except Exception as e:
        print_error(f"No se pudo modificar el PATH automáticamente: {e}")

def main():
    print(f"\n{C.BRIGHT_MAGENTA}=========================================={C.RESET}")
    print(f"{C.BRIGHT_WHITE}   Instalador Global de UseCommand{C.RESET}")
    print(f"{C.BRIGHT_MAGENTA}=========================================={C.RESET}\n")
    print("Con esta herramienta puedes guardar tus datos para no tener que escribirlos")
    print("nunca más. ¡Puedes volver a ejecutar install.bat en cualquier momento!")
    print("")

    cfg = ConfigManager()
    
    # 1. Player Name
    default_name = cfg.get("player.name", "")
    prompt_str = f"¿Cuál es tu nombre de jugador en Minecraft? (Enter para '{default_name}'): " if default_name else "¿Cuál es tu nombre de jugador en Minecraft?: "
    player_name = prompt(prompt_str)
    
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
            name = Path(s.properties_path).parent.name
            print(f"  {C.BRIGHT_YELLOW}[{i+1}]{C.RESET} {name} ({color}{state}{C.RESET})")
        print(f"  {C.BRIGHT_YELLOW}[0]{C.RESET} Ninguno de los anteriores / No quiero cambiarlo")
        
        while True:
            choice = prompt("\nElige el servidor por defecto (número):")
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
        ans = prompt("¿Deseas introducir manualmente la ruta a un servidor? (s/n):")
        if ans.lower() == 's':
            print(f"\n  {C.BRIGHT_WHITE}GUÍA:{C.RESET} Necesito la ruta donde está instalado tu servidor de Minecraft.")
            print("        Es la carpeta donde se encuentra tu archivo 'server.properties'.")
            print("        Ejemplo: C:\\Users\\<TuUsuario>\\Desktop\\mi-servidor")
            path = prompt("Arrastra aquí la carpeta de tu servidor o el server.properties:")
            path = path.strip('"\'')
            if os.path.isdir(path):
                prop_path = os.path.join(path, "server.properties")
            else:
                prop_path = path
                
            if os.path.exists(prop_path):
                # Parse it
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
                            
                from usecommand.server_detector import ServerInfo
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
            ans = prompt("¿Deseas activarlo automáticamente? (s/n):")
            if ans.lower() == 's':
                print(f"\n  {C.BRIGHT_WHITE}GUÍA:{C.RESET} El RCON permite controlar el servidor externamente.")
                print("        Inventa una contraseña nueva (ej: miclave123).")
                pwd = prompt("Ingresa una contraseña para RCON:")
                
                print(f"\n  {C.BRIGHT_WHITE}GUÍA:{C.RESET} El puerto RCON por defecto es 25575.")
                print("        Si tienes varios servidores (ej: Lobby y Murim), usa uno distinto")
                print("        para cada uno (ej: 25575 para Lobby, 25576 para Murim).")
                port = prompt("Ingresa el puerto RCON (Enter para 25575):")
                port = int(port) if port.isdigit() else 25575
                
                if detector.enable_rcon_in_properties(selected_server.properties_path, pwd, port):
                    print_success("RCON habilitado con éxito. ¡DEBES REINICIAR EL SERVIDOR!")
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

    # Save config
    cfg.save(new_config)
    print_success(f"Configuración guardada en: {cfg.config_file}")

    # 4. Make globally available in Scripts
    scripts_dir = Path.home() / "Scripts"
    scripts_dir.mkdir(exist_ok=True)
    bat_path = scripts_dir / "usecommand.bat"
    
    project_root = Path(__file__).parent.parent.absolute()
    
    with open(bat_path, "w") as f:
        f.write(f"@echo off\n")
        f.write(f"setlocal\n")
        f.write(f"set PYTHONPATH={project_root}\n")
        f.write(f"python -m usecommand %*\n")
        f.write(f"endlocal\n")
        
    add_to_path(str(scripts_dir))
    
    print(f"\n{C.BRIGHT_MAGENTA}=========================================={C.RESET}")
    print(f"{C.BRIGHT_GREEN}  ¡Instalación completada exitosamente!{C.RESET}")
    print(f"{C.BRIGHT_MAGENTA}=========================================={C.RESET}")
    print(f"\nPor favor, abre una {C.BRIGHT_YELLOW}NUEVA{C.RESET} consola para que los comandos globales funcionen.")
    print("O simplemente abre o edita el archivo usecommand.properties cuando quieras cambiar algo.")
    print("\nEjemplos listos:")
    print(f"  {C.BRIGHT_WHITE}usecommand console list{C.RESET}")
    if player_name:
        print(f"  {C.BRIGHT_WHITE}usecommand player \"gm 1\" --sudo{C.RESET}")
    print(f"  {C.BRIGHT_WHITE}usecommand connect{C.RESET}\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInstalación cancelada.")
