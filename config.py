import os
from pathlib import Path
from typing import Dict, Any

class ConfigManager:
    """Gestiona la configuración global de UseCommand en un archivo .properties."""
    
    FILE_NAME = "usecommand.properties"

    def __init__(self):
        # El archivo estará en el mismo directorio donde está la carpeta 'usecommand'
        self.config_file = Path(__file__).parent.absolute() / self.FILE_NAME
        self.config = self.load()

    def load(self) -> Dict[str, Any]:
        """Carga la configuración desde el archivo .properties."""
        config_data = self._default_config()
        if not self.config_file.exists():
            return config_data
            
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip()
                        
                        # Type conversion
                        if key.endswith(".port") and value.isdigit():
                            value = int(value)
                            
                        config_data[key] = value
        except Exception:
            pass
            
        return config_data

    def save(self, data: Dict[str, Any] = None):
        """Guarda la configuración en el archivo .properties."""
        if data is not None:
            self.config.update(data)
            
        lines = [
            "# ==========================================",
            "# Configuracion global de UseCommand",
            "# Puedes editar este archivo manualmente o",
            "# re-ejecutar install.bat para actualizarlo.",
            "# ==========================================\n"
        ]
        
        for k, v in self.config.items():
            lines.append(f"{k}={v}")
            
        with open(self.config_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def _default_config(self) -> Dict[str, Any]:
        return {
            "player.name": "",
            "server.host": "localhost",
            "server.port": 25575,
            "server.password": "",
            "server.properties_path": ""
        }

    # Getters
    def get(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, default)
