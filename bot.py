"""
telegram-job-radar-bot — Bot de Telegram que monitorea ofertas freelance
y filtra por tu stack técnico.

Comandos:
  /start, /ayuda  — ayuda y lista de comandos
  /radar          — ejecuta la búsqueda ahora
  /ofertas        — reenvía las últimas ofertas encontradas
  /perfil         — muestra el perfil configurado

Configuración:
  - Token del bot: variable de entorno TELEGRAM_BOT_TOKEN (o archivo .env)
  - Filtros y perfil: config.yaml (ver config.example.yaml)

Requiere: Python 3.10+ — ver requirements.txt
"""

import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path

import yaml
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from scraper import Oferta, ejecutar_radar

# ------------------------------------------------------------------
# Configuración
# ------------------------------------------------------------------
load_dotenv()
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
if not TOKEN:
    raise SystemExit("Falta TELEGRAM_BOT_TOKEN (en el entorno o en .env)")

CONFIG_PATH = Path(os.environ.get("RADAR_CONFIG", "config.yaml"))
if not CONFIG_PATH.exists():
    ejemplo = CONFIG_PATH.with_name("config.example.yaml")
    if ejemplo.exists():
        shutil.copy(ejemplo, CONFIG_PATH)
        print(f"[setup] No existía config.yaml — se creó una copia de {ejemplo.name}")
with open(CONFIG_PATH, encoding="utf-8") as fh:
    CFG = yaml.safe_load(fh)

ARCHIVO_OFERTAS = Path(CFG["bot"].get("archivo_ofertas", "ultimas_ofertas.json"))

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("radar.bot")

_radar_lock = threading.Lock()


# ------------------------------------------------------------------
# Persistencia mínima (últimas ofertas + ya notificadas)
# ------------------------------------------------------------------
def cargar_ofertas() -> list[dict]:
    if ARCHIVO_OFERTAS.exists():
        try:
            return json.loads(ARCHIVO_OFERTAS.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
    return []


def guardar_ofertas(ofertas: list[Oferta]) -> None:
    data = [o.__dict__ for o in ofertas]
    ARCHIVO_OFERTAS.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ------------------------------------------------------------------
# Formato de mensajes
# ------------------------------------------------------------------
def formatear_oferta(i: int, o: Oferta | dict) -> str:
    get = (lambda k: o.get(k, "")) if isinstance(o, dict) else (lambda k: getattr(o, k, ""))
    lineas = [f"📡 OFERTA {i} — {get('titulo')}"]
    if get("presupuesto"):
        lineas.append(f"💰 {get('presupuesto')}")
    if get("propuestas"):
        lineas.append(f"👥 Propuestas: {get('propuestas')}")
    if get("publicado"):
        lineas.append(f"🕐 {get('publicado')}")
    lineas.append(get("link"))
    return "\n".join(lineas)


async def enviar_largo(update: Update, titulo: str, bloques: list[str]) -> None:
    """Envía bloques respetando el límite de 4096 caracteres de Telegram."""
    mensaje = titulo
    for bloque in bloques:
        if len(mensaje) + len(bloque) + 2 > 3800:
            await update.message.reply_text(mensaje)
            mensaje = bloque
        else:
            mensaje += "\n\n" + bloque
    await update.message.reply_text(mensaje)


# ------------------------------------------------------------------
# Comandos
# ------------------------------------------------------------------
AYUDA = (
    "🤖 *Radar de ofertas freelance*\n\n"
    "/radar — ejecuta la búsqueda ahora\n"
    "/ofertas — reenvía las últimas ofertas encontradas\n"
    "/perfil — muestra el perfil configurado\n"
    "/ayuda — esta ayuda"
)


async def cmd_ayuda(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(AYUDA, parse_mode="Markdown")


async def cmd_perfil(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    p = CFG["perfil"]
    texto = (
        f"👤 *{p['nombre']}* — {p['titulo']}\n"
        f"🔗 {p['github']}\n"
        f"📝 {p.get('resumen', '')}\n\n"
        f"🔍 Búsquedas: {', '.join(CFG['busquedas'])}\n"
        f"✅ Keywords incluir: {len(CFG['filtros']['incluir'])}\n"
        f"🚫 Keywords excluir: {len(CFG['filtros']['excluir'])}"
    )
    await update.message.reply_text(texto, parse_mode="Markdown")


async def cmd_ofertas(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    data = cargar_ofertas()
    if not data:
        await update.message.reply_text(
            "Todavía no hay ofertas guardadas. Ejecutá /radar primero."
        )
        return
    bloques = [formatear_oferta(i + 1, o) for i, o in enumerate(data)]
    await enviar_largo(update, f"📋 Últimas ofertas ({len(data)}):", bloques)


async def cmd_radar(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _radar_lock.acquire(blocking=False):
        await update.message.reply_text("⏳ Ya hay un radar en ejecución, esperá un momento…")
        return
    await update.message.reply_text("🔎 Ejecutando radar… esto tarda ~1 minuto.")
    try:
        ofertas = await _run_in_thread(ejecutar_radar, CFG)
        guardar_ofertas(ofertas)
        if not ofertas:
            await update.message.reply_text(
                "😕 No encontré ofertas que encajen con tu stack en esta pasada."
            )
            return
        bloques = [formatear_oferta(i + 1, o) for i, o in enumerate(ofertas)]
        await enviar_largo(update, f"📡 Radar — {len(ofertas)} ofertas en tu stack:", bloques)
    except Exception as e:  # noqa: BLE001
        log.exception("Error en /radar")
        await update.message.reply_text(f"⚠️ Error ejecutando el radar: {e}")
    finally:
        _radar_lock.release()


async def _run_in_thread(fn, *args):
    import asyncio
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, fn, *args)


# ------------------------------------------------------------------
# Radar automático en segundo plano (opcional)
# ------------------------------------------------------------------
async def radar_automatico(ctx: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not chat_id:
        return
    ofertas = await _run_in_thread(ejecutar_radar, CFG)
    if CFG["bot"].get("solo_nuevas", True):
        conocidas = {o["link"] for o in cargar_ofertas()}
        nuevas = [o for o in ofertas if o.link not in conocidas]
    else:
        nuevas = ofertas
    if nuevas:
        guardar_ofertas(ofertas)
        texto = "\n\n".join(
            formatear_oferta(i + 1, o) for i, o in enumerate(nuevas)
        )
        await ctx.bot.send_message(
            chat_id=chat_id, text=f"🚨 {len(nuevas)} oferta(s) NUEVA(S):\n\n{texto[:3800]}"
        )


def main() -> None:
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler(["start", "ayuda", "help"], cmd_ayuda))
    app.add_handler(CommandHandler("radar", cmd_radar))
    app.add_handler(CommandHandler("ofertas", cmd_ofertas))
    app.add_handler(CommandHandler("perfil", cmd_perfil))

    minutos = int(CFG["bot"].get("radar_automatico_minutos", 0))
    if minutos > 0 and os.environ.get("TELEGRAM_CHAT_ID"):
        app.job_queue.run_repeating(radar_automatico, interval=minutos * 60, first=30)
        log.info("Radar automático cada %d minutos", minutos)

    log.info("Bot iniciado (polling). Perfil: %s", CFG["perfil"]["nombre"])
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
