"""
telegram-job-radar-bot — scraper de Workana.

Descarga las páginas de búsqueda públicas y extrae las ofertas
(título, link, presupuesto, propuestas, descripción, país).
No requiere login: usa las búsquedas públicas del sitio.
"""

import re
import time
import logging
from dataclasses import dataclass, field

import requests
from bs4 import BeautifulSoup

log = logging.getLogger("radar.scraper")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}


@dataclass
class Oferta:
    titulo: str
    link: str
    descripcion: str = ""
    presupuesto: str = ""
    propuestas: str = ""
    pais: str = ""
    publicado: str = ""

    @property
    def id(self) -> str:
        """Identificador estable: el slug de la URL."""
        return self.link.rstrip("/").split("/")[-1]

    @property
    def texto(self) -> str:
        return f"{self.titulo} {self.descripcion}".lower()

    def presupuesto_min(self) -> int:
        """Primer número del rango de presupuesto (0 si no hay)."""
        nums = re.findall(r"([\d.]+)", self.presupuesto.replace(",", ""))
        try:
            return int(float(nums[0]))
        except (IndexError, ValueError):
            return 0


def _extraer_presupuesto(article) -> str:
    m = re.search(r"USD\s?[\d.,]+\s?[-–a-zA-Z/ ]*[\d.,/a-zA-Z ]*", article.get_text(" "))
    return m.group(0).strip() if m else ""


def buscar_workana(query: str, url_base: str, max_resultados: int = 10) -> list[Oferta]:
    """Devuelve las ofertas de una búsqueda pública de Workana."""
    url = f"{url_base}{requests.utils.quote(query)}"
    ofertas: list[Oferta] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as e:
        log.warning("Error descargando '%s': %s", query, e)
        return ofertas

    soup = BeautifulSoup(resp.text, "html.parser")

    # Cada oferta tiene un h2/h3 con un enlace a /job/<slug>
    vistos = set()
    for a in soup.select('a[href*="/job/"]'):
        link = a["href"].split("?")[0]
        if link in vistos or "/job/" not in link:
            continue
        titulo = a.get_text(strip=True)
        if not titulo or len(titulo) < 8:
            continue
        vistos.add(link)

        # Contenedor de la tarjeta para extraer el resto de los datos
        card = a.find_parent(["article", "div", "li"]) or a.parent
        texto_card = card.get_text(" ", strip=True) if card else ""

        propuestas = ""
        m = re.search(r"Propuestas:\s*(\d+)", texto_card)
        if m:
            propuestas = m.group(1)

        publicado = ""
        m = re.search(r"Publicado:\s*([^|]+?)(?:Propuestas|$)", texto_card)
        if m:
            publicado = m.group(1).strip()

        desc = ""
        p = card.find("p") if card else None
        if p:
            desc = p.get_text(" ", strip=True)[:500]

        ofertas.append(
            Oferta(
                titulo=titulo,
                link=link,
                descripcion=desc,
                presupuesto=_extraer_presupuesto(card) if card else "",
                propuestas=propuestas,
                publicado=publicado,
            )
        )
        if len(ofertas) >= max_resultados:
            break

    log.info("Query '%s': %d ofertas crudas", query, len(ofertas))
    # Pequeña pausa para ser amables con el sitio
    time.sleep(2)
    return ofertas


def es_relevante(oferta: Oferta, incluir: list[str], excluir: list[str],
                 presupuesto_minimo: int = 0) -> bool:
    """Aplica el filtro de stack definido en config.yaml."""
    texto = oferta.texto
    if any(k.lower() in texto for k in excluir):
        return False
    if not any(k.lower() in texto for k in incluir):
        return False
    if presupuesto_minimo > 0:
        pmin = oferta.presupuesto_min()
        if 0 < pmin < presupuesto_minimo:
            return False
    return True


def ejecutar_radar(cfg: dict) -> list[Oferta]:
    """Corre todas las búsquedas y devuelve ofertas relevantes sin duplicados."""
    f = cfg["filtros"]
    w = cfg["workana"]
    pmin = int(cfg.get("presupuesto_minimo_usd", 0))
    relevantes: dict[str, Oferta] = {}

    for query in cfg["busquedas"]:
        for o in buscar_workana(query, w["url_base"], int(w.get("max_por_busqueda", 10))):
            if o.id not in relevantes and es_relevante(
                o, f["incluir"], f["excluir"], pmin
            ):
                relevantes[o.id] = o

    return list(relevantes.values())
