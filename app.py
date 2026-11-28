import base64
from collections import deque
import io
import json
import mimetypes
import os
import urllib.error
import urllib.request
from datetime import datetime
from PIL import Image
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="♻️ EcoGuia Arcade — Coleta Seletiva",
    page_icon="♻️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PASTA_RAIZ = os.path.dirname(os.path.abspath(__file__))
PASTA_ASSETS = os.path.join(PASTA_RAIZ, "dependencias")

GITHUB_TOKEN = st.secrets.get("GITHUB_TOKEN", "")
GITHUB_REPO = st.secrets.get("GITHUB_REPO", "LuanLindolfo/coleta_seletiva")
GITHUB_FILE_PATH = "ranking.json"
APP_URL_DEFAULT = st.secrets.get("APP_URL", "")


# ==============================================================================
# LEITURA DO RANKING NO GITHUB (TOP 5 POR MODO, MELHOR RECORDE POR JOGADOR)
# ==============================================================================
def ler_ranking_github():
    """Lê o ranking.json e separa o Top 5 único de cada modo."""
    por_modo = {"campanha": [], "infinito": [], "tempo": []}
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return por_modo, None, "GITHUB_TOKEN ou GITHUB_REPO não configurados nos Secrets do Streamlit."

    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{GITHUB_FILE_PATH}?t={int(datetime.now().timestamp())}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Cache-Control": "no-cache",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            conteudo_decodificado = base64.b64decode(payload["content"]).decode("utf-8")
            dados = json.loads(conteudo_decodificado)
            if not isinstance(dados, list):
                dados = []

            dados.sort(
                key=lambda x: (
                    -int(x.get("pontos", 0)),
                    -int(x.get("fase", 1)),
                    x.get("data", ""),
                )
            )

            for m in ("campanha", "infinito", "tempo"):
                vistos = set()
                lista_m = []
                for item in dados:
                    modo_item = str(item.get("modo", "campanha")).strip().lower()
                    if modo_item != m:
                        continue
                    chave = str(item.get("nome", "")).strip().lower()
                    if chave and chave not in vistos:
                        vistos.add(chave)
                        lista_m.append(item)
                por_modo[m] = lista_m[:5]

            return por_modo, payload["sha"], None
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", errors="ignore")
        if e.code == 404:
            return por_modo, None, None
        return por_modo, None, f"Erro HTTP {e.code}: {detalhe}"
    except Exception as e:
        return por_modo, None, f"Erro de conexão com GitHub: {e}"


# ==============================================================================
# RECORTE AUTOMÁTICO DAS SPRITE SHEETS E REMOÇÃO DE FUNDO XADREZ/BRANCO
# ==============================================================================
def _pil_para_data_uri(img: Image.Image, formato: str = "PNG") -> str:
    buf = io.BytesIO()
    if formato.upper() == "JPEG":
        img = img.convert("RGB")
        img.save(buf, format="JPEG", quality=92)
        mime = "image/jpeg"
    else:
        img.save(buf, format="PNG")
        mime = "image/png"
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:{mime};base64,{b64}"


def _remover_fundo_xadrez_bordas(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    w, h = rgba.size
    pixels = rgba.load()
    visitado = [[False] * w for _ in range(h)]
    fila = deque()

    def eh_pixel_fundo(r, g, b, a):
        if a < 20:
            return True
        if max(r, g, b) - min(r, g, b) <= 18 and min(r, g, b) >= 185:
            return True
        return False

    for x in range(w):
        for y in (0, h - 1):
            if eh_pixel_fundo(*pixels[x, y]):
                visitado[y][x] = True
                fila.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not visitado[y][x] and eh_pixel_fundo(*pixels[x, y]):
                visitado[y][x] = True
                fila.append((x, y))

    while fila:
        cx, cy = fila.popleft()
        pixels[cx, cy] = (255, 255, 255, 0)
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < w and 0 <= ny < h and not visitado[ny][nx]:
                if eh_pixel_fundo(*pixels[nx, ny]):
                    visitado[ny][nx] = True
                    fila.append((nx, ny))

    bbox = rgba.getbbox()
    return rgba.crop(bbox) if bbox else rgba


def _recortar_relativo(
    img: Image.Image,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    transparente: bool = True,
    aparar_borda: bool = True,
) -> Image.Image:
    w, h = img.size
    box = (int(w * x1), int(h * y1), int(w * x2), int(h * y2))
    recorte = img.crop(box)
    if transparente:
        recorte = _remover_fundo_xadrez_bordas(recorte)
    elif aparar_borda:
        bbox = recorte.convert("RGBA").getbbox()
        if bbox:
            recorte = recorte.crop(bbox)
    return recorte


def _arquivo_bruto_data_uri(nome_arquivo: str) -> str:
    caminho = os.path.join(PASTA_ASSETS, nome_arquivo)
    if not os.path.exists(caminho):
        return ""
    mime, _ = mimetypes.guess_type(caminho)
    if nome_arquivo.lower().endswith(".wav"):
        mime = "audio/wav"
    elif not mime:
        mime = "application/octet-stream"
    with open(caminho, "rb") as f:
        return f"data:{mime};base64,{base64.b64encode(f.read()).decode('utf-8')}"


@st.cache_data(show_spinner=False)
def carregar_e_recortar_dependencias():
    avisos = []
    uris = {
        "tela_inicio": _arquivo_bruto_data_uri("tela_início.jpg"),
        "bg_jogo_1": "",
        "bg_jogo_2": "",
        "bg_fim": "",
        "bg_vitoria": "",
        "botao_espaco": "",
        "barril_toxico": "",
        "lixeira": [],
        "lixo": [],
        "extras": {},
        "banners_erro": [],
        "banners_dica": [],
        "mascotes": [],
        "som_acerto": _arquivo_bruto_data_uri("cfc50a412483f6aadb83adeff596052e.wav"),
        "som_erro": _arquivo_bruto_data_uri("768bd6a764ab62a6a6764e4147c3e615.wav"),
        "som_fim": _arquivo_bruto_data_uri("e3635ab50a93193e53cd16f047446add.wav"),
        "som_vitoria": _arquivo_bruto_data_uri("b8251bb11c300af3582aba1239082d41.wav"),
    }

    def abrir_img(nome):
        p = os.path.join(PASTA_ASSETS, nome)
        if not os.path.exists(p):
            return None
        return Image.open(p).convert("RGBA")

    img_ui = abrir_img("Interface Eco Gamer em Português_2.png") or abrir_img(
        "Interface Eco Gamer em Português.png"
    )
    if img_ui:
        uris["bg_jogo_1"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.022, 0.032, 0.484, 0.382, transparente=False, aparar_borda=False),
            "JPEG",
        )
        uris["bg_jogo_2"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.512, 0.022, 0.978, 0.378, transparente=False, aparar_borda=False),
            "JPEG",
        )
        uris["bg_fim"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.022, 0.412, 0.482, 0.780, transparente=False, aparar_borda=False),
            "JPEG",
        )
        uris["bg_vitoria"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.514, 0.412, 0.978, 0.780, transparente=False, aparar_borda=False),
            "JPEG",
        )
        uris["botao_espaco"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.290, 0.800, 0.710, 0.970, transparente=True),
            "PNG",
        )
    else:
        avisos.append("Interface Eco Gamer em Português.png")

    img_lix = abrir_img("Lixeiras Coloridas para Reciclagem.png")
    if img_lix:
        faixas_x = [(0.01, 0.205), (0.205, 0.402), (0.402, 0.598), (0.598, 0.795), (0.795, 0.99)]
        for x1, x2 in faixas_x:
            rec = _recortar_relativo(img_lix, x1, 0.10, x2, 0.88, transparente=True)
            uris["lixeira"].append(_pil_para_data_uri(rec))
    else:
        avisos.append("Lixeiras Coloridas para Reciclagem.png")

    img_itens = abrir_img("Ícones Coloridos de Reciclagem.png")
    if img_itens:
        coords_itens = [
            (0.01, 0.14, 0.21, 0.45),
            (0.20, 0.16, 0.43, 0.47),
            (0.43, 0.09, 0.58, 0.48),
            (0.58, 0.19, 0.74, 0.48),
            (0.73, 0.11, 0.86, 0.48),
            (0.85, 0.18, 0.98, 0.48),
            (0.10, 0.56, 0.28, 0.91),
            (0.30, 0.57, 0.48, 0.90),
            (0.50, 0.53, 0.68, 0.90),
            (0.69, 0.52, 0.92, 0.90),
        ]
        for x1, y1, x2, y2 in coords_itens:
            rec = _recortar_relativo(img_itens, x1, y1, x2, y2, transparente=True)
            uris["lixo"].append(_pil_para_data_uri(rec))
    else:
        avisos.append("Ícones Coloridos de Reciclagem.png")

    img_pw = abrir_img("Conjunto de power-ups cartunescos para jogo.png")
    if img_pw:
        mapa_pw = {
            "coringa": (0.02, 0.04, 0.28, 0.45),
            "vida": (0.29, 0.05, 0.53, 0.44),
            "ima": (0.54, 0.06, 0.79, 0.53),
            "escudo": (0.78, 0.03, 0.99, 0.42),
            "freeze": (0.03, 0.53, 0.32, 0.94),
            "pizza": (0.33, 0.51, 0.65, 0.94),
            "saco": (0.67, 0.48, 0.96, 0.92),
        }
        for chave, (x1, y1, x2, y2) in mapa_pw.items():
            rec = _recortar_relativo(img_pw, x1, y1, x2, y2, transparente=True)
            uris["extras"][chave] = _pil_para_data_uri(rec)
    else:
        avisos.append("Conjunto de power-ups cartunescos para jogo.png")

    img_barril = abrir_img("Barril Tóxico com Slime Neon.png")
    if img_barril:
        uris["barril_toxico"] = _pil_para_data_uri(_remover_fundo_xadrez_bordas(img_barril))
    else:
        avisos.append("Barril Tóxico com Slime Neon.png")

    img_err = abrir_img("Banners Gamificados de Reciclagem.png")
    if img_err:
        coords_banners = [
            (0.015, 0.05, 0.495, 0.37),
            (0.505, 0.05, 0.985, 0.37),
            (0.015, 0.37, 0.495, 0.68),
            (0.505, 0.37, 0.985, 0.68),
            (0.240, 0.68, 0.760, 0.98),
        ]
        for x1, y1, x2, y2 in coords_banners:
            rec = _recortar_relativo(img_err, x1, y1, x2, y2, transparente=True)
            uris["banners_erro"].append(_pil_para_data_uri(rec))
    else:
        avisos.append("Banners Gamificados de Reciclagem.png")

    img_dica = abrir_img("Banners Coloridos da Reciclagem.png")
    if img_dica:
        coords_dicas = [
            (0.02, 0.02, 0.495, 0.34),
            (0.51, 0.01, 0.985, 0.34),
            (0.02, 0.34, 0.495, 0.66),
            (0.51, 0.34, 0.985, 0.66),
            (0.24, 0.66, 0.760, 0.98),
        ]
        for x1, y1, x2, y2 in coords_dicas:
            rec = _recortar_relativo(img_dica, x1, y1, x2, y2, transparente=True)
            uris["banners_dica"].append(_pil_para_data_uri(rec))
    else:
        avisos.append("Banners Coloridos da Reciclagem.png")

    img_turma = abrir_img("Turma Eco_ Evolução e Amigos.png")
    if img_turma:
        coords_mascotes = [
            (0.09, 0.05, 0.33, 0.51),
            (0.35, 0.01, 0.62, 0.51),
            (0.62, 0.01, 0.92, 0.52),
            (0.04, 0.51, 0.27, 0.99),
            (0.27, 0.51, 0.50, 0.99),
            (0.50, 0.51, 0.74, 0.99),
            (0.74, 0.51, 0.96, 0.99),
        ]
        for x1, y1, x2, y2 in coords_mascotes:
            rec = _recortar_relativo(img_turma, x1, y1, x2, y2, transparente=True)
            uris["mascotes"].append(_pil_para_data_uri(rec))
    else:
        avisos.append("Turma Eco_ Evolução e Amigos.png")

    return uris, avisos


