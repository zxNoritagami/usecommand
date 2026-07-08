# UseCommand - Guía de Uso Avanzada

UseCommand es una herramienta de terminal (CLI) diseñada para enviar comandos a servidores de Minecraft mediante el protocolo RCON. Destaca por su rapidez (ejecución en milisegundos), su capacidad de esquivar restricciones de Vanilla mediante `--sudo`, su modo de chat como jugador y su shell interactivo con tabulación.

---

## 💾 1. Instalación y Configuración Global

La forma más fácil de usar esta herramienta es ejecutar el instalador interactivo:
1. Haz doble clic en el archivo **`install.bat`** (ubicado en la raíz de tu proyecto).
2. El instalador te pedirá tu nombre de jugador y escaneará tus servidores.
3. Se generará un archivo llamado **`usecommand.properties`** con todos tus datos guardados (puertos, contraseñas, etc).
4. El comando `usecommand` se instalará en tu sistema para que lo uses desde cualquier consola sin tener que poner rutas largas.

**Nota:** Si en algún momento quieres cambiar de servidor principal o de nombre de jugador, simplemente vuelve a ejecutar `install.bat` o edita el archivo `usecommand.properties` con cualquier bloc de notas.

---

## 🚀 2. Modos de Ejecución

UseCommand ofrece diferentes modos dependiendo de **quién** ejecuta el comando (El servidor o el jugador).

### A) Modo Console (`console`)
Envía un comando exactamente como si lo estuvieras escribiendo en la ventana negra del servidor.
- **Inmunidad:** Ignora sistemas de AntiCheat (GrimAC), CombatLog o movimiento, ya que el comando lo emite el servidor.
- **Uso ideal:** Comandos de administración, dar objetos, cambiar el clima o comandos de plugins que requieren especificar el nombre del jugador.

**Ejemplo:**
```cmd
usecommand console "gamemode creative MiJugador"
```
*(No necesitas especificar contraseñas ni puertos si ya instalaste la herramienta con `install.bat`)*

### B) Modo Player (`player`)
Obliga al servidor a ejecutar un comando bajo el contexto del jugador.
- **Restricciones Vanilla:** Por defecto usa `/execute as <jugador> run <comando>`. Es estricto y no siempre acepta alias de plugins (ej. `gm 1`).
- **Uso ideal:** Abrir menús (`/menu`), ir al spawn (`/spawn`), o ejecutar comandos que requieran saber la ubicación física del jugador.

**Ejemplo:**
```cmd
usecommand player "spawn"
```
*(Al igual que antes, la herramienta leerá tu nombre de jugador y el servidor desde el archivo `usecommand.properties`)*

### C) Modo Chat (`chat`) 🆕
Envía un mensaje al chat **como si el jugador lo hubiera escrito**. A diferencia de `tellraw` o `say`, este mensaje es detectado por otros plugins (Shopkeepers, AntiCheat, etc.).

- **Por defecto:** Usa `/sudo <jugador> c:<mensaje>` (Requiere EssentialsX). El mensaje aparece en el chat como chat real del jugador.
- **Modo alternativo:** Con la bandera `--tellraw` usa `/tellraw @a` para un formato visual `<jugador> mensaje` sin pasar por el sistema de chat.

**Ejemplos:**
```cmd
# Chat real (detectado por plugins como Shopkeepers)
usecommand chat MiJugador "Hola a todos desde la terminal" --port 25576 --password xxx

# Solo visual (tellraw)
usecommand chat MiJugador "Mensaje decorativo" --tellraw --port 25576 --password xxx
```

**Dentro del Shell:**
```cmd
UseCommand> chat MiJugador Hola mundo
```

---

## ⚡ 3. Ejecución Avanzada (Bypass de Restricciones)

### La bandera `--sudo`
Si usas el modo `player`, chocarás con las reglas estrictas de Vanilla. Si tienes un plugin como EssentialsX, puedes usar `--sudo`.

Esto transforma la ejecución para que el sistema use `/sudo <jugador> <comando>`, lo cual **fuerza al jugador a enviar el comando en su propio chat**.
- **Ventaja:** Permite usar alias de plugins (`gm 1`, `tpaccept`).
- **Desventaja:** Al simular que el jugador escribe en el chat, el AntiCheat puede bloquear el comando si el jugador está corriendo, saltando o en combate.

**Ejemplo:**
```cmd
usecommand player "gm 1" --sudo
```

### ⚠️ El problema del símbolo `&`
El `&` en argumentos de comandos lo interpreta Minecraft como separador de comandos. Si un comando falla con "Incorrect argument", probá con `--sudo`:
```cmd
# Esto FALLA:
usecommand player MiJugador "npc displayname minas &2&lMINAS"

# Esto FUNCIONA:
usecommand player MiJugador "npc displayname minas &2&lMINAS" --sudo
```

### ⚠️ `execute in <mundo>` no funciona desde RCON
El comando `execute in minecraft:Minas run ...` da timeout desde RCON. Como alternativa, usá `execute as @e[...]` sin cambiar de dimensión:
```cmd
# NO USAR (timeout):
execute in minecraft:Minas run data merge entity @e[...] {...}

# USAR ESTO:
execute as @e[type=enderman,name=SUSTON] run data merge entity @s {CustomName:NUEVO}
```

