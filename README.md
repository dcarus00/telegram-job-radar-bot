# 📡 telegram-job-radar-bot

Bot de Telegram que monitorea ofertas freelance (Workana), **filtra por tu stack técnico** y te avisa solo lo que te sirve. Sin ruido, sin desarrollo web, sin WordPress.

Pensado para freelancers técnicos (sysadmin, DevOps, infra, redes) que no quieren revisar 50 ofertas irrelevantes por día.

## ✨ Qué hace

- `/radar` — busca ofertas **ahora** y te devuelve las que encajan con tu stack, con link directo, presupuesto y cantidad de propuestas.
- `/ofertas` — reenvía las últimas encontradas.
- `/perfil` — muestra tu configuración actual.
- **Radar automático** (opcional): corre cada X minutos en segundo plano y te avisa solo ofertas **nuevas**.
- **Todo se configura desde `config.yaml`**: búsquedas, keywords de inclusión/exclusión, presupuesto mínimo. No hay que tocar el código.

## 🚀 Instalación

```bash
git clone https://github.com/dcarus00/telegram-job-radar-bot.git
cd telegram-job-radar-bot
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

## ⚙️ Configuración (3 pasos)

**1. Creá tu bot** con [@BotFather](https://t.me/BotFather) (`/newbot`) y copiá el token.

**2. Variables de entorno:**

```bash
cp .env.example .env
# editá .env con tu TELEGRAM_BOT_TOKEN
```

**3. Tu perfil y filtros:**

```bash
cp config.example.yaml config.yaml
# editá config.yaml: búsquedas, keywords a incluir/excluir, presupuesto mínimo
```

El archivo `config.yaml` es el corazón del bot. Ejemplo mínimo:

```yaml
busquedas:
  - "sysadmin"
  - "devops"

filtros:
  incluir: ["linux", "docker", "aws"]      # al menos una debe aparecer
  excluir: ["wordpress", "laravel"]        # si aparece alguna, se descarta

presupuesto_minimo_usd: 100                # 0 = sin filtro
```

## ▶️ Uso

```bash
python bot.py
```

Escribile a tu bot en Telegram: `/radar` y listo.

### Obtener tu chat_id (solo para el radar automático)

1. Escribile cualquier cosa a tu bot.
2. Visitá `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`
3. Copiá el `chat.id` y ponelo en `.env` como `TELEGRAM_CHAT_ID`.
4. En `config.yaml`, activá `radar_automatico_minutos: 60` (o el intervalo que quieras).

## 🧩 Correr como servicio (systemd)

```bash
sudo mkdir -p /opt && sudo cp -r . /opt/telegram-job-radar-bot
sudo cp telegram-job-radar-bot.service /etc/systemd/system/
# editá el .service: User= y rutas si difieren
sudo systemctl enable --now telegram-job-radar-bot
journalctl -u telegram-job-radar-bot -f   # logs en vivo
```

Corre en cualquier Linux: tu PC, un VPS (Hetzner, Oracle Cloud free tier) o una Raspberry Pi.

## 🗂️ Estructura

```
├── bot.py                 # Bot de Telegram (comandos, envío de mensajes)
├── scraper.py             # Scraper de Workana + filtro de stack
├── config.example.yaml    # ⭐ Perfil, búsquedas y filtros (copiar a config.yaml)
├── .env.example           # Token del bot y chat_id
├── requirements.txt
├── telegram-job-radar-bot.service  # Servicio systemd
└── README.md
```

## 🔒 Notas

- `config.yaml`, `.env` y `ultimas_ofertas.json` están en `.gitignore`: tus tokens y tu configuración personal no se suben al repo.
- El scraper usa las búsquedas públicas de Workana (sin login) con pausas entre consultas para ser amable con el sitio.
- Si Workana cambia su HTML, el parseo puede necesitar ajustes — el código del scraper es corto y está comentado.

## 🛣️ Ideas a futuro

- [ ] Soporte para más plataformas (Upwork, Freelancer)
- [ ] Generación de carta de propuesta por oferta
- [ ] Filtro por país del cliente

---

Hecho por [Diego Caruso](https://github.com/dcarus00) — Sysadmin/DevOps freelance. Si te sirve, dejale una ⭐.