assets_uri, arquivos_em_falta = carregar_e_recortar_dependencias()


# ==============================================================================
# DESIGN SYSTEM NEO-CARTOON / PLAYFUL UI
# ==============================================================================
st.html(
    """
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@600;700&family=Nunito:wght@600;700;800;900&display=swap" rel="stylesheet" />

    <style>
      :root {
        --ink: #1E293B;
        --border-ink: 3px solid #1E293B;
        --border-ink-thick: 4px solid #1E293B;
        --gloss-top: inset 0 4px 0 rgba(255, 255, 255, 0.42);
        --gloss-subtle: inset 0 3px 0 rgba(255, 255, 255, 0.65);

        --sky-soft: #E0F2FE;
        --cream-soft: #FEFCE8;

        --eco-green: #22C55E;
        --eco-blue: #2563EB;
        --eco-red: #EF4444;
        --eco-yellow: #FACC15;
        --eco-brown: #92400E;
      }

      header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0px !important;
      }
      #MainMenu, footer {
        visibility: hidden;
      }

      .stApp {
        background-color: var(--sky-soft);
        background-image:
          linear-gradient(180deg, #BAE6FD 0%, #E0F2FE 35%, #FEFCE8 100%),
          radial-gradient(rgba(30, 41, 59, 0.06) 1.5px, transparent 1.5px);
        background-size: 100% 100%, 24px 24px;
        color: var(--ink) !important;
        font-family: 'Nunito', sans-serif;
      }

      .block-container {
        max-width: 1020px !important;
        padding-top: 1.1rem !important;
        padding-bottom: 2.5rem !important;
        margin: 0 auto !important;
      }

      .stApp label, .stApp p, .stApp span, .stMarkdown {
        color: var(--ink) !important;
      }

      .hud-header {
        width: 100%;
        margin: 0 auto 14px auto;
        background: var(--eco-green);
        border: var(--border-ink-thick);
        border-radius: 24px;
        padding: 16px 24px;
        text-align: center;
        box-shadow: 0 7px 0 var(--ink), var(--gloss-top);
      }

      .hud-header h1 {
        font-family: 'Fredoka', sans-serif;
        font-weight: 700;
        margin: 0 0 10px 0;
        font-size: clamp(1.35rem, 2.8vw, 1.9rem);
        color: #FFFFFF !important;
        text-shadow:
          -2px -2px 0 #1E293B,
           2px -2px 0 #1E293B,
          -2px  2px 0 #1E293B,
           2px  2px 0 #1E293B,
           0px  4px 0 #1E293B;
      }

      .hud-header p {
        display: inline-block;
        margin: 0;
        background: var(--cream-soft);
        color: var(--ink) !important;
        border: var(--border-ink);
        border-radius: 16px;
        padding: 7px 16px;
        font-size: 0.88rem;
        font-weight: 800;
        box-shadow: 0 4px 0 var(--ink);
      }

      .kbd-tag {
        display: inline-block;
        background: var(--eco-yellow);
        border: 2px solid var(--ink);
        border-radius: 7px;
        padding: 0 6px;
        font-family: 'Fredoka', sans-serif;
        font-size: 0.8rem;
        font-weight: 700;
        color: var(--ink) !important;
        box-shadow: 0 2px 0 var(--ink);
      }

      .bin-legend-grid {
        width: 100%;
        margin: 0 auto 18px auto;
        display: grid;
        grid-template-columns: repeat(5, 1fr);
        gap: 10px;
      }

      .bin-pill {
        font-family: 'Fredoka', sans-serif;
        font-weight: 700;
        font-size: 0.9rem;
        text-align: center;
        padding: 9px 6px;
        border: var(--border-ink);
        border-radius: 999px;
        color: #FFFFFF !important;
        text-transform: uppercase;
        box-shadow: 0 4px 0 var(--ink), var(--gloss-top);
        text-shadow:
          -1.5px -1.5px 0 #1E293B,
           1.5px -1.5px 0 #1E293B,
          -1.5px  1.5px 0 #1E293B,
           1.5px  1.5px 0 #1E293B,
           0px    2px   0 #1E293B;
      }

      .bin-1 { background: var(--eco-blue); }
      .bin-2 { background: var(--eco-red); }
      .bin-3 { background: var(--eco-green); }
      .bin-4 { background: var(--eco-yellow); }
      .bin-5 { background: var(--eco-brown); }

      .st-key-ranking_panel {
        max-width: 820px;
        margin: 22px auto 0 auto;
        background: var(--cream-soft);
        border: var(--border-ink-thick);
        border-radius: 24px;
        padding: 20px 24px;
        box-shadow: 0 8px 0 var(--ink), var(--gloss-subtle);
      }

      .st-key-ranking_panel h2,
      .st-key-ranking_panel h3 {
        color: var(--ink) !important;
        font-family: 'Fredoka', sans-serif !important;
        margin-top: 0 !important;
      }

      div[data-testid="stAlert"] {
        background-color: #FFFFFF !important;
        border: var(--border-ink) !important;
        border-radius: 14px !important;
        box-shadow: 0 4px 0 var(--ink) !important;
      }

      .st-key-btn_refresh_rank button {
        font-family: 'Fredoka', sans-serif !important;
        font-weight: 700 !important;
        background: var(--eco-green) !important;
        border: var(--border-ink) !important;
        border-radius: 999px !important;
        box-shadow: 0 4px 0 var(--ink), var(--gloss-top) !important;
      }
      .st-key-btn_refresh_rank button p {
        color: #FFFFFF !important;
        text-shadow: 0 1.5px 0 var(--ink) !important;
      }

      .st-key-input_apelido input,
      .st-key-select_modo div[data-baseweb="select"] > div {
        background-color: #FFFFFF !important;
        border: var(--border-ink) !important;
        border-radius: 14px !important;
        color: var(--ink) !important;
        font-family: 'Nunito', sans-serif !important;
        font-weight: 800 !important;
        box-shadow: 0 4px 0 var(--ink) !important;
      }

      .podium-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 12px 16px;
        border-radius: 16px;
        margin-bottom: 10px;
        background: #FFFFFF;
        border: var(--border-ink);
        font-weight: 800;
        box-shadow: 0 4px 0 var(--ink);
      }
      .podium-1 { background: linear-gradient(180deg, #FEF08A 0%, #FDE047 100%); }
      .podium-2 { background: linear-gradient(180deg, #F1F5F9 0%, #E2E8F0 100%); }
      .podium-3 { background: linear-gradient(180deg, #FED7AA 0%, #FDBA74 100%); }

      .podium-pts {
        font-family: 'Fredoka', sans-serif;
        font-weight: 700;
        font-size: 1.05rem;
        color: #FFFFFF !important;
        background: var(--eco-blue);
        padding: 4px 14px;
        border-radius: 999px;
        border: 2.5px solid var(--ink);
        box-shadow: 0 3px 0 var(--ink);
        text-shadow: 0 1.5px 0 var(--ink);
      }

      div[data-baseweb="tab-list"] {
        justify-content: center !important;
        gap: 12px !important;
        border-bottom: none !important;
        margin-bottom: 12px !important;
      }

      button[data-baseweb="tab"] {
        font-family: 'Fredoka', sans-serif !important;
        font-weight: 700 !important;
        font-size: 1rem !important;
        background: #FFFFFF !important;
        border: var(--border-ink) !important;
        border-radius: 999px !important;
        padding: 9px 22px !important;
        box-shadow: 0 4px 0 var(--ink) !important;
      }

      button[data-baseweb="tab"][aria-selected="true"] {
        background: var(--eco-yellow) !important;
        box-shadow: 0 6px 0 var(--ink), var(--gloss-subtle) !important;
      }

      .wiki-card {
        background: #FFFFFF;
        border: var(--border-ink);
        border-radius: 22px;
        padding: 18px;
        height: 100%;
        font-weight: 700;
        box-shadow: 0 6px 0 var(--ink), var(--gloss-subtle);
      }
      .wiki-card h4 {
        font-family: 'Fredoka', sans-serif;
        font-size: 1.2rem;
        margin-top: 0;
        margin-bottom: 8px;
      }
    </style>

    <div class="hud-header">
      <h1>♻️ DESAFIO DA COLETA SELETIVA — EDIÇÃO EVOLUÍDA</h1>
      <p>
        📱 <b>Mobile:</b> Arraste e toque nas lixeiras &nbsp;•&nbsp;
        💻 <b>PC:</b> <span class="kbd-tag">◀ ▶</span> / <span class="kbd-tag">A-D</span> e <span class="kbd-tag">1</span> a <span class="kbd-tag">5</span> &nbsp;•&nbsp;
        <span class="kbd-tag">P</span> Pausar &nbsp;•&nbsp; <span class="kbd-tag">M</span> Som
      </p>
    </div>

    <div class="bin-legend-grid">
      <div class="bin-pill bin-1">1 · Papel</div>
      <div class="bin-pill bin-2">2 · Plástico</div>
      <div class="bin-pill bin-3">3 · Vidro</div>
      <div class="bin-pill bin-4">4 · Metal</div>
      <div class="bin-pill bin-5">5 · Orgânico</div>
    </div>
    """
)

if arquivos_em_falta:
    st.warning("Arquivos não encontrados em `dependencias/`: " + ", ".join(arquivos_em_falta))


# ==============================================================================
# ABAS PRINCIPAIS: JOGO + PÓDIO | ÁLBUM DA TURMA & ENCICLOPÉDIA
# ==============================================================================
aba_jogar, aba_guia = st.tabs(["🎮 Jogar & Pódio Oficial", "🏆 Álbum Turma Eco & Guia"])

