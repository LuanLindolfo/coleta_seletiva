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
GITHUB_REPO = st.secrets.get("GITHUB_REPO", "")
GITHUB_FILE_PATH = "ranking.json"


# ==============================================================================
# CAMADA DE PERSISTÊNCIA SEGURA NO PYTHON (O TOKEN NUNCA SAI DO SERVIDOR)
# ==============================================================================
def ler_ranking_github():
    """Lê o ranking.json da API do GitHub e retorna os 5 melhores únicos."""
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return None, None, "GITHUB_TOKEN ou GITHUB_REPO não configurados nos Secrets."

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
            ordenados = sorted(
                dados,
                key=lambda x: (
                    -int(x.get("pontos", 0)),
                    -int(x.get("fase", 1)),
                    x.get("data", ""),
                ),
            )
            return ordenados[:5], payload["sha"], None
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", errors="ignore")
        if e.code == 404:
            return [], None, None
        return None, None, f"Erro HTTP {e.code}: {detalhe}"
    except Exception as e:
        return None, None, f"Erro de conexão: {e}"


def salvar_pontuacao_github(nome: str, pontos: int, fase: int, modo: str):
    """Valida, deduplica por jogador e grava o Top 5 diretamente pelo Python."""
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return False, "Secrets do GitHub não configurados."

    modos_validos = {"campanha", "infinito", "tempo"}
    if modo not in modos_validos:
        modo = "campanha"

    if not (0 <= pontos <= 99999 and 1 <= fase <= 5):
        return False, "Pontuação fora dos limites permitidos."

    nome_limpo = (nome or "Jogador").strip()[:20] or "Jogador"
    dados_atuais, sha_atual, erro = ler_ranking_github()
    if dados_atuais is None:
        return False, erro or "Falha ao ler ranking atual."

    agora_str = datetime.now().strftime("%d/%m %H:%M")
    dados_atuais.append(
        {
            "nome": nome_limpo,
            "pontos": int(pontos),
            "fase": int(fase),
            "modo": modo,
            "data": agora_str,
        }
    )

    dados_atuais.sort(
        key=lambda x: (
            -int(x.get("pontos", 0)),
            -int(x.get("fase", 1)),
            x.get("data", ""),
        )
    )

    unicos = []
    vistos = set()
    for item in dados_atuais:
        chave = str(item.get("nome", "Jogador")).strip().lower()
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(item)

    top5 = unicos[:5]
    conteudo_b64 = base64.b64encode(
        json.dumps(top5, ensure_ascii=False, indent=2).encode("utf-8")
    ).decode("utf-8")

    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{GITHUB_FILE_PATH}"
    body = {
        "message": f"chore: registra {pontos} pts de {nome_limpo} ({modo})",
        "content": conteudo_b64,
    }
    if sha_atual:
        body["sha"] = sha_atual

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        method="PUT",
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status in (200, 201):
                return True, f"✅ {pontos} pts salvos no Top 5 com segurança!"
            return False, f"Status inesperado: {resp.status}"
    except Exception as e:
        return False, f"Erro ao salvar no GitHub: {e}"


# Intercepta envio seguro vindo do jogo via Query Params
if "save_score" in st.query_params:
    try:
        qp = st.query_params
        token_partida = qp.get("sid", "")
        if token_partida and token_partida != st.session_state.get("ultimo_sid_salvo"):
            st.session_state["ultimo_sid_salvo"] = token_partida
            ok, msg = salvar_pontuacao_github(
                nome=qp.get("nome", "Jogador"),
                pontos=int(qp.get("pts", "0")),
                fase=int(qp.get("fase", "1")),
                modo=qp.get("modo", "campanha"),
            )
            st.session_state["flash_podio"] = (ok, msg)
    except Exception as exc:
        st.session_state["flash_podio"] = (False, f"Erro ao processar placar: {exc}")
    finally:
        st.query_params.clear()
        st.rerun()


# ==============================================================================
# RECORTE AUTOMÁTICO DAS SPRITE SHEETS E REMOÇÃO DE FUNDO XADREZ/BRANCO
# ==============================================================================
def _pil_para_data_uri(img: Image.Image, formato: str = "PNG") -> str:
    buf = io.BytesIO()
    if formato.upper() == "JPEG":
        img = img.convert("RGB")
        img.save(buf, format="JPEG", quality=88)
        mime = "image/jpeg"
    else:
        img.save(buf, format="PNG")
        mime = "image/png"
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:{mime};base64,{b64}"