### ⚠️ PowerShell y caracteres especiales
Cuando un comando tenga `{}`, `[]`, comillas anidadas o `:`, usá una variable PowerShell para evitar que se rompa:
```powershell
# MAL (falla):
python -m usecommand console "give MiJugador boots{Enchantments:[...]}" --port 25576 ...

# BIEN:
$cmd = 'give MiJugador boots{Enchantments:[...]}'
python -m usecommand console $cmd --port 25576 --password xxx
```

### ⚠️ Comandos bloqueados desde consola
Algunos comandos vanilla y de plugins no funcionan desde consola:
- `/enchant` → Usar `/ie enchant` (ItemEdit) vía `player --sudo`
- `/item` → Usar `execute as <player> run item replace ...`
- `/data modify entity <player>` → Bloqueado, usar `/attribute`
- `/give ...{NBT}` → Paper lower-casea el NBT, usar `essentials:give`

---

## 🛠️ 4. Modo Interactivo (Shell en Vivo)

Si vas a probar macros, comandos de bloque o hacer testing masivo, ejecutar `usecommand` por cada comando es ineficiente porque el script debe abrir y cerrar la conexión TCP.

Usa el comando `connect` para abrir una terminal en vivo.
- La conexión TCP (RCON) se mantiene viva.
- La ejecución toma menos de **5 milisegundos**.
- Tienes historial de comandos presionando las flechas del teclado ⬆️ ⬇️.

**Iniciar Shell:**
```cmd
usecommand connect
```

**Uso dentro del Shell:**
```cmd
UseCommand> console say Hola a todos
UseCommand> player heal --sudo
UseCommand> chat MiJugador Estoy en el spawn
UseCommand> exit
```

### 🆕 Tabulación y Descubrimiento de Comandos
El shell tiene autocompletado con **TAB**. Para activarlo con los comandos de tu servidor:

1. Conectate al shell: `usecommand connect`
2. Ejecutá: `UseCommand> discover`
3. La herramienta consulta las páginas de ayuda del servidor y extrae los nombres de todos los comandos registrados.
4. A partir de ese momento, **TAB** te sugiere comandos de Minecraft + comandos del shell.

```cmd
UseCommand> discover
ℹ Descubriendo comandos del servidor... (puede tardar unos segundos)
✔ Descubiertos 88 comandos. Tabulación activada!
ℹ Ahora puedes presionar TAB para autocompletar comandos MC.

UseCommand> shop[TAB]       # → shopkeeper
UseCommand> gamemode[TAB]   # → gamemode
UseCommand> npc[TAB]        # → npc (FancyNpcs)
```

---

## 🌐 5. Redes Proxy (Velocity / BungeeCord)

En infraestructuras proxy donde tienes múltiples servidores de backend (`lobby`, `survival`, `limbo`) corriendo en la misma máquina física, **cada servidor DEBE tener un puerto RCON único**.

Si dos servidores tienen `rcon.port=25575`, el segundo en encender reportará `Conexión Rechazada` o el puerto RCON se desactivará silenciosamente.

**Buena práctica de puertos:**
- Lobby: `rcon.port=25575`
- Murim: `rcon.port=25576`
- Limbo: `rcon.port=25577`

### Formas de apuntar a un servidor específico (Si no usas la configuración global):

**Forma 1: Forzar otro Archivo de Propiedades**
Ignorará temporalmente tu configuración global y usará los datos de este archivo:
```cmd
usecommand console "list" --properties limbo\server.properties
```

**Forma 2: Conexión Manual**
Útil si el servidor está en otra PC o IP remota.
```cmd
usecommand console "list" --host 192.168.1.50 --port 25576 --password mi-clave
```

---

## 🔎 6. Detección Automática (Auto-Scan)

UseCommand tiene un sistema avanzado que escanea la memoria de Windows buscando procesos `java` de servidores de Minecraft para auto-descubrir puertos RCON.

Para ver todos los servidores corriendo en tu PC y sus puertos RCON sin revisar archivos:
```cmd
usecommand detect
```

*(Nota: Si usas `start.bat` complejos que no revelan la ruta al ejecutable de java, la detección puede fallar, por lo que usar `--properties` siempre es lo más seguro).*

---

## 📋 7. Referencia Rápida de Comandos

| Comando | Uso |
|---------|-----|
| `usecommand console "cmd"` | Comando directo a consola |
| `usecommand player <jugador> "cmd"` | Comando como jugador (`/execute as`) |
| `usecommand player <jugador> "cmd" --sudo` | Comando como jugador (`/sudo` Essentials) |
| `usecommand chat <jugador> "msg"` | Chat real del jugador (`sudo c:`) |
| `usecommand chat <jugador> "msg" --tellraw` | Chat visual (`tellraw`) |
| `usecommand detect` | Escanear servidores locales |
| `usecommand connect` | Shell interactivo |
| `usecommand enable-rcon server.properties` | Activar RCON en un properties |