with aba_jogar:
    _, col_ctrl, _ = st.columns([0.1, 1, 0.1])
    with col_ctrl:
        c_nome, c_modo = st.columns([1.2, 1])
        with c_nome:
            nome_jogador = st.text_input(
                "👤 Seu apelido (salva automaticamente seu progresso e checkpoint):",
                value=st.session_state.get("apelido_persistido", ""),
                max_chars=20,
                placeholder="Digite seu nome para carregar ou iniciar...",
                key="input_apelido",
            )
        with c_modo:
            modo_label = st.selectbox(
                "🕹️ Modo de Jogo:",
                [
                    "🚩 Campanha (5 Fases / 40 pts)",
                    "♾️ Infinito (Arcade)",
                    "⏱️ Contra o Relógio (60s)",
                ],
                key="select_modo",
            )

    nome_seguro = (nome_jogador or "").strip()[:20]
    if nome_seguro:
        st.session_state["apelido_persistido"] = nome_seguro

    modo_codigo = (
        "campanha"
        if "Campanha" in modo_label
        else ("infinito" if "Infinito" in modo_label else "tempo")
    )

    html_jogo = """
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
      <meta charset="utf-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
      <link rel="preconnect" href="https://fonts.googleapis.com" />
      <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
      <link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@600;700&family=Nunito:wght@700;800;900&display=swap" rel="stylesheet" />
      <script src="https://cdnjs.cloudflare.com/ajax/libs/qrcode-generator/1.4.4/qrcode.min.js"></script>

      <style>
        :root {
          --ink: #1E293B;
          --border-ink: 3px solid #1E293B;
          --border-ink-thick: 4px solid #1E293B;
          --gloss-top: inset 0 4px 0 rgba(255, 255, 255, 0.42);
          --sky-bg: #E0F2FE;
          --cream-bg: #FEFCE8;
          --eco-green: #22C55E;
          --eco-blue: #2563EB;
          --eco-red: #EF4444;
          --eco-yellow: #FACC15;
          --eco-brown: #92400E;
        }

        * {
          box-sizing: border-box;
          -webkit-tap-highlight-color: transparent;
          user-select: none;
        }

        body {
          margin: 0;
          padding: 4px 8px 14px 8px;
          background: transparent;
          display: flex;
          flex-direction: column;
          align-items: center;
          font-family: 'Nunito', sans-serif;
          color: var(--ink);
          touch-action: manipulation;
          overflow: hidden;
        }

        .game-wrapper {
          position: relative;
          width: 100%;
          max-width: 900px;
          margin: 0 auto;
          display: flex;
          flex-direction: column;
          align-items: center;
          background: var(--cream-bg);
          border: var(--border-ink-thick);
          border-radius: 28px;
          padding: 14px;
          box-shadow: 0 9px 0 var(--ink), inset 0 4px 0 rgba(255, 255, 255, 0.7);
        }

        .canvas-frame {
          width: 100%;
          border: var(--border-ink-thick);
          border-radius: 22px;
          background: #7DD3FC;
          overflow: hidden;
          box-shadow: 0 6px 0 var(--ink);
        }

        .canvas-frame.fever-glow {
          border-color: #F59E0B;
          box-shadow: 0 0 0 4px #FACC15, 0 8px 0 var(--ink);
        }

        canvas {
          width: 100%;
          height: auto;
          aspect-ratio: 16 / 9;
          background: #7DD3FC;
          outline: none;
          touch-action: none;
          display: block;
        }

        #banner-aviso-nome {
          display: none;
          position: absolute;
          top: 42%;
          left: 50%;
          transform: translate(-50%, -50%);
          background: #FEF2F2;
          color: #B91C1C;
          font-family: 'Fredoka', sans-serif;
          font-weight: 700;
          font-size: 17px;
          padding: 14px 24px;
          border-radius: 20px;
          box-shadow: 0 7px 0 var(--ink);
          border: 4px solid var(--ink);
          z-index: 30;
          text-align: center;
        }

        #banner-status-podio {
          display: none;
          position: absolute;
          bottom: 172px;
          left: 50%;
          transform: translateX(-50%);
          background: var(--eco-yellow);
          color: var(--ink);
          font-family: 'Fredoka', sans-serif;
          font-weight: 700;
          font-size: 14.5px;
          padding: 9px 20px;
          border-radius: 999px;
          box-shadow: 0 5px 0 var(--ink);
          border: var(--border-ink);
          z-index: 20;
          white-space: nowrap;
        }

        .lixeiras-touch {
          display: grid;
          grid-template-columns: repeat(5, 1fr);
          gap: 10px;
          width: 100%;
          margin-top: 12px;
        }

        .btn-lixeira {
          border: var(--border-ink);
          border-radius: 16px;
          padding: 11px 6px;
          font-family: 'Fredoka', sans-serif;
          font-weight: 700;
          font-size: 15px;
          color: #FFFFFF;
          text-shadow:
            -1.5px -1.5px 0 #1E293B,
             1.5px -1.5px 0 #1E293B,
            -1.5px  1.5px 0 #1E293B,
             1.5px  1.5px 0 #1E293B,
             0px    2.5px 0 #1E293B;
          cursor: pointer;
          box-shadow: 0 5px 0 var(--ink), var(--gloss-top);
          text-align: center;
        }

        .b1 { background: var(--eco-blue); }
        .b2 { background: var(--eco-red); }
        .b3 { background: var(--eco-green); }
        .b4 { background: var(--eco-yellow); }
        .b5 { background: var(--eco-brown); }

        .btn-lixeira.ativa {
          outline: 3.5px solid var(--eco-yellow);
          outline-offset: 2px;
          filter: brightness(1.08);
        }

        .barra-inferior {
          margin-top: 12px;
          width: 100%;
          background: #FFFFFF;
          border: var(--border-ink);
          border-radius: 18px;
          padding: 9px 14px;
          box-shadow: 0 4px 0 var(--ink);
          display: flex;
          flex-wrap: wrap;
          justify-content: space-between;
          align-items: center;
          gap: 8px;
          font-size: 13.5px;
          font-weight: 800;
        }

        .acoes {
          display: flex;
          gap: 7px;
          flex-wrap: wrap;
        }

        .btn-mini {
          background: var(--sky-bg);
          color: var(--ink);
          border: 2.5px solid var(--ink);
          border-radius: 999px;
          padding: 7px 14px;
          font-family: 'Fredoka', sans-serif;
          font-size: 13.5px;
          font-weight: 700;
          cursor: pointer;
          box-shadow: 0 3px 0 var(--ink);
        }

        #btn-iniciar-top {
          background: var(--eco-green);
          color: #FFFFFF;
          text-shadow: 0 1.5px 0 var(--ink);
        }

        #btn-continuar-save {
          display: none;
          background: #F59E0B;
          color: #FFFFFF;
          text-shadow: 0 1.5px 0 var(--ink);
        }

        #btn-baixar-card {
          display: none;
          background: #2563EB;
          color: #FFFFFF;
          text-shadow: 0 1.5px 0 var(--ink);
        }

        .badges-strip {
          margin-top: 10px;
          width: 100%;
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
          justify-content: center;
        }

        .badge-pill {
          font-family: 'Fredoka', sans-serif;
          font-size: 12.5px;
          font-weight: 600;
          padding: 4px 12px;
          border-radius: 999px;
          background: #E2E8F0;
          border: 2px dashed #64748B;
          color: #475569;
        }

        .badge-pill.unlocked {
          background: var(--eco-yellow);
          border: 2px solid var(--ink);
          color: var(--ink);
          font-weight: 700;
          box-shadow: 0 3px 0 var(--ink);
        }
      </style>
    </head>
    <body>
      <div class="game-wrapper">
        <div class="canvas-frame" id="canvas-frame">
          <canvas id="game" width="800" height="450" tabindex="0"></canvas>
        </div>

        <div id="banner-aviso-nome">⚠️ Digite seu apelido no campo acima para liberar o início do jogo!</div>
        <div id="banner-status-podio">⏳ Verificando recorde no GitHub...</div>

        <div class="lixeiras-touch">
          <button type="button" class="btn-lixeira b1 ativa" data-tipo="1">1 · Papel</button>
          <button type="button" class="btn-lixeira b2" data-tipo="2">2 · Plástico</button>
          <button type="button" class="btn-lixeira b3" data-tipo="3">3 · Vidro</button>
          <button type="button" class="btn-lixeira b4" data-tipo="4">4 · Metal</button>
          <button type="button" class="btn-lixeira b5" data-tipo="5">5 · Orgânico</button>
        </div>

        <div class="barra-inferior">
          <span id="status-foco">Digite seu nome acima e clique em Jogar</span>
          <div class="acoes">
            <button class="btn-mini" id="btn-continuar-save" type="button">⏩ Continuar Save</button>
            <button class="btn-mini" id="btn-iniciar-top" type="button">▶ Novo Jogo</button>
            <button class="btn-mini" id="btn-baixar-card" type="button">📸 Card + QR Code</button>
            <button class="btn-mini" id="btn-pausar" type="button">⏸ Pausar</button>
            <button class="btn-mini" id="btn-mute" type="button">🔊 Som</button>
          </div>
        </div>

        <div class="badges-strip" id="badges-container"></div>
      </div>

      <script>
        (() => {
          const URIS = __ASSETS_URI__;
          const NOME_JOGADOR = __NOME_JOGADOR__;
          const MODO_JOGO = __MODO_JOGO__;
          const GH_TOKEN = __GH_TOKEN__;
          const GH_REPO = __GH_REPO__;
          const APP_URL_CONFIG = __APP_URL_DEFAULT__;

          const canvas = document.getElementById('game');
          const ctx = canvas.getContext('2d');
          const canvasFrame = document.getElementById('canvas-frame');

          const btnLixeiras = document.querySelectorAll('.btn-lixeira');
          const btnIniciar = document.getElementById('btn-iniciar-top');
          const btnContinuar = document.getElementById('btn-continuar-save');
          const btnBaixarCard = document.getElementById('btn-baixar-card');
          const btnPausar = document.getElementById('btn-pausar');
          const btnMute = document.getElementById('btn-mute');
          const statusFoco = document.getElementById('status-foco');
          const badgesContainer = document.getElementById('badges-container');
          const bannerPodio = document.getElementById('banner-status-podio');
          const bannerAvisoNome = document.getElementById('banner-aviso-nome');

          const INK = '#1E293B';

          // ==================================================================
          // DETECÇÃO AUTOMÁTICA DA URL OFICIAL DO APP STREAMLIT (PARA QR CODE)
          // ==================================================================
          function obterUrlOficialJogo() {
            if (APP_URL_CONFIG && APP_URL_CONFIG.trim().length > 0) {
              return APP_URL_CONFIG.trim().replace(/\/+$/, '');
            }
            try {
              if (window.top && window.top.location && window.top.location.origin && !window.top.location.origin.includes('null')) {
                return window.top.location.origin;
              }
            } catch (_) {}
            try {
              if (document.referrer) {
                const u = new URL(document.referrer);
                if (u.origin && !u.origin.includes('null')) return u.origin;
              }
            } catch (_) {}
            return 'https://coletaseletiva.streamlit.app';
          }

          // ==================================================================
          // SINTETIZADOR DE ÁUDIO WEB AUDIO API
          // ==================================================================
          let audioCtx = null;
          let muted = false;

          function tocarSintetizador(tipo, comboAtual = 1) {
            if (muted) return;
            try {
              if (!audioCtx) {
                audioCtx = new (window.AudioContext || window.webkitAudioContext)();
              }
              if (audioCtx.state === 'suspended') audioCtx.resume();
              const now = audioCtx.currentTime;
              const osc = audioCtx.createOscillator();
              const gain = audioCtx.createGain();
              osc.connect(gain);
              gain.connect(audioCtx.destination);

              if (tipo === 'troca') {
                osc.type = 'sine';
                osc.frequency.setValueAtTime(420, now);
                osc.frequency.exponentialRampToValueAtTime(580, now + 0.06);
                gain.gain.setValueAtTime(0.08, now);
                gain.gain.exponentialRampToValueAtTime(0.001, now + 0.07);
                osc.start(now);
                osc.stop(now + 0.07);
              } else if (tipo === 'combo') {
                const freqBase = Math.min(920, 440 + comboAtual * 35);
                osc.type = 'triangle';
                osc.frequency.setValueAtTime(freqBase, now);
                osc.frequency.exponentialRampToValueAtTime(freqBase * 1.25, now + 0.11);
                gain.gain.setValueAtTime(0.11, now);
                gain.gain.exponentialRampToValueAtTime(0.001, now + 0.12);
                osc.start(now);
                osc.stop(now + 0.12);
              } else if (tipo === 'powerup') {
                osc.type = 'sine';
                osc.frequency.setValueAtTime(523.25, now);
                osc.frequency.setValueAtTime(659.25, now + 0.07);
                osc.frequency.setValueAtTime(783.99, now + 0.14);
                gain.gain.setValueAtTime(0.12, now);
                gain.gain.exponentialRampToValueAtTime(0.001, now + 0.25);
                osc.start(now);
                osc.stop(now + 0.25);
              } else if (tipo === 'fever') {
                osc.type = 'sawtooth';
                osc.frequency.setValueAtTime(392, now);
                osc.frequency.setValueAtTime(523.25, now + 0.08);
                osc.frequency.setValueAtTime(659.25, now + 0.16);
                osc.frequency.setValueAtTime(1046.5, now + 0.24);
                gain.gain.setValueAtTime(0.10, now);
                gain.gain.exponentialRampToValueAtTime(0.001, now + 0.40);
                osc.start(now);
                osc.stop(now + 0.40);
              }
            } catch (_) {}
          }

          function loadImg(src) {
            const img = new Image();
            if (src) img.src = src;
            return img;
          }
          function loadAudio(src) {
            return src ? new Audio(src) : null;
          }

          function drawImageProporcional(img, cx, cy, maxW, maxH) {
            if (!img || !img.complete || !img.naturalWidth || !img.naturalHeight) return;
            const scale = Math.min(maxW / img.naturalWidth, maxH / img.naturalHeight);
            const w = img.naturalWidth * scale;
            const h = img.naturalHeight * scale;
            ctx.drawImage(img, cx - w / 2, cy - h / 2, w, h);
          }

          const imgs = {
            telaInicio: loadImg(URIS.tela_inicio),
            bg1: loadImg(URIS.bg_jogo_1),
            bg2: loadImg(URIS.bg_jogo_2),
            bgFim: loadImg(URIS.bg_fim),
            bgVitoria: loadImg(URIS.bg_vitoria),
            botaoEspaco: loadImg(URIS.botao_espaco),
            barrilToxico: loadImg(URIS.barril_toxico),
            lixeira: (URIS.lixeira || []).map(loadImg),
            lixo: (URIS.lixo || []).map(loadImg),
            bannersErro: (URIS.banners_erro || []).map(loadImg),
            bannersDica: (URIS.banners_dica || []).map(loadImg),
            mascotes: (URIS.mascotes || []).map(loadImg),
            extras: {
              coringa: loadImg(URIS.extras?.coringa),
              vida: loadImg(URIS.extras?.vida),
              ima: loadImg(URIS.extras?.ima),
              escudo: loadImg(URIS.extras?.escudo),
              freeze: loadImg(URIS.extras?.freeze),
              pizza: loadImg(URIS.extras?.pizza),
              saco: loadImg(URIS.extras?.saco),
            }
          };

          const sons = {
            acerto: loadAudio(URIS.som_acerto),
            erro: loadAudio(URIS.som_erro),
            fim: loadAudio(URIS.som_fim),
            vitoria: loadAudio(URIS.som_vitoria),
          };

          function playSound(aud) {
            if (!aud || muted) return;
            try {
              aud.currentTime = 0;
              aud.play().catch(() => {});
            } catch (_) {}
          }

          const LIXEIRAS = {
            1: { nome: 'PAPEL', cor: '#2563EB', idx: 0 },
            2: { nome: 'PLÁSTICO', cor: '#EF4444', idx: 1 },
            3: { nome: 'VIDRO', cor: '#22C55E', idx: 2 },
            4: { nome: 'METAL', cor: '#FACC15', idx: 3 },
            5: { nome: 'ORGÂNICO', cor: '#92400E', idx: 4 }
          };

          const ITENS_FASE_1 = [
            { tipo: 1, sprite: imgs.lixo[0] },
            { tipo: 1, sprite: imgs.lixo[1] },
            { tipo: 2, sprite: imgs.lixo[2] },
            { tipo: 2, sprite: imgs.lixo[3] },
            { tipo: 5, sprite: imgs.lixo[8] },
            { tipo: 5, sprite: imgs.lixo[9] }
          ];

          const ITENS_TODOS = [
            ...ITENS_FASE_1,
            { tipo: 3, sprite: imgs.lixo[4] },
            { tipo: 3, sprite: imgs.lixo[5] },
            { tipo: 4, sprite: imgs.lixo[6] },
            { tipo: 4, sprite: imgs.lixo[7] }
          ];

          const ITEM_PIZZA = { tipo: 5, sprite: imgs.extras.pizza, bonus: 2 };

          const ITENS_ESPECIAIS = [
            { tipo: 0, sprite: imgs.extras.coringa, especial: 'coringa' },
            { tipo: 0, sprite: imgs.extras.vida, especial: 'vida' },
            { tipo: 0, sprite: imgs.extras.ima, especial: 'ima' },
            { tipo: 0, sprite: imgs.extras.escudo, especial: 'escudo' },
            { tipo: 0, sprite: imgs.extras.freeze, especial: 'freeze' },
            { tipo: 0, sprite: imgs.extras.saco, especial: 'saco' },
            { tipo: 0, sprite: imgs.barrilToxico, especial: 'toxico' }
          ];

          const BADGES_DEF = [
            { id: 'primeiro', label: '🌱 1ª Coleta', req: (p) => p.totalAcertos >= 1 },
            { id: 'combo5', label: '⚡ Combo 5x', req: (p) => p.melhorCombo >= 5 },
            { id: 'fever10', label: '🔥 Fever 10x', req: (p) => p.melhorCombo >= 10 },
            { id: 'escudo3', label: '💧 Gotinha Protetora', req: (p) => p.escudosUsados >= 2 },
            { id: 'eco25', label: '🌳 Árvore Guardiã', req: (p) => p.totalAcertos >= 25 },
            { id: 'mestre40', label: '🌍 Super Guardião 40/40', req: (p) => p.recordes.campanha >= 40 }
          ];

          // ==================================================================
          // SAVE AUTOMÁTICO POR APELIDO DO JOGADOR
          // ==================================================================
          function chaveSaveJogador() {
            const slug = (NOME_JOGADOR || '').trim().toLowerCase();
            return slug ? `ecoguia_perfil_${slug}` : null;
          }

          function carregarPerfilJogador() {
            const padrao = {
              recordes: { campanha: 0, infinito: 0, tempo: 0 },
              totalAcertos: 0,
              melhorCombo: 0,
              escudosUsados: 0,
              badges: [],
              checkpointCampanha: null
            };
            const key = chaveSaveJogador();
            if (!key) return padrao;
            try {
              const raw = localStorage.getItem(key);
              if (!raw) return padrao;
              const obj = JSON.parse(raw);
              return {
                ...padrao,
                ...obj,
                recordes: { ...padrao.recordes, ...(obj.recordes || {}) }
              };
            } catch (_) {
              return padrao;
            }
          }

          let perfil = carregarPerfilJogador();

          function salvarPerfilJogador() {
            const key = chaveSaveJogador();
            if (!key) return;
            try {
              localStorage.setItem(key, JSON.stringify(perfil));
            } catch (_) {}
          }

          function utf8ToBase64(str) {
            const bytes = new TextEncoder().encode(str);
            let bin = '';
            for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
            return btoa(bin);
          }

          function base64ToUtf8(b64) {
            const bin = atob(b64.replace(/\s/g, ''));
            const bytes = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
            return new TextDecoder().decode(bytes);
          }

          // ==================================================================
          // ENVIO DIRETO AO GITHUB (MELHOR RECORDE POR JOGADOR + TOP 5 POR MODO)
          // ==================================================================
          async function registrarPontuacaoNoGitHub(ptsFinal, faseFinal) {
            const limiteModo = MODO_JOGO === 'campanha' ? 40 : 999;
            const pts = Math.max(0, Math.min(limiteModo, Math.round(ptsFinal)));
            if (pts <= 0 || !NOME_JOGADOR || !GH_TOKEN || !GH_REPO) return;

            bannerPodio.style.display = 'block';
            bannerPodio.textContent = `⏳ Verificando recorde de ${NOME_JOGADOR} (${pts} pts)...`;

            const apiUrl = `https://api.github.com/repos/${GH_REPO}/contents/ranking.json`;
            const headers = {
              'Authorization': `Bearer ${GH_TOKEN}`,
              'Accept': 'application/vnd.github+json',
              'Content-Type': 'application/json',
              'X-GitHub-Api-Version': '2022-11-28'
            };

            try {
              let listaAtual = [];
              let shaAtual = null;

              const getResp = await fetch(`${apiUrl}?t=${Date.now()}`, { headers, cache: 'no-store' });
              if (getResp.ok) {
                const payload = await getResp.json();
                shaAtual = payload.sha;
                const parsed = JSON.parse(base64ToUtf8(payload.content));
                if (Array.isArray(parsed)) listaAtual = parsed;
              } else if (getResp.status !== 404) {
                throw new Error(`HTTP ${getResp.status}`);
              }

              const chaveJogador = NOME_JOGADOR.trim().toLowerCase();
              const registroAnterior = listaAtual.find(
                (item) =>
                  String(item.nome || '').trim().toLowerCase() === chaveJogador &&
                  String(item.modo || 'campanha').trim().toLowerCase() === MODO_JOGO
              );

              if (registroAnterior && Number(registroAnterior.pontos || 0) >= pts) {
                bannerPodio.textContent = `ℹ️ Seu recorde no modo ${MODO_JOGO.toUpperCase()} continua ${registroAnterior.pontos} pts!`;
                return;
              }

              const agora = new Date();
              const pad = (n) => String(n).padStart(2, '0');
              const dataStr = `${pad(agora.getDate())}/${pad(agora.getMonth() + 1)} ${pad(agora.getHours())}:${pad(agora.getMinutes())}`;

              listaAtual.push({
                nome: NOME_JOGADOR,
                pontos: pts,
                fase: Math.max(1, Math.min(5, faseFinal)),
                modo: MODO_JOGO,
                data: dataStr
              });

              listaAtual.sort((a, b) =>
                (Number(b.pontos) - Number(a.pontos)) ||
                (Number(b.fase) - Number(a.fase)) ||
                String(a.data).localeCompare(String(b.data))
              );

              const finalPorModo = [];
              for (const m of ['campanha', 'infinito', 'tempo']) {
                const unicosModo = [];
                const vistos = new Set();
                for (const item of listaAtual) {
                  const modoItem = String(item.modo || 'campanha').trim().toLowerCase();
                  if (modoItem !== m) continue;
                  const k = String(item.nome || '').trim().toLowerCase();
                  if (k && !vistos.has(k)) {
                    vistos.add(k);
                    unicosModo.push({ ...item, modo: m });
                  }
                }
                finalPorModo.push(...unicosModo.slice(0, 5));
              }

              const body = {
                message: `chore: novo recorde de ${NOME_JOGADOR} (${pts} pts - ${MODO_JOGO})`,
                content: utf8ToBase64(JSON.stringify(finalPorModo, null, 2))
              };
              if (shaAtual) body.sha = shaAtual;

              const putResp = await fetch(apiUrl, {
                method: 'PUT',
                headers,
                body: JSON.stringify(body)
              });

              if (!putResp.ok) throw new Error(`HTTP ${putResp.status}`);

              bannerPodio.textContent = `🏆 Novo recorde (${pts} pts) salvo! Clique em "Atualizar Pódio" abaixo.`;
            } catch (err) {
              bannerPodio.textContent = `❌ Erro ao salvar no GitHub: ${err.message}`;
            }
          }

          // ==================================================================
          // ESTADO DO JOGO
          // ==================================================================
          const state = {
            rodando: false,
            pausado: false,
            gameOver: false,
            vitoria: false,
            tipoAtivo: 1,
            playerX: 400,
            targetX: 400,
            pontos: 0,
            faseAtual: 1,
            vidas: 3,
            combo: 0,
            maxComboPartida: 0,
            acertos: 0,
            tempoRestante: 60,
            imaTimer: 0,
            freezeTimer: 0,
            feverTimer: 0,
            escudoAtivo: false,
            avisoFaseTexto: '',
            avisoFaseTimer: 0,
            missao: null,
            bannerErroIdx: -1,
            bannerErroTimer: 0,
            bannerDicaIdx: -1,
            bannerDicaTimer: 0,
            itens: [],
            particulas: [],
            popups: [],
            spawnTimer: 0
          };

          function gerarNovaMissao() {
            const tipos = [1, 2, 3, 4, 5];
            const t = tipos[Math.floor(Math.random() * tipos.length)];
            state.missao = {
              tipo: t,
              nome: LIXEIRAS[t].nome,
              cor: LIXEIRAS[t].cor,
              meta: 3,
              atual: 0,
              bonus: MODO_JOGO === 'campanha' ? 2 : 25
            };
          }

          function renderBadges() {
            const setOk = new Set(perfil.badges || []);
            badgesContainer.innerHTML = BADGES_DEF.map(b => {
              const ok = setOk.has(b.id);
              return `<span class="badge-pill ${ok ? 'unlocked' : ''}">${b.label}</span>`;
            }).join('');
          }

          function atualizarConquistasESave() {
            if (state.pontos > (perfil.recordes[MODO_JOGO] || 0)) {
              perfil.recordes[MODO_JOGO] = state.pontos;
            }
            if (state.combo > perfil.melhorCombo) {
              perfil.melhorCombo = state.combo;
            }
            const setOk = new Set(perfil.badges || []);
            let desbloqueouNova = false;
            BADGES_DEF.forEach(b => {
              if (!setOk.has(b.id) && b.req(perfil)) {
                setOk.add(b.id);
                desbloqueouNova = true;
                addPopup(state.playerX, 270, `Conquista: ${b.label}!`, '#FACC15');
              }
            });
            perfil.badges = Array.from(setOk);

            if (MODO_JOGO === 'campanha' && state.rodando && !state.gameOver && state.pontos > 0) {
              perfil.checkpointCampanha = {
                pontos: state.pontos,
                faseAtual: state.faseAtual,
                vidas: state.vidas,
                acertos: state.acertos
              };
            }
            salvarPerfilJogador();
            if (desbloqueouNova) renderBadges();
          }

          function atualizarBotaoCheckpoint() {
            if (
              NOME_JOGADOR &&
              MODO_JOGO === 'campanha' &&
              perfil.checkpointCampanha &&
              perfil.checkpointCampanha.pontos > 0 &&
              perfil.checkpointCampanha.pontos < 40
            ) {
              const cp = perfil.checkpointCampanha;
              btnContinuar.style.display = 'inline-block';
              btnContinuar.textContent = `⏩ Continuar Fase ${cp.faseAtual} (${cp.pontos} pts)`;
            } else {
              btnContinuar.style.display = 'none';
            }
          }

          function selecionarLixeira(tipo) {
            const t = Number(tipo);
            if (!LIXEIRAS[t]) return;
            if (state.tipoAtivo !== t) {
              state.tipoAtivo = t;
              tocarSintetizador('troca');
            }
            btnLixeiras.forEach(btn => {
              btn.classList.toggle('ativa', Number(btn.dataset.tipo) === t);
            });
          }

          function avisarNomeObrigatorio() {
            bannerAvisoNome.style.display = 'block';
            statusFoco.textContent = '⚠️ Preencha seu apelido acima para iniciar!';
            setTimeout(() => {
              bannerAvisoNome.style.display = 'none';
            }, 3200);
          }

          function iniciarJogo(usarCheckpoint = false) {
            if (!NOME_JOGADOR || NOME_JOGADOR.trim().length === 0) {
              avisarNomeObrigatorio();
              return;
            }
            bannerAvisoNome.style.display = 'none';
            bannerPodio.style.display = 'none';
            btnBaixarCard.style.display = 'none';
            canvasFrame.classList.remove('fever-glow');

            state.rodando = true;
            state.pausado = false;
            state.gameOver = false;
            state.vitoria = false;
            state.combo = 0;
            state.maxComboPartida = 0;
            state.tempoRestante = 60;
            state.imaTimer = 0;
            state.freezeTimer = 0;
            state.feverTimer = 0;
            state.escudoAtivo = false;
            state.bannerErroTimer = 0;
            state.bannerDicaTimer = 0;
            state.itens = [];
            state.particulas = [];
            state.popups = [];
            state.spawnTimer = 0.35;

            if (usarCheckpoint && perfil.checkpointCampanha) {
              const cp = perfil.checkpointCampanha;
              state.pontos = cp.pontos;
              state.faseAtual = cp.faseAtual;
              state.vidas = cp.vidas;
              state.acertos = cp.acertos;
              state.avisoFaseTexto = `FASE ${state.faseAtual} RETOMADA!`;
              state.avisoFaseTimer = 2.4;
            } else {
              state.pontos = 0;
              state.faseAtual = 1;
              state.vidas = 3;
              state.acertos = 0;
              state.avisoFaseTexto = MODO_JOGO === 'campanha' ? 'FASE 1 — INÍCIO DA MISSÃO!' : 'VALENDO!';
              state.avisoFaseTimer = 2.2;
              if (MODO_JOGO === 'campanha') {
                perfil.checkpointCampanha = null;
                salvarPerfilJogador();
              }
            }

            gerarNovaMissao();
            atualizarBotaoCheckpoint();
            btnIniciar.textContent = '↻ Reiniciar';
            btnPausar.textContent = '⏸ Pausar';
            statusFoco.textContent = `Jogando: ${NOME_JOGADOR} • Recorde neste modo: ${perfil.recordes[MODO_JOGO] || 0} pts`;
            canvas.focus();
            spawnItem();
          }

          function alternarPausa() {
            if (!state.rodando || state.gameOver) return;
            state.pausado = !state.pausado;
            btnPausar.textContent = state.pausado ? '▶ Retomar' : '⏸ Pausar';
          }

          // ==================================================================
          // SPAWN CONTROLADO: EVITA SOBREPOSIÇÃO E ACÚMULO EXCESSIVO NA FASE 5
          // ==================================================================
          function escolherPosicaoXSegura() {
            const minX = 85;
            const maxX = canvas.width - 85;
            const recentesTopo = state.itens.filter((it) => it.y < 145);

            let melhorX = minX + Math.random() * (maxX - minX);
            let maiorDistancia = -1;

            for (let tentativa = 0; tentativa < 14; tentativa++) {
              const candidatoX = minX + Math.random() * (maxX - minX);
              if (recentesTopo.length === 0) return candidatoX;

              let minDist = Infinity;
              for (const it of recentesTopo) {
                const d = Math.abs(candidatoX - it.x);
                if (d < minDist) minDist = d;
              }
              if (minDist >= 125) return candidatoX;
              if (minDist > maiorDistancia) {
                maiorDistancia = minDist;
                melhorX = candidatoX;
              }
            }
            return melhorX;
          }

          function spawnItem(forcarNormal = false) {
            if (state.itens.length >= 4) return;

            const ehEspecial = !forcarNormal && state.feverTimer <= 0 && Math.random() < 0.22;
            let modelo;
            if (ehEspecial) {
              modelo = ITENS_ESPECIAIS[Math.floor(Math.random() * ITENS_ESPECIAIS.length)];
            } else if (state.faseAtual === 1 && MODO_JOGO === 'campanha') {
              modelo = ITENS_FASE_1[Math.floor(Math.random() * ITENS_FASE_1.length)];
            } else if (state.faseAtual >= 3 && Math.random() < 0.16) {
              modelo = ITEM_PIZZA;
            } else {
              modelo = ITENS_TODOS[Math.floor(Math.random() * ITENS_TODOS.length)];
            }

            const multFase = 1 + (state.faseAtual - 1) * 0.13;
            const xSeguro = escolherPosicaoXSegura();

            state.itens.push({
              ...modelo,
              x: xSeguro,
              y: -30,
              vy: (98 + Math.random() * 24) * multFase
            });
          }

          function addPopup(x, y, texto, cor = '#FFFFFF') {
            state.popups.push({ x, y, texto, cor, vida: 1.1 });
          }

          function addBurst(x, y, cor) {
            for (let i = 0; i < 12; i++) {
              const ang = (Math.PI * 2 * i) / 12 + Math.random() * 0.3;
              const vel = 60 + Math.random() * 95;
              state.particulas.push({
                x, y,
                vx: Math.cos(ang) * vel,
                vy: Math.sin(ang) * vel - 30,
                r: 4.5 + Math.random() * 3,
                cor,
                vida: 0.65
              });
            }
          }

          function roundRectPath(x, y, w, h, r) {
            ctx.beginPath();
            ctx.roundRect(x, y, w, h, r);
          }

          function desenharCenario() {
            const usaCenario2 = state.faseAtual >= 4 || state.acertos >= 24;
            const bg = usaCenario2 ? imgs.bg2 : imgs.bg1;
            if (bg && bg.complete && bg.naturalWidth > 0) {
              ctx.drawImage(bg, 0, 0, canvas.width, canvas.height);
            } else {
              ctx.fillStyle = '#7DD3FC';
              ctx.fillRect(0, 0, canvas.width, canvas.height);
            }

            if (state.freezeTimer > 0) {
              ctx.fillStyle = 'rgba(186, 230, 253, 0.28)';
              ctx.fillRect(0, 0, canvas.width, canvas.height);
            }
            if (state.feverTimer > 0) {
              ctx.fillStyle = 'rgba(250, 204, 21, 0.16)';
              ctx.fillRect(0, 0, canvas.width, canvas.height);
            }
          }

          function desenharLixeiraPlayer() {
            const info = LIXEIRAS[state.tipoAtivo];
            const sprite = imgs.lixeira[info.idx];
            const x = state.playerX;
            const y = 376;

            ctx.save();

            if (state.feverTimer > 0) {
              ctx.strokeStyle = '#FACC15';
              ctx.lineWidth = 5;
              ctx.beginPath();
              ctx.arc(x, y, 64, 0, Math.PI * 2);
              ctx.stroke();
            }

            if (state.escudoAtivo) {
              ctx.strokeStyle = '#38BDF8';
              ctx.lineWidth = 4;
              ctx.beginPath();
              ctx.arc(x, y, 56, 0, Math.PI * 2);
              ctx.stroke();
            }

            if (state.imaTimer > 0) {
              ctx.strokeStyle = '#FACC15';
              ctx.lineWidth = 3;
              ctx.setLineDash([6, 4]);
              ctx.beginPath();
              ctx.arc(x, y, 63, 0, Math.PI * 2);
              ctx.stroke();
              ctx.setLineDash([]);
            }

            ctx.fillStyle = 'rgba(0, 0, 0, 0.28)';
            ctx.beginPath();
            ctx.ellipse(x, y + 48, 38, 8, 0, 0, Math.PI * 2);
            ctx.fill();

            if (sprite && sprite.complete && sprite.naturalWidth > 0) {
              drawImageProporcional(sprite, x, y, 96, 102);
            } else {
              ctx.fillStyle = info.cor;
              roundRectPath(x - 32, y - 40, 64, 80, 12);
              ctx.fill();
            }

            ctx.restore();
          }

          function desenharItem(item) {
            const maxTam = item.especial === 'toxico' ? 68 : 60;
            drawImageProporcional(item.sprite, item.x, item.y, maxTam, maxTam);
          }

          function desenharHUD() {
            ctx.save();

            ctx.fillStyle = '#FFFFFF';
            ctx.strokeStyle = INK;
            ctx.lineWidth = 3;
            roundRectPath(14, 12, 215, 44, 22);
            ctx.fill();
            ctx.stroke();

            const idxEvolucao = state.pontos >= 26 ? 2 : (state.pontos >= 11 ? 1 : 0);
            const spriteMascote = imgs.mascotes[idxEvolucao];
            drawImageProporcional(spriteMascote, 38, 34, 38, 38);

            ctx.fillStyle = INK;
            ctx.font = '700 15px Fredoka, sans-serif';
            ctx.textAlign = 'left';
            ctx.textBaseline = 'middle';
            const labelPts = MODO_JOGO === 'campanha'
              ? `F${state.faseAtual} • ${state.pontos}/40 pts`
              : `⭐ ${state.pontos} pts`;
            ctx.fillText(labelPts, 62, 34);

            roundRectPath(238, 12, 175, 44, 22);
            ctx.fill();
            ctx.stroke();

            const coracoes = '❤️'.repeat(Math.max(0, state.vidas)) + '🤍'.repeat(Math.max(0, 3 - state.vidas));
            ctx.font = '700 13.5px Nunito, sans-serif';
            ctx.textAlign = 'center';
            if (MODO_JOGO === 'tempo') {
              ctx.fillText(`⏱️ ${Math.ceil(state.tempoRestante)}s  🔥${state.combo}x`, 325, 34);
            } else {
              ctx.fillText(state.combo >= 2 ? `${coracoes} 🔥${state.combo}x` : coracoes, 325, 34);
            }

            if (state.missao) {
              ctx.fillStyle = '#FEFCE8';
              roundRectPath(canvas.width - 235, 12, 221, 44, 22);
              ctx.fill();
              ctx.stroke();

              ctx.fillStyle = state.missao.cor;
              ctx.beginPath();
              ctx.arc(canvas.width - 213, 34, 10, 0, Math.PI * 2);
              ctx.fill();
              ctx.stroke();

              ctx.fillStyle = INK;
              ctx.font = '800 12.5px Nunito, sans-serif';
              ctx.textAlign = 'left';
              ctx.fillText(
                `Missão ${state.missao.nome}: ${state.missao.atual}/${state.missao.meta} (+${state.missao.bonus})`,
                canvas.width - 196,
                34
              );
            }

            let badgeX = 14;
            if (state.feverTimer > 0) {
              ctx.fillStyle = '#FACC15';
              roundRectPath(badgeX, 64, 165, 30, 15);
              ctx.fill();
              ctx.stroke();
              ctx.fillStyle = INK;
              ctx.font = '700 13px Fredoka, sans-serif';
              ctx.textAlign = 'center';
              ctx.fillText(`🔥 FEVER 2X (${Math.ceil(state.feverTimer)}s)`, badgeX + 82, 79);
              badgeX += 173;
            }
            if (state.imaTimer > 0) {
              ctx.fillStyle = '#FEF08A';
              roundRectPath(badgeX, 64, 82, 30, 15);
              ctx.fill();
              ctx.stroke();
              ctx.fillStyle = INK;
              ctx.textAlign = 'center';
              ctx.fillText(`🧲 ${Math.ceil(state.imaTimer)}s`, badgeX + 41, 79);
              badgeX += 90;
            }
            if (state.freezeTimer > 0) {
              ctx.fillStyle = '#BAE6FD';
              roundRectPath(badgeX, 64, 82, 30, 15);
              ctx.fill();
              ctx.stroke();
              ctx.fillStyle = INK;
              ctx.textAlign = 'center';
              ctx.fillText(`❄️ ${Math.ceil(state.freezeTimer)}s`, badgeX + 41, 79);
              badgeX += 90;
            }
            if (state.escudoAtivo) {
              ctx.fillStyle = '#DBEAFE';
              roundRectPath(badgeX, 64, 88, 30, 15);
              ctx.fill();
              ctx.stroke();
              ctx.fillStyle = INK;
              ctx.textAlign = 'center';
              ctx.fillText(`🛡️ Ativo`, badgeX + 44, 79);
            }

            if (state.avisoFaseTimer > 0 && state.avisoFaseTexto) {
              ctx.fillStyle = '#22C55E';
              roundRectPath(210, 145, 380, 44, 22);
              ctx.fill();
              ctx.stroke();
              ctx.fillStyle = '#FFFFFF';
              ctx.font = '700 18px Fredoka, sans-serif';
              ctx.textAlign = 'center';
              ctx.fillText(state.avisoFaseTexto, 400, 167);
            }

            if (state.bannerErroTimer > 0 && state.bannerErroIdx >= 0) {
              drawImageProporcional(imgs.bannersErro[state.bannerErroIdx], 400, 108, 450, 82);
            } else if (state.bannerDicaTimer > 0 && state.bannerDicaIdx >= 0) {
              drawImageProporcional(imgs.bannersDica[state.bannerDicaIdx], 400, 108, 430, 78);
            }

            ctx.restore();
          }

          function desenharOverlayInicialOuFim() {
            ctx.save();
            if (!state.gameOver) {
              if (imgs.telaInicio && imgs.telaInicio.complete && imgs.telaInicio.naturalWidth > 0) {
                ctx.drawImage(imgs.telaInicio, 0, 0, canvas.width, canvas.height);
              }
              if (!NOME_JOGADOR) {
                ctx.fillStyle = 'rgba(30, 41, 59, 0.72)';
                ctx.fillRect(0, 0, canvas.width, canvas.height);
                ctx.fillStyle = '#FEFCE8';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 4;
                roundRectPath(170, 165, 460, 115, 24);
                ctx.fill();
                ctx.stroke();
                ctx.fillStyle = '#B91C1C';
                ctx.font = '700 22px Fredoka, sans-serif';
                ctx.textAlign = 'center';
                ctx.fillText('⚠️ DIGITE SEU APELIDO ACIMA', 400, 208);
                ctx.fillStyle = INK;
                ctx.font = '800 15px Nunito, sans-serif';
                ctx.fillText('Para salvar seu progresso, mascotes e pontuar no Pódio Top 5,', 400, 240);
                ctx.fillText('preencha seu nome no campo acima do quadro.', 400, 262);
              }
              ctx.restore();
              return;
            } else {
              const telaFim = state.vitoria ? imgs.bgVitoria : imgs.bgFim;
              if (telaFim && telaFim.complete && telaFim.naturalWidth > 0) {
                ctx.drawImage(telaFim, 0, 0, canvas.width, canvas.height);
              }
            }

            const recModo = perfil.recordes[MODO_JOGO] || state.pontos;
            ctx.fillStyle = 'rgba(254, 252, 232, 0.96)';
            ctx.strokeStyle = INK;
            ctx.lineWidth = 3.5;
            roundRectPath(195, 285, 410, 46, 23);
            ctx.fill();
            ctx.stroke();

            ctx.fillStyle = INK;
            ctx.font = '800 14.5px Nunito, sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(
              `⭐ Pontos: ${state.pontos}  •  🏆 Seu Recorde: ${recModo}  •  🔥 Combo: ${state.maxComboPartida}x`,
              400,
              308
            );

            drawImageProporcional(imgs.botaoEspaco, 400, 382, 310, 84);
            ctx.restore();
          }

          // ==================================================================
          // GERADOR DE CARD PNG COMPARTILHÁVEL DE RECORDE + QR CODE DINÂMICO
          // ==================================================================
          function baixarCardRecorde() {
            const c = document.createElement('canvas');
            c.width = 820;
            c.height = 420;
            const g = c.getContext('2d');

            g.fillStyle = '#E0F2FE';
            g.fillRect(0, 0, c.width, c.height);

            g.fillStyle = '#22C55E';
            g.strokeStyle = INK;
            g.lineWidth = 6;
            g.beginPath();
            g.roundRect(22, 22, 776, 376, 28);
            g.fill();
            g.stroke();

            g.fillStyle = '#FEFCE8';
            g.beginPath();
            g.roundRect(42, 94, 736, 282, 22);
            g.fill();
            g.stroke();

            g.fillStyle = '#FFFFFF';
            g.font = '700 26px Fredoka, sans-serif';
            g.textAlign = 'center';
            g.fillText('♻️ ECOGUIA ARCADE — CERTIFICADO DE RECORDE', 410, 66);

            const idxEvolucao = state.pontos >= 26 ? 2 : (state.pontos >= 11 ? 1 : 0);
            const tituloRank = idxEvolucao === 2 ? 'Super Guardião Eco' : (idxEvolucao === 1 ? 'Planeta Explorador' : 'Planeta Iniciante');
            const mImg = imgs.mascotes[idxEvolucao];
            if (mImg && mImg.complete && mImg.naturalWidth > 0) {
              const s = Math.min(135 / mImg.naturalWidth, 135 / mImg.naturalHeight);
              g.drawImage(mImg, 64, 155, mImg.naturalWidth * s, mImg.naturalHeight * s);
            }

            g.fillStyle = INK;
            g.textAlign = 'left';
            g.font = '700 24px Fredoka, sans-serif';
            g.fillText(`Jogador: ${NOME_JOGADOR || 'EcoHerói'}`, 220, 152);

            g.font = '800 18px Nunito, sans-serif';
            g.fillStyle = '#15803D';
            g.fillText(`Patente: ${tituloRank}`, 220, 188);

            g.fillStyle = '#2563EB';
            g.fillText(`Pontuação: ${state.pontos} pts (${MODO_JOGO.toUpperCase()})`, 220, 224);

            g.fillStyle = INK;
            g.fillText(`Recorde: ${perfil.recordes[MODO_JOGO] || state.pontos} pts • Combo: ${state.maxComboPartida}x`, 220, 260);

            g.font = '700 14px Nunito, sans-serif';
            g.fillStyle = '#64748B';
            g.fillText(`Conquistas: ${(perfil.badges || []).length}/${BADGES_DEF.length}`, 220, 296);

            g.font = '800 13.5px Nunito, sans-serif';
            g.fillStyle = '#1E293B';
            g.fillText('Aponte a câmera para jogar e tentar bater!', 220, 342);

            const urlJogo = obterUrlOficialJogo();
            const urlCurta = urlJogo.replace(/^https?:\/\//, '');

            g.fillStyle = '#FFFFFF';
            g.strokeStyle = INK;
            g.lineWidth = 3.5;
            g.beginPath();
            g.roundRect(592, 122, 162, 224, 18);
            g.fill();
            g.stroke();

            if (typeof qrcode !== 'undefined') {
              const qr = qrcode(0, 'M');
              qr.addData(urlJogo);
              qr.make();
              const count = qr.getModuleCount();
              const qrSize = 132;
              const tile = qrSize / count;
              const startX = 607;
              const startY = 136;

              g.fillStyle = INK;
              for (let r = 0; r < count; r++) {
                for (let col = 0; col < count; col++) {
                  if (qr.isDark(r, col)) {
                    g.fillRect(
                      startX + col * tile,
                      startY + r * tile,
                      Math.ceil(tile),
                      Math.ceil(tile)
                    );
                  }
                }
              }
            }

            g.fillStyle = INK;
            g.font = '700 13px Fredoka, sans-serif';
            g.textAlign = 'center';
            g.fillText('📲 ESCANEIE E JOGUE', 673, 294);
            g.font = '700 9.5px Nunito, sans-serif';
            g.fillStyle = '#2563EB';
            g.fillText(urlCurta.slice(0, 30), 673, 316);

            const link = document.createElement('a');
            link.download = `recorde-ecoguia-${(NOME_JOGADOR || 'jogador').toLowerCase()}.png`;
            link.href = c.toDataURL('image/png');
            link.click();
          }

          let lastTime = performance.now();

          function encerrarPartida(venceu = false) {
            state.gameOver = true;
            state.vitoria = venceu;
            state.rodando = false;
            canvasFrame.classList.remove('fever-glow');
            btnBaixarCard.style.display = 'inline-block';

            if (MODO_JOGO === 'campanha') {
              perfil.checkpointCampanha = null;
            }
            atualizarConquistasESave();
            atualizarBotaoCheckpoint();

            playSound(venceu ? sons.vitoria : sons.fim);
            statusFoco.textContent = `Fim de jogo! Pontuação final: ${state.pontos} pts`;
            registrarPontuacaoNoGitHub(state.pontos, state.faseAtual);
          }

          function aplicarDano(xPopup, textoErro, tipoCorreto = 0) {
            if (state.escudoAtivo) {
              state.escudoAtivo = false;
              perfil.escudosUsados = (perfil.escudosUsados || 0) + 1;
              atualizarConquistasESave();
              addBurst(state.playerX, 345, '#38BDF8');
              addPopup(state.playerX, 305, '🛡️ Escudo protegeu!', '#2563EB');
              return;
            }
            state.combo = 0;
            state.feverTimer = 0;
            canvasFrame.classList.remove('fever-glow');
            if (state.missao) state.missao.atual = 0;

            if (MODO_JOGO !== 'tempo') state.vidas -= 1;
            playSound(sons.erro);
            addBurst(xPopup, 335, '#EF4444');
            addPopup(xPopup, 310, textoErro, '#B91C1C');

            if (tipoCorreto >= 1 && tipoCorreto <= 5) {
              state.bannerErroIdx = tipoCorreto - 1;
              state.bannerErroTimer = 2.6;
              state.bannerDicaTimer = 0;
            }
          }

          function update(dt) {
            if (state.imaTimer > 0) state.imaTimer = Math.max(0, state.imaTimer - dt);
            if (state.freezeTimer > 0) state.freezeTimer = Math.max(0, state.freezeTimer - dt);
            if (state.avisoFaseTimer > 0) state.avisoFaseTimer = Math.max(0, state.avisoFaseTimer - dt);
            if (state.bannerErroTimer > 0) state.bannerErroTimer = Math.max(0, state.bannerErroTimer - dt);
            if (state.bannerDicaTimer > 0) state.bannerDicaTimer = Math.max(0, state.bannerDicaTimer - dt);

            if (state.feverTimer > 0) {
              state.feverTimer = Math.max(0, state.feverTimer - dt);
              if (state.feverTimer === 0) canvasFrame.classList.remove('fever-glow');
            }

            state.playerX += (state.targetX - state.playerX) * Math.min(1, dt * 16);

            state.particulas.forEach(p => {
              p.x += p.vx * dt;
              p.y += p.vy * dt;
              p.vy += 220 * dt;
              p.vida -= dt;
            });
            state.particulas = state.particulas.filter(p => p.vida > 0);

            state.popups.forEach(pop => {
              pop.y -= 36 * dt;
              pop.vida -= dt;
            });
            state.popups = state.popups.filter(pop => pop.vida > 0);

            if (!state.rodando || state.pausado || state.gameOver) return;

            if (MODO_JOGO === 'tempo') {
              state.tempoRestante -= dt;
              if (state.tempoRestante <= 0) {
                state.tempoRestante = 0;
                encerrarPartida(true);
                return;
              }
            }

            state.spawnTimer -= dt;
            if (state.spawnTimer <= 0) {
              spawnItem();
              const intervaloBase = state.feverTimer > 0
                ? 0.72
                : Math.max(1.05, 1.78 - (state.faseAtual - 1) * 0.16);
              state.spawnTimer = intervaloBase;
            }

            const fatorVelocidade = state.freezeTimer > 0
              ? 0.45
              : (state.feverTimer > 0 ? 0.80 : 1.0);

            for (let i = state.itens.length - 1; i >= 0; i--) {
              const item = state.itens[i];
              item.y += item.vy * fatorVelocidade * dt;

              if (state.imaTimer > 0 && item.especial !== 'toxico') {
                if (item.tipo === state.tipoAtivo || item.especial) {
                  item.x += (state.playerX - item.x) * Math.min(1, dt * 6.5);
                }
              }

              const distX = Math.abs(item.x - state.playerX);
              if (item.y >= 335 && item.y <= 390 && distX < 52) {
                if (item.especial === 'toxico' && state.feverTimer <= 0) {
                  aplicarDano(item.x, '☣️ Barril Tóxico!');
                } else if (item.especial === 'vida') {
                  state.vidas = Math.min(5, state.vidas + 1);
                  tocarSintetizador('powerup');
                  addBurst(item.x, 335, '#22C55E');
                  addPopup(item.x, 305, '+1 Vida ❤️', '#15803D');
                } else if (item.especial === 'ima') {
                  state.imaTimer = 5.0;
                  tocarSintetizador('powerup');
                  addBurst(item.x, 335, '#FACC15');
                  addPopup(item.x, 305, '🧲 Ímã 5s!', '#CA8A04');
                } else if (item.especial === 'escudo') {
                  state.escudoAtivo = true;
                  tocarSintetizador('powerup');
                  addBurst(item.x, 335, '#38BDF8');
                  addPopup(item.x, 305, '🛡️ Escudo Ativo!', '#2563EB');
                } else if (item.especial === 'freeze') {
                  state.freezeTimer = 6.0;
                  tocarSintetizador('powerup');
                  addBurst(item.x, 335, '#7DD3FC');
                  addPopup(item.x, 305, '❄️ Freeze 6s!', '#0284C7');
                } else if (
                  state.feverTimer > 0 ||
                  item.especial === 'saco' ||
                  item.especial === 'coringa' ||
                  item.tipo === state.tipoAtivo
                ) {
                  state.combo += 1;
                  state.maxComboPartida = Math.max(state.maxComboPartida, state.combo);
                  state.acertos += 1;
                  perfil.totalAcertos = (perfil.totalAcertos || 0) + 1;

                  if (state.combo > 0 && state.combo % 10 === 0 && state.feverTimer <= 0) {
                    state.feverTimer = 6.0;
                    canvasFrame.classList.add('fever-glow');
                    tocarSintetizador('fever');
                    addPopup(400, 220, '🔥 CHUVA DE RECICLAGEM 2X! 🔥', '#D97706');
                  } else {
                    tocarSintetizador('combo', state.combo);
                  }

                  let bonusMissao = 0;
                  if (state.missao && (item.tipo === state.missao.tipo || item.especial === 'coringa')) {
                    state.missao.atual += 1;
                    if (state.missao.atual >= state.missao.meta) {
                      bonusMissao = state.missao.bonus;
                      addPopup(400, 185, `🎯 Missão Concluída! +${bonusMissao} pts`, '#2563EB');
                      gerarNovaMissao();
                    }
                  }

                  let ganho = 1;
                  if (MODO_JOGO === 'campanha') {
                    const multFever = state.feverTimer > 0 ? 2 : 1;
                    ganho = multFever + bonusMissao;
                    state.pontos = Math.min(40, state.pontos + ganho);

                    const novaFase = Math.min(5, Math.floor(state.pontos / 8) + 1);
                    if (novaFase > state.faseAtual && state.pontos < 40) {
                      state.faseAtual = novaFase;
                      state.avisoFaseTexto =
                        novaFase === 3
                          ? 'FASE 3 — CUIDADO COM A PIZZA ENGORDURADA!'
                          : `FASE ${novaFase} — VELOCIDADE AUMENTADA!`;
                      state.avisoFaseTimer = 2.6;
                    }
                  } else {
                    const extra = item.especial === 'saco' ? 5 : (item.bonus || 0);
                    const base = 10 + extra + Math.min(15, (state.combo - 1) * 2) + bonusMissao;
                    ganho = state.feverTimer > 0 ? base * 2 : base;
                    state.pontos = Math.min(999, state.pontos + ganho);
                    state.faseAtual = Math.min(5, Math.floor(state.acertos / 8) + 1);
                  }

                  playSound(sons.acerto);
                  addBurst(item.x, 335, LIXEIRAS[state.tipoAtivo].cor);
                  addPopup(item.x, 305, `+${ganho}`, '#15803D');
                  atualizarConquistasESave();

                  if (MODO_JOGO === 'campanha' && state.pontos >= 40) {
                    state.itens.splice(i, 1);
                    encerrarPartida(true);
                    return;
                  }
                } else {
                  aplicarDano(item.x, `Era ${LIXEIRAS[item.tipo].nome}!`, item.tipo);
                }
                state.itens.splice(i, 1);
                continue;
              }

              if (item.y > 425) {
                if (!item.especial && state.feverTimer <= 0) {
                  aplicarDano(item.x, 'Caiu no chão!', item.tipo);
                }
                state.itens.splice(i, 1);
              }
            }

            if (MODO_JOGO !== 'tempo' && state.vidas <= 0) {
              encerrarPartida(false);
            }
          }

          function render() {
            ctx.save();

            desenharCenario();
            state.itens.forEach(desenharItem);
            desenharLixeiraPlayer();

            state.particulas.forEach(p => {
              ctx.save();
              ctx.fillStyle = p.cor;
              ctx.strokeStyle = INK;
              ctx.lineWidth = 2;
              ctx.beginPath();
              ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
              ctx.fill();
              ctx.stroke();
              ctx.restore();
            });

            state.popups.forEach(pop => {
              ctx.save();
              ctx.globalAlpha = Math.min(1, pop.vida * 1.4);
              ctx.font = '700 18px Fredoka, sans-serif';
              ctx.textAlign = 'center';
              ctx.strokeStyle = '#FFFFFF';
              ctx.lineWidth = 4;
              ctx.strokeText(pop.texto, pop.x, pop.y);
              ctx.fillStyle = pop.cor;
              ctx.fillText(pop.texto, pop.x, pop.y);
              ctx.restore();
            });

            desenharHUD();

            if (state.pausado) {
              ctx.save();
              ctx.fillStyle = 'rgba(30, 41, 59, 0.45)';
              ctx.fillRect(0, 0, canvas.width, canvas.height);
              ctx.fillStyle = '#FACC15';
              ctx.strokeStyle = INK;
              ctx.lineWidth = 4;
              roundRectPath(280, 190, 240, 68, 22);
              ctx.fill();
              ctx.stroke();
              ctx.fillStyle = INK;
              ctx.font = '700 25px Fredoka, sans-serif';
              ctx.textAlign = 'center';
              ctx.textBaseline = 'middle';
              ctx.fillText('⏸ JOGO PAUSADO', 400, 224);
              ctx.restore();
            } else if (!state.rodando) {
              desenharOverlayInicialOuFim();
            }

            ctx.restore();
          }

          function loop(now) {
            const dt = Math.min(0.05, (now - lastTime) / 1000);
            lastTime = now;
            update(dt);
            render();
            requestAnimationFrame(loop);
          }

          btnLixeiras.forEach(btn => {
            btn.addEventListener('click', () => {
              selecionarLixeira(btn.dataset.tipo);
              canvas.focus();
            });
          });

          btnIniciar.addEventListener('click', () => iniciarJogo(false));
          btnContinuar.addEventListener('click', () => iniciarJogo(true));
          btnBaixarCard.addEventListener('click', baixarCardRecorde);
          btnPausar.addEventListener('click', alternarPausa);
          btnMute.addEventListener('click', () => {
            muted = !muted;
            btnMute.textContent = muted ? '🔇 Mudo' : '🔊 Som';
          });

          function moverParaPonteiro(clientX) {
            const rect = canvas.getBoundingClientRect();
            const relX = ((clientX - rect.left) / rect.width) * canvas.width;
            state.targetX = Math.max(55, Math.min(canvas.width - 55, relX));
          }

          canvas.addEventListener('pointerdown', (e) => {
            canvas.focus();
            if (!state.rodando) {
              iniciarJogo(false);
              return;
            }
            moverParaPonteiro(e.clientX);
          });

          canvas.addEventListener('pointermove', (e) => {
            if (!state.rodando || state.pausado) return;
            moverParaPonteiro(e.clientX);
          });

          window.addEventListener('keydown', (e) => {
            if (['1', '2', '3', '4', '5'].includes(e.key)) {
              selecionarLixeira(e.key);
            } else if (e.key === 'ArrowLeft' || e.key === 'a' || e.key === 'A') {
              state.targetX = Math.max(55, state.targetX - 52);
            } else if (e.key === 'ArrowRight' || e.key === 'd' || e.key === 'D') {
              state.targetX = Math.min(canvas.width - 55, state.targetX + 52);
            } else if (e.code === 'Space') {
              e.preventDefault();
              if (!state.rodando) iniciarJogo(false);
              else alternarPausa();
            } else if (e.key === 'p' || e.key === 'P') {
              alternarPausa();
            } else if (e.key === 'm' || e.key === 'M') {
              muted = !muted;
              btnMute.textContent = muted ? '🔇 Mudo' : '🔊 Som';
            }
          });

          renderBadges();
          atualizarBotaoCheckpoint();
          if (NOME_JOGADOR) {
            statusFoco.textContent = `Perfil carregado: ${NOME_JOGADOR} • Recorde: ${perfil.recordes[MODO_JOGO] || 0} pts`;
          }
          requestAnimationFrame(loop);
        })();
      </script>
    </body>
    </html>
    """

    html_final = (
        html_jogo.replace("__ASSETS_URI__", json.dumps(assets_uri))
        .replace("__NOME_JOGADOR__", json.dumps(nome_seguro))
        .replace("__MODO_JOGO__", json.dumps(modo_codigo))
        .replace("__GH_TOKEN__", json.dumps(GITHUB_TOKEN))
        .replace("__GH_REPO__", json.dumps(GITHUB_REPO))
        .replace("__APP_URL_DEFAULT__", json.dumps(APP_URL_DEFAULT))
    )

    components.html(html_final, height=690, scrolling=False)

    # ==========================================================================
    # PÓDIO TOP 5 OFICIAL POR MODO (MELHOR RECORDE POR JOGADOR)
    # ==========================================================================
    with st.container(key="ranking_panel"):
        c_tit, c_btn = st.columns([3, 1])
        with c_tit:
            st.subheader("🏆 Pódio Top 5 Oficial por Modo")
        with c_btn:
            if st.button("🔄 Atualizar Pódio", key="btn_refresh_rank", use_container_width=True):
                st.rerun()

        rankings_por_modo, _, erro_rank = ler_ranking_github()
        if erro_rank:
            st.warning(erro_rank)
        else:
            tab_camp, tab_inf, tab_tmp = st.tabs(
                ["🚩 Campanha (Top 5)", "♾️ Infinito (Top 5)", "⏱️ Tempo (Top 5)"]
            )
            mapa_tabs = [
                (tab_camp, "campanha"),
                (tab_inf, "infinito"),
                (tab_tmp, "tempo"),
            ]
            medalhas = ["🥇", "🥈", "🥉", "4º", "5º"]

            for aba_m, chave_m in mapa_tabs:
                with aba_m:
                    lista_m = rankings_por_modo.get(chave_m, [])
                    if not lista_m:
                        st.info(f"Nenhum recorde registrado ainda no modo {chave_m.capitalize()}.")
                    else:
                        for idx, item in enumerate(lista_m):
                            classe_tier = f"podium-{idx + 1}" if idx < 3 else ""
                            pos = medalhas[idx] if idx < len(medalhas) else f"{idx + 1}º"
                            nome_r = item.get("nome", "Jogador")
                            pts_r = item.get("pontos", 0)
                            fase_r = item.get("fase", 1)
                            data_r = item.get("data", "")

                            st.html(
                                f"""
                                <div class="podium-row {classe_tier}">
                                    <div>
                                        <div style="font-size: 1.05rem;">{pos} <b>{nome_r}</b></div>
                                        <div style="font-size: 0.8rem; opacity: 0.8;">Fase {fase_r} • {data_r}</div>
                                    </div>
                                    <div class="podium-pts">{pts_r} pts</div>
                                </div>
                                """
                            )