def _remover_fundo_xadrez_bordas(img: Image.Image) -> Image.Image:
    """
    Remove fundo branco e quadriculado cinza/branco falso (checkerboard)
    usando flood-fill apenas a partir das bordas externas, preservando
    nuvens, olhos e textos brancos no interior da arte.
    """
    rgba = img.convert("RGBA")
    w, h = rgba.size
    pixels = rgba.load()
    visitado = [[False] * w for _ in range(h)]
    fila = deque()

    def eh_pixel_fundo(r, g, b, a):
        if a < 20:
            return True
        # Pixels neutros (cinza claro ou branco do quadriculado: R ≈ G ≈ B)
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
    """Recorta usando coordenadas proporcionais (0.0 a 1.0) independentes da resolução."""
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
    """Carrega todas as imagens anexadas, recorta cada sprite e devolve URIs prontas."""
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

    # 1. Interface Eco Gamer em Português (4 telas + botão Pressione ESPAÇO)
    img_ui = abrir_img("Interface Eco Gamer em Português_2.png") or abrir_img(
        "Interface Eco Gamer em Português.png"
    )
    if img_ui:
        uris["bg_jogo_1"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.012, 0.020, 0.492, 0.395, transparente=True), "PNG"
        )
        uris["bg_jogo_2"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.504, 0.012, 0.988, 0.392, transparente=True), "PNG"
        )
        uris["bg_fim"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.012, 0.400, 0.492, 0.795, transparente=True), "PNG"
        )
        uris["bg_vitoria"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.504, 0.400, 0.988, 0.795, transparente=True), "PNG"
        )
        uris["botao_espaco"] = _pil_para_data_uri(
            _recortar_relativo(img_ui, 0.290, 0.800, 0.710, 0.970, transparente=True), "PNG"
        )
    else:
        avisos.append("Interface Eco Gamer em Português.png")

    # 2. Lixeiras Coloridas para Reciclagem.png (5 lixeiras lado a lado)
    img_lix = abrir_img("Lixeiras Coloridas para Reciclagem.png")
    if img_lix:
        faixas_x = [(0.01, 0.205), (0.205, 0.402), (0.402, 0.598), (0.598, 0.795), (0.795, 0.99)]
        for x1, x2 in faixas_x:
            rec = _recortar_relativo(img_lix, x1, 0.10, x2, 0.88, transparente=True)
            uris["lixeira"].append(_pil_para_data_uri(rec))
    else:
        avisos.append("Lixeiras Coloridas para Reciclagem.png")

    # 3. Ícones Coloridos de Reciclagem.png (6 na linha superior + 4 na inferior)
    img_itens = abrir_img("Ícones Coloridos de Reciclagem.png")
    if img_itens:
        coords_itens = [
            (0.01, 0.14, 0.21, 0.45),  # 0 Jornal (Papel)
            (0.20, 0.16, 0.43, 0.47),  # 1 Caixa Papelão (Papel)
            (0.43, 0.09, 0.58, 0.48),  # 2 Garrafa PET (Plástico)
            (0.58, 0.19, 0.74, 0.48),  # 3 Copo Plástico (Plástico)
            (0.73, 0.11, 0.86, 0.48),  # 4 Garrafa Vidro (Vidro)
            (0.85, 0.18, 0.98, 0.48),  # 5 Pote Vidro (Vidro)
            (0.10, 0.56, 0.28, 0.91),  # 6 Latinha Amarela (Metal)
            (0.30, 0.57, 0.48, 0.90),  # 7 Lata Aço (Metal)
            (0.50, 0.53, 0.68, 0.90),  # 8 Maçã (Orgânico)
            (0.69, 0.52, 0.92, 0.90),  # 9 Casca Banana (Orgânico)
        ]
        for x1, y1, x2, y2 in coords_itens:
            rec = _recortar_relativo(img_itens, x1, y1, x2, y2, transparente=True)
            uris["lixo"].append(_pil_para_data_uri(rec))
    else:
        avisos.append("Ícones Coloridos de Reciclagem.png")

    # 4. Conjunto de power-ups cartunescos para jogo.png (4 em cima + 3 embaixo)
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

    # 5. Barril Tóxico com Slime Neon.png
    img_barril = abrir_img("Barril Tóxico com Slime Neon.png")
    if img_barril:
        uris["barril_toxico"] = _pil_para_data_uri(_remover_fundo_xadrez_bordas(img_barril))
    else:
        avisos.append("Barril Tóxico com Slime Neon.png")

    # 6. Banners Gamificados de Reciclagem.png (5 banners de ERRO)
    img_err = abrir_img("Banners Gamificados de Reciclagem.png")
    if img_err:
        coords_banners = [
            (0.015, 0.05, 0.495, 0.37),  # 1 Papel
            (0.505, 0.05, 0.985, 0.37),  # 2 Plástico
            (0.015, 0.37, 0.495, 0.68),  # 3 Vidro
            (0.505, 0.37, 0.985, 0.68),  # 4 Metal
            (0.240, 0.68, 0.760, 0.98),  # 5 Orgânico
        ]
        for x1, y1, x2, y2 in coords_banners:
            rec = _recortar_relativo(img_err, x1, y1, x2, y2, transparente=True)
            uris["banners_erro"].append(_pil_para_data_uri(rec))
    else:
        avisos.append("Banners Gamificados de Reciclagem.png")

    # 7. Banners Coloridos da Reciclagem.png (5 banners de DICA tecla 1-5)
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

    # 8. Turma Eco_ Evolução e Amigos.png (7 mascotes para enciclopédia)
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
        --eco-green-dark: #15803D;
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
        max-width: 1180px !important;
        padding-top: 1.2rem !important;
        padding-bottom: 2.2rem !important;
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
        background: var(--cream-soft);
        border: var(--border-ink-thick);
        border-radius: 24px;
        padding: 18px;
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
        padding: 11px 14px;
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
        padding: 4px 12px;
        border-radius: 999px;
        border: 2.5px solid var(--ink);
        box-shadow: 0 3px 0 var(--ink);
        text-shadow: 0 1.5px 0 var(--ink);
      }

      div[data-baseweb="tab-list"] {
        gap: 10px !important;
        border-bottom: none !important;
        margin-bottom: 8px !important;
      }

      button[data-baseweb="tab"] {
        font-family: 'Fredoka', sans-serif !important;
        font-weight: 700 !important;
        font-size: 0.98rem !important;
        background: #FFFFFF !important;
        border: var(--border-ink) !important;
        border-radius: 999px !important;
        padding: 8px 18px !important;
        box-shadow: 0 4px 0 var(--ink) !important;
      }

      button[data-baseweb="tab"][aria-selected="true"] {
        background: var(--eco-yellow) !important;
        transform: translateY(-2px) !important;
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
      .mascote-strip {
        display: flex;
        flex-wrap: wrap;
        justify-content: center;
        gap: 14px;
        background: #FFFFFF;
        border: var(--border-ink);
        border-radius: 22px;
        padding: 16px;
        margin-top: 18px;
        box-shadow: 0 6px 0 var(--ink);
      }
      .mascote-strip img {
        height: 110px;
        width: auto;
        object-fit: contain;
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
# ABAS PRINCIPAIS: JOGO + PÓDIO | ENCICLOPÉDIA "APRENDA JOGANDO"
# ==============================================================================
aba_jogar, aba_guia = st.tabs(["🎮 Jogar & Pódio Oficial", "📚 Enciclopédia: Aprenda Jogando"])

with aba_jogar:
    col_jogo, col_ranking = st.columns([1.65, 1], gap="large")

    with col_jogo:
        c_nome, c_modo = st.columns([1.1, 1])
        with c_nome:
            nome_jogador = st.text_input(
                "👤 Seu apelido:",
                value="Jogador",
                max_chars=20,
                placeholder="Digite seu apelido...",
                key="input_apelido",
            )
        with c_modo:
            modo_label = st.selectbox(
                "🕹️ Modo de Jogo:",
                [
                    "🚩 Campanha (5 Fases)",
                    "♾️ Infinito (Arcade)",
                    "⏱️ Contra o Relógio (60s)",
                ],
                key="select_modo",
            )

        nome_seguro = (nome_jogador or "Jogador").strip()[:20] or "Jogador"
        modo_codigo = (
            "campanha"
            if "Campanha" in modo_label
            else ("infinito" if "Infinito" in modo_label else "tempo")
        )

        html_template = """
        <!DOCTYPE html>
        <html lang="pt-BR">
        <head>
          <meta charset="utf-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
          <link rel="preconnect" href="https://fonts.googleapis.com" />
          <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
          <link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@600;700&family=Nunito:wght@700;800;900&display=swap" rel="stylesheet" />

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
              padding: 4px 4px 12px 4px;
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
              display: flex;
              flex-direction: column;
              align-items: center;
              background: var(--cream-bg);
              border: var(--border-ink-thick);
              border-radius: 26px;
              padding: 12px;
              box-shadow: 0 8px 0 var(--ink), inset 0 4px 0 rgba(255, 255, 255, 0.7);
            }

            .canvas-frame {
              width: 100%;
              border: var(--border-ink-thick);
              border-radius: 20px;
              background: #7DD3FC;
              padding: 4px;
              box-shadow: 0 6px 0 var(--ink);
              overflow: hidden;
            }

            canvas {
              width: 100%;
              height: auto;
              aspect-ratio: 16 / 10;
              background: #7DD3FC;
              border-radius: 14px;
              outline: none;
              touch-action: none;
              display: block;
            }

            #banner-status-podio {
              display: none;
              position: absolute;
              bottom: 145px;
              left: 50%;
              transform: translateX(-50%);
              background: var(--eco-yellow);
              color: var(--ink);
              font-family: 'Fredoka', sans-serif;
              font-weight: 700;
              font-size: 14px;
              padding: 10px 20px;
              border-radius: 999px;
              box-shadow: 0 5px 0 var(--ink);
              border: var(--border-ink);
              z-index: 20;
              white-space: nowrap;
            }

            .lixeiras-touch {
              display: grid;
              grid-template-columns: repeat(5, 1fr);
              gap: 8px;
              width: 100%;
              margin-top: 12px;
            }

            .btn-lixeira {
              border: var(--border-ink);
              border-radius: 16px;
              padding: 10px 4px;
              font-family: 'Fredoka', sans-serif;
              font-weight: 700;
              font-size: 14px;
              color: #FFFFFF;
              text-shadow:
                -1.5px -1.5px 0 #1E293B,
                 1.5px -1.5px 0 #1E293B,
                -1.5px  1.5px 0 #1E293B,
                 1.5px  1.5px 0 #1E293B,
                 0px    2.5px 0 #1E293B;
              cursor: pointer;
              box-shadow: 0 5px 0 var(--ink), var(--gloss-top);
              transition: transform 0.14s ease, filter 0.14s ease;
              text-align: center;
            }

            .b1 { background: var(--eco-blue); }
            .b2 { background: var(--eco-red); }
            .b3 { background: var(--eco-green); }
            .b4 { background: var(--eco-yellow); }
            .b5 { background: var(--eco-brown); }

            .btn-lixeira.ativa {
              transform: translateY(-3px) scale(1.05);
              outline: 3.5px solid var(--eco-yellow);
              outline-offset: 2px;
              box-shadow: 0 7px 0 var(--ink), var(--gloss-top);
              filter: brightness(1.08);
            }

            .barra-inferior {
              margin-top: 12px;
              width: 100%;
              background: #FFFFFF;
              border: var(--border-ink);
              border-radius: 18px;
              padding: 8px 12px;
              box-shadow: 0 4px 0 var(--ink);
              display: flex;
              flex-wrap: wrap;
              justify-content: space-between;
              align-items: center;
              gap: 8px;
              font-size: 13px;
              font-weight: 800;
            }

            .acoes {
              display: flex;
              gap: 6px;
              flex-wrap: wrap;
            }

            .btn-mini {
              background: var(--sky-bg);
              color: var(--ink);
              border: 2.5px solid var(--ink);
              border-radius: 999px;
              padding: 6px 13px;
              font-family: 'Fredoka', sans-serif;
              font-size: 13px;
              font-weight: 700;
              cursor: pointer;
              box-shadow: 0 3px 0 var(--ink);
            }

            #btn-iniciar-top {
              background: var(--eco-green);
              color: #FFFFFF;
              text-shadow: 0 1.5px 0 var(--ink);
            }

            .badges-strip {
              margin-top: 10px;
              width: 100%;
              display: flex;
              flex-wrap: wrap;
              gap: 6px;
              justify-content: center;
            }

            .badge-pill {
              font-family: 'Fredoka', sans-serif;
              font-size: 12px;
              font-weight: 600;
              padding: 4px 11px;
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
            <div class="canvas-frame">
              <canvas id="game" width="640" height="400" tabindex="0"></canvas>
            </div>

            <div id="banner-status-podio">⏳ Enviando pontuação segura...</div>

            <div class="lixeiras-touch">
              <button type="button" class="btn-lixeira b1 ativa" data-tipo="1">1·Papel</button>
              <button type="button" class="btn-lixeira b2" data-tipo="2">2·Plást.</button>
              <button type="button" class="btn-lixeira b3" data-tipo="3">3·Vidro</button>
              <button type="button" class="btn-lixeira b4" data-tipo="4">4·Metal</button>
              <button type="button" class="btn-lixeira b5" data-tipo="5">5·Orgân.</button>
            </div>

            <div class="barra-inferior">
              <span id="status-foco">Clique na tela ou aperte ESPAÇO</span>
              <div class="acoes">
                <button class="btn-mini" id="btn-iniciar-top" type="button">▶ Jogar</button>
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

              const canvas = document.getElementById('game');
              const ctx = canvas.getContext('2d');

              const btnLixeiras = document.querySelectorAll('.btn-lixeira');
              const btnIniciar = document.getElementById('btn-iniciar-top');
              const btnPausar = document.getElementById('btn-pausar');
              const btnMute = document.getElementById('btn-mute');
              const statusFoco = document.getElementById('status-foco');
              const badgesContainer = document.getElementById('badges-container');
              const bannerPodio = document.getElementById('banner-status-podio');

              const INK = '#1E293B';

              function loadImg(src) {
                const img = new Image();
                if (src) img.src = src;
                return img;
              }
              function loadAudio(src) {
                return src ? new Audio(src) : null;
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

              let muted = false;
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

              const ITENS_NORMAIS = [
                { tipo: 1, nome: 'Jornal', sprite: imgs.lixo[0] },
                { tipo: 1, nome: 'Papelão', sprite: imgs.lixo[1] },
                { tipo: 2, nome: 'Garrafa PET', sprite: imgs.lixo[2] },
                { tipo: 2, nome: 'Copo Plástico', sprite: imgs.lixo[3] },
                { tipo: 3, nome: 'Garrafa Vidro', sprite: imgs.lixo[4] },
                { tipo: 3, nome: 'Pote Vidro', sprite: imgs.lixo[5] },
                { tipo: 4, nome: 'Latinha', sprite: imgs.lixo[6] },
                { tipo: 4, nome: 'Lata Aço', sprite: imgs.lixo[7] },
                { tipo: 5, nome: 'Maçã', sprite: imgs.lixo[8] },
                { tipo: 5, nome: 'Casca Banana', sprite: imgs.lixo[9] },
                { tipo: 5, nome: 'Pizza Suja (+2)', sprite: imgs.extras.pizza, bonus: 2 }
              ];

              const ITENS_ESPECIAIS = [
                { tipo: 0, nome: 'Coringa ♻️', sprite: imgs.extras.coringa, especial: 'coringa' },
                { tipo: 0, nome: 'Vida +1 ❤️', sprite: imgs.extras.vida, especial: 'vida' },
                { tipo: 0, nome: 'Ímã 5s 🧲', sprite: imgs.extras.ima, especial: 'ima' },
                { tipo: 0, nome: 'Escudo 🛡️', sprite: imgs.extras.escudo, especial: 'escudo' },
                { tipo: 0, nome: 'Freeze 6s ❄️', sprite: imgs.extras.freeze, especial: 'freeze' },
                { tipo: 0, nome: 'Saco Eco +25', sprite: imgs.extras.saco, especial: 'saco' },
                { tipo: 0, nome: 'TÓXICO ☣️', sprite: imgs.barrilToxico, especial: 'toxico' }
              ];

              const BADGES_DEF = [
                { id: 'primeiro', label: '🌱 1ª Coleta', req: (s) => s.acertos >= 1 },
                { id: 'combo5', label: '⚡ Combo 5x', req: (s) => s.maxCombo >= 5 },
                { id: 'eco150', label: '🏆 150 Pontos', req: (s) => s.pontos >= 150 },
                { id: 'mestre300', label: '🌍 Guardião 300+', req: (s) => s.pontos >= 300 }
              ];

              const unlockedBadges = new Set();

              function enviarPlacarSeguroParaPython(ptsFinal) {
                const pts = Math.max(0, Math.round(ptsFinal));
                if (pts <= 0) return;
                const faseAlcancada = Math.max(1, Math.min(5, Math.floor(pts / 80) + 1));

                bannerPodio.style.display = 'block';
                bannerPodio.textContent = `⏳ Registrando ${pts} pts no Top 5...`;

                setTimeout(() => {
                  try {
                    const sid = Date.now() + '_' + Math.floor(Math.random() * 10000);
                    const url = new URL(window.parent.location.href);
                    url.searchParams.set('save_score', '1');
                    url.searchParams.set('sid', sid);
                    url.searchParams.set('nome', NOME_JOGADOR);
                    url.searchParams.set('pts', String(pts));
                    url.searchParams.set('fase', String(faseAlcancada));
                    url.searchParams.set('modo', MODO_JOGO);
                    window.parent.location.href = url.toString();
                  } catch (e) {
                    bannerPodio.textContent = `✅ Partida encerrada: ${pts} pts!`;
                  }
                }, 1400);
              }

              const state = {
                rodando: false,
                pausado: false,
                gameOver: false,
                vitoria: false,
                tipoAtivo: 1,
                playerX: 320,
                targetX: 320,
                pontos: 0,
                recorde: Number(localStorage.getItem('ecoguia_arcade_best') || 0),
                vidas: 3,
                combo: 0,
                maxCombo: 0,
                acertos: 0,
                tempoRestante: 60,
                imaTimer: 0,
                freezeTimer: 0,
                escudoAtivo: false,
                bannerErroIdx: -1,
                bannerErroTimer: 0,
                bannerDicaIdx: -1,
                bannerDicaTimer: 0,
                itens: [],
                particulas: [],
                popups: [],
                spawnTimer: 0,
                shakeTimer: 0,
                binBounce: 0
              };

              function renderBadges() {
                badgesContainer.innerHTML = BADGES_DEF.map(b => {
                  const ok = unlockedBadges.has(b.id);
                  return `<span class="badge-pill ${ok ? 'unlocked' : ''}">${b.label}</span>`;
                }).join('');
              }

              function checkBadges() {
                let mudou = false;
                BADGES_DEF.forEach(b => {
                  if (!unlockedBadges.has(b.id) && b.req(state)) {
                    unlockedBadges.add(b.id);
                    mudou = true;
                    addPopup(state.playerX, 240, `Medalha: ${b.label}!`, '#FACC15');
                  }
                });
                if (mudou) renderBadges();
              }

              function selecionarLixeira(tipo) {
                const t = Number(tipo);
                if (!LIXEIRAS[t]) return;
                if (state.tipoAtivo !== t) {
                  state.tipoAtivo = t;
                  state.binBounce = 1;
                }
                btnLixeiras.forEach(btn => {
                  btn.classList.toggle('ativa', Number(btn.dataset.tipo) === t);
                });
              }

              function iniciarJogo() {
                bannerPodio.style.display = 'none';
                state.rodando = true;
                state.pausado = false;
                state.gameOver = false;
                state.vitoria = false;
                state.pontos = 0;
                state.vidas = 3;
                state.combo = 0;
                state.maxCombo = 0;
                state.acertos = 0;
                state.tempoRestante = 60;
                state.imaTimer = 0;
                state.freezeTimer = 0;
                state.escudoAtivo = false;
                state.bannerErroTimer = 0;
                state.bannerDicaTimer = 0;
                state.itens = [];
                state.particulas = [];
                state.popups = [];
                state.spawnTimer = 0.35;
                btnIniciar.textContent = '↻ Reiniciar';
                btnPausar.textContent = '⏸ Pausar';
                statusFoco.textContent = 'Teclas 1-5 mudam a lixeira • ← → ou toque movem';
                canvas.focus();
                spawnItem();
              }

              function alternarPausa() {
                if (!state.rodando || state.gameOver) return;
                state.pausado = !state.pausado;
                btnPausar.textContent = state.pausado ? '▶ Retomar' : '⏸ Pausar';
              }

              function spawnItem() {
                const ehEspecial = Math.random() < 0.22;
                const lista = ehEspecial ? ITENS_ESPECIAIS : ITENS_NORMAIS;
                const modelo = lista[Math.floor(Math.random() * lista.length)];
                const nivel = Math.min(2.3, 1 + state.pontos / 250);
                state.itens.push({
                  ...modelo,
                  x: 68 + Math.random() * (canvas.width - 136),
                  y: -28,
                  vy: (95 + Math.random() * 32) * nivel,
                  rot: (Math.random() - 0.5) * 0.3,
                  vrot: (Math.random() - 0.5) * 1.3
                });
              }

              function addPopup(x, y, texto, cor = '#FFFFFF') {
                state.popups.push({ x, y, texto, cor, vida: 1.05 });
              }

              function addBurst(x, y, cor) {
                for (let i = 0; i < 12; i++) {
                  const ang = (Math.PI * 2 * i) / 12 + Math.random() * 0.3;
                  const vel = 55 + Math.random() * 90;
                  state.particulas.push({
                    x, y,
                    vx: Math.cos(ang) * vel,
                    vy: Math.sin(ang) * vel - 30,
                    r: 4 + Math.random() * 3,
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
                const bg = state.pontos >= 150 ? imgs.bg2 : imgs.bg1;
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
              }

              function desenharLixeiraPlayer() {
                const info = LIXEIRAS[state.tipoAtivo];
                const sprite = imgs.lixeira[info.idx];
                const x = state.playerX;
                const y = 328;
                const bounceScaleY = 1 + state.binBounce * 0.14;
                const bounceScaleX = 1 - state.binBounce * 0.08;

                ctx.save();
                ctx.translate(x, y + 40);
                ctx.scale(bounceScaleX, bounceScaleY);
                ctx.translate(0, -40);

                if (state.escudoAtivo) {
                  ctx.strokeStyle = '#38BDF8';
                  ctx.lineWidth = 4;
                  ctx.beginPath();
                  ctx.arc(0, 4, 52, 0, Math.PI * 2);
                  ctx.stroke();
                }

                if (state.imaTimer > 0) {
                  ctx.strokeStyle = '#FACC15';
                  ctx.lineWidth = 3;
                  ctx.setLineDash([6, 4]);
                  ctx.beginPath();
                  ctx.arc(0, 4, 58, 0, Math.PI * 2);
                  ctx.stroke();
                  ctx.setLineDash([]);
                }

                ctx.fillStyle = 'rgba(0, 0, 0, 0.28)';
                ctx.beginPath();
                ctx.ellipse(0, 48, 38, 8, 0, 0, Math.PI * 2);
                ctx.fill();

                if (sprite && sprite.complete && sprite.naturalWidth > 0) {
                  ctx.drawImage(sprite, -40, -44, 80, 94);
                } else {
                  ctx.fillStyle = info.cor;
                  roundRectPath(-30, -20, 60, 64, 12);
                  ctx.fill();
                }

                ctx.restore();
              }

              function desenharItem(item) {
                ctx.save();
                ctx.translate(item.x, item.y);
                ctx.rotate(item.rot);

                if (item.sprite && item.sprite.complete && item.sprite.naturalWidth > 0) {
                  const tam = item.especial === 'toxico' ? 62 : 54;
                  ctx.drawImage(item.sprite, -tam / 2, -tam / 2, tam, tam);
                }
                ctx.restore();

                ctx.save();
                ctx.font = '800 10.5px Nunito, sans-serif';
                const w = ctx.measureText(item.nome).width + 12;
                ctx.fillStyle = item.especial === 'toxico' ? '#FEE2E2' : '#FFFFFF';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 2;
                roundRectPath(item.x - w / 2, item.y + 27, w, 16, 8);
                ctx.fill();
                ctx.stroke();
                ctx.fillStyle = item.especial === 'toxico' ? '#B91C1C' : INK;
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(item.nome, item.x, item.y + 35);
                ctx.restore();
              }

              function desenharHUD() {
                ctx.save();
                ctx.fillStyle = '#FFFFFF';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3;
                roundRectPath(14, 12, 142, 34, 17);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = INK;
                ctx.font = '700 15px Fredoka, sans-serif';
                ctx.textAlign = 'left';
                ctx.textBaseline = 'middle';
                ctx.fillText(`⭐ ${state.pontos} pts`, 26, 29);

                roundRectPath(166, 12, 165, 34, 17);
                ctx.fill();
                ctx.stroke();

                const coracoes = '❤️'.repeat(Math.max(0, state.vidas)) + '🤍'.repeat(Math.max(0, 3 - state.vidas));
                ctx.font = '700 13px Nunito, sans-serif';
                ctx.textAlign = 'center';
                if (MODO_JOGO === 'tempo') {
                  ctx.fillText(`⏱️ ${Math.ceil(state.tempoRestante)}s  🔥${state.combo}x`, 248, 29);
                } else {
                  ctx.fillText(state.combo >= 2 ? `${coracoes}  🔥${state.combo}x` : coracoes, 248, 29);
                }

                let badgeX = canvas.width - 14;
                if (state.imaTimer > 0) {
                  const txt = `🧲 ${Math.ceil(state.imaTimer)}s`;
                  ctx.fillStyle = '#FEF08A';
                  roundRectPath(badgeX - 74, 12, 74, 32, 16);
                  ctx.fill();
                  ctx.stroke();
                  ctx.fillStyle = INK;
                  ctx.fillText(txt, badgeX - 37, 28);
                  badgeX -= 82;
                }
                if (state.freezeTimer > 0) {
                  const txt = `❄️ ${Math.ceil(state.freezeTimer)}s`;
                  ctx.fillStyle = '#BAE6FD';
                  roundRectPath(badgeX - 74, 12, 74, 32, 16);
                  ctx.fill();
                  ctx.stroke();
                  ctx.fillStyle = INK;
                  ctx.fillText(txt, badgeX - 37, 28);
                  badgeX -= 82;
                }
                if (state.escudoAtivo) {
                  const txt = `🛡️ Ativo`;
                  ctx.fillStyle = '#DBEAFE';
                  roundRectPath(badgeX - 82, 12, 82, 32, 16);
                  ctx.fill();
                  ctx.stroke();
                  ctx.fillStyle = INK;
                  ctx.fillText(txt, badgeX - 41, 28);
                }

                if (state.bannerErroTimer > 0 && state.bannerErroIdx >= 0) {
                  const bErr = imgs.bannersErro[state.bannerErroIdx];
                  if (bErr && bErr.complete && bErr.naturalWidth > 0) {
                    ctx.drawImage(bErr, 120, 54, 400, 74);
                  }
                } else if (state.bannerDicaTimer > 0 && state.bannerDicaIdx >= 0) {
                  const bDica = imgs.bannersDica[state.bannerDicaIdx];
                  if (bDica && bDica.complete && bDica.naturalWidth > 0) {
                    ctx.drawImage(bDica, 130, 54, 380, 70);
                  }
                }

                ctx.restore();
              }

              function desenharOverlayInicialOuFim() {
                ctx.save();
                if (!state.gameOver) {
                  if (imgs.telaInicio && imgs.telaInicio.complete && imgs.telaInicio.naturalWidth > 0) {
                    ctx.drawImage(imgs.telaInicio, 0, 0, canvas.width, canvas.height);
                    ctx.restore();
                    return;
                  }
                } else {
                  const telaFim = state.vitoria ? imgs.bgVitoria : imgs.bgFim;
                  if (telaFim && telaFim.complete && telaFim.naturalWidth > 0) {
                    ctx.drawImage(telaFim, 0, 0, canvas.width, canvas.height);
                  }
                }

                ctx.fillStyle = 'rgba(254, 252, 232, 0.94)';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3.5;
                roundRectPath(150, 252, 340, 44, 22);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = INK;
                ctx.font = '800 14px Nunito, sans-serif';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(
                  `⭐ Pontos: ${state.pontos}   •   🏆 Recorde: ${state.recorde}   •   🔥 Combo: ${state.maxCombo}x`,
                  320,
                  274
                );

                if (imgs.botaoEspaco && imgs.botaoEspaco.complete && imgs.botaoEspaco.naturalWidth > 0) {
                  ctx.drawImage(imgs.botaoEspaco, 185, 304, 270, 72);
                }
                ctx.restore();
              }

              let lastTime = performance.now();

              function encerrarPartida(venceu = false) {
                state.gameOver = true;
                state.vitoria = venceu;
                state.rodando = false;
                playSound(venceu ? sons.vitoria : sons.fim);
                statusFoco.textContent = `Fim de jogo! Pontuação: ${state.pontos} pts`;
                enviarPlacarSeguroParaPython(state.pontos);
              }

              function aplicarDano(xPopup, textoErro, tipoCorreto = 0) {
                if (state.escudoAtivo) {
                  state.escudoAtivo = false;
                  addBurst(state.playerX, 310, '#38BDF8');
                  addPopup(state.playerX, 270, '🛡️ Escudo protegeu!', '#2563EB');
                  return;
                }
                state.combo = 0;
                if (MODO_JOGO !== 'tempo') state.vidas -= 1;
                state.shakeTimer = 0.25;
                playSound(sons.erro);
                addBurst(xPopup, 300, '#EF4444');
                addPopup(xPopup, 275, textoErro, '#B91C1C');

                if (tipoCorreto >= 1 && tipoCorreto <= 5) {
                  state.bannerErroIdx = tipoCorreto - 1;
                  state.bannerErroTimer = 2.6;
                  state.bannerDicaTimer = 0;
                }
              }

              function update(dt) {
                if (state.binBounce > 0) state.binBounce = Math.max(0, state.binBounce - dt * 5);
                if (state.shakeTimer > 0) state.shakeTimer = Math.max(0, state.shakeTimer - dt);
                if (state.imaTimer > 0) state.imaTimer = Math.max(0, state.imaTimer - dt);
                if (state.freezeTimer > 0) state.freezeTimer = Math.max(0, state.freezeTimer - dt);
                if (state.bannerErroTimer > 0) state.bannerErroTimer = Math.max(0, state.bannerErroTimer - dt);
                if (state.bannerDicaTimer > 0) state.bannerDicaTimer = Math.max(0, state.bannerDicaTimer - dt);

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
                  state.spawnTimer = Math.max(0.72, 1.75 - state.pontos / 320);
                }

                const fatorVelocidade = state.freezeTimer > 0 ? 0.45 : 1.0;

                for (let i = state.itens.length - 1; i >= 0; i--) {
                  const item = state.itens[i];
                  item.y += item.vy * fatorVelocidade * dt;
                  item.rot += item.vrot * dt;

                  if (state.imaTimer > 0 && item.especial !== 'toxico') {
                    if (item.tipo === state.tipoAtivo || item.especial) {
                      item.x += (state.playerX - item.x) * Math.min(1, dt * 6.5);
                    }
                  }

                  const distX = Math.abs(item.x - state.playerX);
                  if (item.y >= 295 && item.y <= 345 && distX < 46) {
                    if (item.especial === 'toxico') {
                      aplicarDano(item.x, '☣️ Barril Tóxico!');
                    } else if (item.especial === 'vida') {
                      state.vidas = Math.min(5, state.vidas + 1);
                      playSound(sons.acerto);
                      addBurst(item.x, 300, '#22C55E');
                      addPopup(item.x, 270, '+1 Vida ❤️', '#15803D');
                    } else if (item.especial === 'ima') {
                      state.imaTimer = 5.0;
                      playSound(sons.acerto);
                      addBurst(item.x, 300, '#FACC15');
                      addPopup(item.x, 270, '🧲 Ímã 5s!', '#CA8A04');
                    } else if (item.especial === 'escudo') {
                      state.escudoAtivo = true;
                      playSound(sons.acerto);
                      addBurst(item.x, 300, '#38BDF8');
                      addPopup(item.x, 270, '🛡️ Escudo Ativo!', '#2563EB');
                    } else if (item.especial === 'freeze') {
                      state.freezeTimer = 6.0;
                      playSound(sons.acerto);
                      addBurst(item.x, 300, '#7DD3FC');
                      addPopup(item.x, 270, '❄️ Freeze 6s!', '#0284C7');
                    } else if (item.especial === 'saco' || item.especial === 'coringa' || item.tipo === state.tipoAtivo) {
                      state.combo += 1;
                      state.maxCombo = Math.max(state.maxCombo, state.combo);
                      state.acertos += 1;
                      const extraSaco = item.especial === 'saco' ? 25 : (item.bonus || 0);
                      const ganho = 10 + extraSaco + Math.min(20, (state.combo - 1) * 2);
                      state.pontos += ganho;
                      if (state.pontos > state.recorde) {
                        state.recorde = state.pontos;
                        localStorage.setItem('ecoguia_arcade_best', String(state.recorde));
                      }
                      state.binBounce = 1;
                      playSound(sons.acerto);
                      addBurst(item.x, 300, LIXEIRAS[state.tipoAtivo].cor);
                      addPopup(item.x, 270, `+${ganho}`, '#15803D');
                      checkBadges();

                      if (MODO_JOGO === 'campanha' && state.acertos >= 40) {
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

                  if (item.y > 375) {
                    if (!item.especial) {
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
                if (state.shakeTimer > 0) {
                  const dx = (Math.random() - 0.5) * 8;
                  const dy = (Math.random() - 0.5) * 8;
                  ctx.translate(dx, dy);
                }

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
                  ctx.font = '700 16px Fredoka, sans-serif';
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
                  roundRectPath(210, 165, 220, 64, 20);
                  ctx.fill();
                  ctx.stroke();
                  ctx.fillStyle = INK;
                  ctx.font = '700 24px Fredoka, sans-serif';
                  ctx.textAlign = 'center';
                  ctx.textBaseline = 'middle';
                  ctx.fillText('⏸ JOGO PAUSADO', 320, 197);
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

              btnIniciar.addEventListener('click', iniciarJogo);
              btnPausar.addEventListener('click', alternarPausa);
              btnMute.addEventListener('click', () => {
                muted = !muted;
                btnMute.textContent = muted ? '🔇 Mudo' : '🔊 Som';
              });

              function moverParaPonteiro(clientX) {
                const rect = canvas.getBoundingClientRect();
                const relX = ((clientX - rect.left) / rect.width) * canvas.width;
                state.targetX = Math.max(48, Math.min(canvas.width - 48, relX));
              }

              canvas.addEventListener('pointerdown', (e) => {
                canvas.focus();
                if (!state.rodando) {
                  iniciarJogo();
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
                  state.targetX = Math.max(48, state.targetX - 44);
                } else if (e.key === 'ArrowRight' || e.key === 'd' || e.key === 'D') {
                  state.targetX = Math.min(canvas.width - 48, state.targetX + 44);
                } else if (e.code === 'Space') {
                  e.preventDefault();
                  if (!state.rodando) iniciarJogo();
                  else alternarPausa();
                } else if (e.key === 'p' || e.key === 'P') {
                  alternarPausa();
                } else if (e.key === 'm' || e.key === 'M') {
                  muted = !muted;
                  btnMute.textContent = muted ? '🔇 Mudo' : '🔊 Som';
                }
              });

              renderBadges();
              requestAnimationFrame(loop);
            })();
          </script>
        </body>
        </html>
        """

        html_final = (
            html_template.replace("__ASSETS_URI__", json.dumps(assets_uri))
            .replace("__NOME_JOGADOR__", json.dumps(nome_seguro))
            .replace("__MODO_JOGO__", json.dumps(modo_codigo))
        )

        components.html(html_final, height=640, scrolling=False)

    # ==========================================================================
    # COLUNA DIREITA: PÓDIO TOP 5 OFICIAL
    # ==========================================================================
    with col_ranking:
        with st.container(key="ranking_panel"):
            c_tit, c_btn = st.columns([2, 1])
            with c_tit:
                st.subheader("🏆 Pódio Top 5")
            with c_btn:
                if st.button("🔄 Atualizar", key="btn_refresh_rank", use_container_width=True):
                    st.rerun()

            if "flash_podio" in st.session_state:
                ok_flash, msg_flash = st.session_state.pop("flash_podio")
                if ok_flash:
                    st.success(msg_flash)
                else:
                    st.error(msg_flash)

            ranking, _, erro_rank = ler_ranking_github()
            if erro_rank:
                st.warning(erro_rank)
            elif not ranking:
                st.info("Nenhuma pontuação registrada ainda. Seja o 1º no pódio!")
            else:
                medalhas = ["🥇", "🥈", "🥉", "4º", "5º"]
                for idx, item in enumerate(ranking):
                    classe_tier = f"podium-{idx + 1}" if idx < 3 else ""
                    pos = medalhas[idx] if idx < len(medalhas) else f"{idx + 1}º"
                    nome_r = item.get("nome", "Jogador")
                    pts_r = item.get("pontos", 0)
                    modo_r = str(item.get("modo", "campanha")).capitalize()
                    data_r = item.get("data", "")

                    st.html(
                        f"""
                        <div class="podium-row {classe_tier}">
                            <div>
                                <div style="font-size: 1rem;">{pos} <b>{nome_r}</b></div>
                                <div style="font-size: 0.78rem; opacity: 0.8;">{modo_r} • {data_r}</div>
                            </div>
                            <div class="podium-pts">{pts_r} pts</div>
                        </div>
                        """
                    )

# ==============================================================================
# ABA 2: ENCICLOPÉDIA "APRENDA JOGANDO"
# ==============================================================================
with aba_guia:
    st.markdown("### ♻️ Guia Rápido das Cores (Resolução CONAMA nº 275)")
    c1, c2, c3, c4, c5 = st.columns(5)

    with c1:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#2563EB;">🔵 1. Papel</h4>
                <p>Jornais, revistas, caixas de papelão, folhas de caderno e envelopes.</p>
                <p style="font-size:0.85rem; color:#B91C1C;"><b>Não recicla:</b> Papel engordurado (caixa de pizza suja), papel higiênico e guardanapos usados.</p>
            </div>
            """
        )
    with c2:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#EF4444;">🔴 2. Plástico</h4>
                <p>Garrafas PET, potes de alimentos, embalagens de produtos de limpeza e sacolas.</p>
                <p style="font-size:0.85rem; color:#B91C1C;"><b>Dica:</b> Passe uma água rápida para tirar excesso de comida antes de descartar.</p>
            </div>
            """
        )
    with c3:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#15803D;">🟢 3. Vidro</h4>
                <p>Garrafas de bebidas, potes de conserva, frascos de perfume e copos.</p>
                <p style="font-size:0.85rem; color:#B91C1C;"><b>Atenção:</b> Espelhos, lâmpadas e porcelanas têm composição diferente e não vão aqui.</p>
            </div>
            """
        )
    with c4:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#CA8A04;">🟡 4. Metal</h4>
                <p>Latinhas de alumínio, latas de aço (milho, ervilha), tampas metálicas e ferragens.</p>
                <p style="font-size:0.85rem; color:#B91C1C;"><b>Importante:</b> Pilhas e baterias devem ir para pontos de coleta específicos.</p>
            </div>
            """
        )
    with c5:
        st.html(
            """
            <div class="wiki-card">
                <h4 style="color:#92400E;">🟤 5. Orgânico</h4>
                <p>Cascas de frutas e legumes, restos de alimentos, borra de café e folhas secas.</p>
                <p style="font-size:0.85rem; color:#15803D;"><b>Destino ideal:</b> Compostagem para virar adubo rico em nutrientes!</p>
            </div>
            """
        )

    if assets_uri.get("mascotes"):
        imgs_html = "".join(
            f'<img src="{uri}" alt="Mascote EcoGuia" />' for uri in assets_uri["mascotes"] if uri
        )
        st.html(f'<div class="mascote-strip">{imgs_html}</div>')