# ==============================================================================
# ABA 2: ÁLBUM DA TURMA ECO DESBLOQUEÁVEL + GUIA CONAMA
# ==============================================================================
with aba_guia:
    st.markdown("### 🌟 Álbum Colecionável da Turma Eco")
    st.caption("Digite seu apelido na aba Jogar para visualizar os mascotes desbloqueados no seu perfil.")

    html_album = """
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
      <meta charset="utf-8" />
      <link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@600;700&family=Nunito:wght@700;800&display=swap" rel="stylesheet" />
      <style>
        body {
          margin: 0;
          padding: 4px;
          background: transparent;
          font-family: 'Nunito', sans-serif;
        }
        .album-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
          gap: 12px;
        }
        .card-mascote {
          background: #FFFFFF;
          border: 3px solid #1E293B;
          border-radius: 20px;
          padding: 12px 8px;
          text-align: center;
          box-shadow: 0 5px 0 #1E293B;
        }
        .card-mascote.bloqueado {
          background: #E2E8F0;
          border-style: dashed;
        }
        .card-mascote img {
          height: 86px;
          width: auto;
          object-fit: contain;
        }
        .card-mascote.bloqueado img {
          filter: brightness(0) opacity(0.32);
        }
        .nome-m {
          font-family: 'Fredoka', sans-serif;
          font-size: 14px;
          color: #1E293B;
          margin-top: 6px;
        }
        .meta-m {
          font-size: 11.5px;
          font-weight: 800;
          color: #475569;
          margin-top: 3px;
        }
      </style>
    </head>
    <body>
      <div class="album-grid" id="grid"></div>
      <script>
        const MASCOTES = __MASCOTES__;
        const NOME = __NOME__;
        const DEF = [
          { nome: 'Planeta Iniciante', meta: 'Comece sua jornada', req: () => true },
          { nome: 'Planeta Explorador', meta: 'Faça 11+ pts em uma partida', req: (p) => (p.recordes?.campanha >= 11 || p.recordes?.infinito >= 11 || p.recordes?.tempo >= 11) },
          { nome: 'Super Guardião Eco', meta: 'Faça 26+ pts em uma partida', req: (p) => (p.recordes?.campanha >= 26 || p.recordes?.infinito >= 26 || p.recordes?.tempo >= 26) },
          { nome: 'Lixeirinha Verde', meta: 'Alcance Combo 5x', req: (p) => (p.melhorCombo >= 5) },
          { nome: 'Gotinha Protetora', meta: 'Use 2 Escudos 🛡️', req: (p) => (p.escudosUsados >= 2) },
          { nome: 'Árvore Sabedoria', meta: 'Recicle 25 itens no total', req: (p) => (p.totalAcertos >= 25) },
          { nome: 'Folhinha Turbo', meta: 'Ative o Fever 10x 🔥', req: (p) => (p.melhorCombo >= 10) }
        ];

        let perfil = {};
        if (NOME) {
          try {
            perfil = JSON.parse(localStorage.getItem('ecoguia_perfil_' + NOME.trim().toLowerCase()) || '{}');
          } catch (_) {}
        }

        const grid = document.getElementById('grid');
        grid.innerHTML = DEF.map((m, i) => {
          const ok = NOME && m.req(perfil);
          const src = MASCOTES[i] || '';
          return `
            <div class="card-mascote ${ok ? '' : 'bloqueado'}">
              <img src="${src}" alt="${m.nome}" />
              <div class="nome-m">${ok ? m.nome : '???'}</div>
              <div class="meta-m">${ok ? '✅ Desbloqueado!' : '🔒 ' + m.meta}</div>
            </div>
          `;
        }).join('');
      </script>
    </body>
    </html>
    """
    components.html(
        html_album.replace("__MASCOTES__", json.dumps(assets_uri.get("mascotes", []))).replace(
            "__NOME__", json.dumps(nome_seguro)
        ),
        height=230,
        scrolling=False,
    )

    st.markdown("### ♻️ Guia Rápido das Cores (Resolução CONAMA nº 275)")
    c1, c2, c3, c4, c5 = st.columns(5)

    with c1:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#2563EB;">🔵 1. Papel</h4>
                <p>Jornais, revistas, caixas de papelão, folhas de caderno e envelopes.</p>
                <p style="font-size:0.85rem; color:#B91C1C;"><b>Não recicla:</b> Caixa de pizza engordurada, papel higiênico e guardanapos usados.</p>
            </div>
            """
        )
    with c2:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#EF4444;">🔴 2. Plástico</h4>
                <p>Garrafas PET, potes de alimentos, embalagens de limpeza e sacolas.</p>
                <p style="font-size:0.85rem; color:#B91C1C;"><b>Dica:</b> Tire o excesso de líquido ou comida antes de descartar.</p>
            </div>
            """
        )
    with c3:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#15803D;">🟢 3. Vidro</h4>
                <p>Garrafas de bebidas, potes de conserva, frascos de perfume e copos.</p>
                <p style="font-size:0.85rem; color:#B91C1C;"><b>Atenção:</b> Espelhos, lâmpadas e porcelanas não vão na lixeira verde.</p>
            </div>
            """
        )
    with c4:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#CA8A04;">🟡 4. Metal</h4>
                <p>Latinhas de alumínio, latas de aço (milho, ervilha) e tampas metálicas.</p>
                <p style="font-size:0.85rem; color:#B91C1C;"><b>Importante:</b> Pilhas e baterias devem ir para pontos de coleta específicos.</p>
            </div>
            """
        )
    with c5:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#92400E;">🟤 5. Orgânico</h4>
                <p>Cascas de frutas e legumes, restos de alimentos, borra de café e pizza suja.</p>
                <p style="font-size:0.85rem; color:#15803D;"><b>Destino ideal:</b> Compostagem para virar adubo rico em nutrientes!</p>
            </div>
            """
        )
