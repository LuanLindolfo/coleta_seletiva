import base64
import json
import mimetypes
import os
import urllib.request
import urllib.error
from datetime import datetime
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="♻️ Coleta Seletiva Pro",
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

    # Limite ajustado para suportar a nova pontuação (10+ pts por acerto)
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
# DESIGN SYSTEM NEO-CARTOON / PLAYFUL UI (BLOCO 3 + BLOCO 2)
# ==============================================================================
st.html(
    """
    <!-- Fontes do EcoGuia (Fredoka para títulos/botões e Nunito para textos) -->
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@600;700&family=Nunito:wght@600;700;800;900&display=swap" rel="stylesheet" />

    <style>
      /* ==========================================================================
         DESIGN TOKENS — NEO-CARTOON / PLAYFUL UI (STREAMLIT ECOGUIA)
         ========================================================================== */
      :root {
        --ink: #1E293B;
        --border-ink: 3px solid #1E293B;
        --border-ink-thick: 4px solid #1E293B;
        --gloss-top: inset 0 4px 0 rgba(255, 255, 255, 0.42);
        --gloss-subtle: inset 0 3px 0 rgba(255, 255, 255, 0.65);

        --sky-soft: #E0F2FE;
        --sky-mid: #BAE6FD;
        --cream-soft: #FEFCE8;

        --eco-green: #22C55E;
        --eco-green-dark: #15803D;
        --eco-blue: #2563EB;
        --eco-red: #EF4444;
        --eco-yellow: #FACC15;
        --eco-brown: #92400E;
      }

      /* Fundo principal do Streamlit (Céu diurno com padrão suave de bolinhas) */
      .stApp {
        background-color: var(--sky-soft);
        background-image:
          linear-gradient(180deg, #BAE6FD 0%, #E0F2FE 35%, #FEFCE8 100%),
          radial-gradient(rgba(30, 41, 59, 0.06) 1.5px, transparent 1.5px);
        background-size: 100% 100%, 24px 24px;
        color: var(--ink);
        font-family: 'Nunito', sans-serif;
      }

      .block-container {
        padding-top: 1.4rem !important;
        padding-bottom: 2.2rem !important;
      }

      /* ==========================================================================
         1. CABEÇALHO HUD (ESTILO STICKER VERDE VIBRANTE)
         ========================================================================== */
      .hud-header {
        width: 100%;
        max-width: 680px;
        margin: 0 auto 12px auto;
        background: var(--eco-green);
        border: var(--border-ink-thick);
        border-radius: 24px;
        padding: 14px 18px;
        text-align: center;
        box-shadow: 0 7px 0 var(--ink), var(--gloss-top);
        box-sizing: border-box;
      }

      .hud-header h1 {
        font-family: 'Fredoka', sans-serif;
        font-weight: 700;
        letter-spacing: 0.4px;
        margin: 0 0 10px 0;
        font-size: clamp(18px, 3.6vw, 24px);
        color: #FFFFFF;
        text-shadow:
          -2px -2px 0 #1E293B,
           2px -2px 0 #1E293B,
          -2px  2px 0 #1E293B,
           2px  2px 0 #1E293B,
           0px  3.5px 0 #1E293B;
      }

      .hud-header p {
        display: inline-block;
        margin: 0;
        background: var(--cream-soft);
        color: var(--ink);
        border: var(--border-ink);
        border-radius: 16px;
        padding: 7px 14px;
        font-size: 13px;
        font-weight: 800;
        line-height: 1.6;
        box-shadow: 0 4px 0 var(--ink);
      }

      .kbd-tag {
        display: inline-block;
        background: var(--eco-yellow);
        border: 2px solid var(--ink);
        border-radius: 7px;
        padding: 0 6px;
        font-family: 'Fredoka', sans-serif;
        font-size: 12px;
        font-weight: 700;
        line-height: 1.35;
        color: var(--ink);
        box-shadow: 0 2px 0 var(--ink), inset 0 1.5px 0 rgba(255, 255, 255, 0.55);
        vertical-align: baseline;
      }

      /* ==========================================================================
         2. GRADE DAS 5 LIXEIRAS (PADRÃO CONAMA)
         ========================================================================== */
      .bin-legend-grid {
        width: 100%;
        max-width: 680px;
        margin: 0 auto 14px auto;
        display: grid;
        grid-template-columns: repeat(5, 1fr);
        gap: 8px;
        box-sizing: border-box;
      }

      .bin-pill {
        font-family: 'Fredoka', sans-serif;
        font-weight: 700;
        font-size: 13px;
        letter-spacing: 0.4px;
        text-align: center;
        padding: 7px 6px;
        border: var(--border-ink);
        border-radius: 999px;
        color: #FFFFFF;
        white-space: nowrap;
        text-transform: uppercase;
        box-shadow: 0 4px 0 var(--ink), var(--gloss-top);
        text-shadow:
          -1.5px -1.5px 0 #1E293B,
           1.5px -1.5px 0 #1E293B,
          -1.5px  1.5px 0 #1E293B,
           1.5px  1.5px 0 #1E293B,
           0px    2px   0 #1E293B;
        transition: transform 0.16s cubic-bezier(0.34, 1.56, 0.64, 1);
      }

      .bin-pill:hover {
        transform: translateY(-2px) scale(1.03);
      }

      .bin-1 { background: var(--eco-blue); }
      .bin-2 { background: var(--eco-red); }
      .bin-3 { background: var(--eco-green); }
      .bin-4 { background: var(--eco-yellow); }
      .bin-5 { background: var(--eco-brown); }

      @media (max-width: 520px) {
        .bin-legend-grid {
          grid-template-columns: repeat(3, 1fr);
        }
        .bin-4 {
          grid-column: span 1;
        }
        .bin-5 {
          grid-column: span 2;
        }
      }

      /* ==========================================================================
         3. PAINEL DE RANKING & CONTROLES STREAMLIT
         ========================================================================== */
      .st-key-ranking_panel {
        background: var(--cream-soft);
        border: var(--border-ink-thick);
        border-radius: 24px;
        padding: 18px;
        box-shadow: 0 8px 0 var(--ink), var(--gloss-subtle);
      }

      .st-key-ranking_panel h2,
      .st-key-ranking_panel h3,
      .st-key-ranking_panel p,
      .st-key-ranking_panel label {
        color: var(--ink) !important;
        font-family: 'Fredoka', sans-serif !important;
      }

      /* Botão de Atualizar Ranking */
      .st-key-btn_refresh_rank button {
        font-family: 'Fredoka', sans-serif !important;
        font-weight: 700 !important;
        background: var(--eco-green) !important;
        border: var(--border-ink) !important;
        color: #FFFFFF !important;
        text-shadow: 0 1.5px 0 var(--ink) !important;
        border-radius: 999px !important;
        box-shadow: 0 4px 0 var(--ink), var(--gloss-top) !important;
        transition: transform 0.15s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.1s ease !important;
      }

      .st-key-btn_refresh_rank button:hover {
        transform: translateY(-2px) scale(1.03) !important;
        filter: brightness(1.05) !important;
      }

      .st-key-btn_refresh_rank button:active {
        transform: translateY(2px) !important;
        box-shadow: 0 1px 0 var(--ink) !important;
      }

      /* Campos de Input (Apelido) e Select (Modo de Jogo) */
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

      .st-key-input_apelido input:focus {
        outline: 3px solid var(--eco-yellow) !important;
        outline-offset: 1px !important;
      }

      /* ==========================================================================
         4. LINHAS DO PÓDIO (MEDALHAS OURO, PRATA E BRONZE)
         ========================================================================== */
      .podium-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 11px 14px;
        border-radius: 16px;
        margin-bottom: 10px;
        background: #FFFFFF;
        border: var(--border-ink);
        color: var(--ink);
        font-weight: 800;
        box-shadow: 0 4px 0 var(--ink);
        transition: transform 0.16s cubic-bezier(0.34, 1.56, 0.64, 1);
      }

      .podium-row:hover {
        transform: translateX(4px) scale(1.01);
      }

      .podium-1 {
        background: linear-gradient(180deg, #FEF08A 0%, #FDE047 100%);
        border: var(--border-ink);
        box-shadow: 0 5px 0 var(--ink), var(--gloss-subtle);
      }

      .podium-2 {
        background: linear-gradient(180deg, #F1F5F9 0%, #E2E8F0 100%);
        border: var(--border-ink);
        box-shadow: 0 4px 0 var(--ink), var(--gloss-subtle);
      }

      .podium-3 {
        background: linear-gradient(180deg, #FED7AA 0%, #FDBA74 100%);
        border: var(--border-ink);
        box-shadow: 0 4px 0 var(--ink), var(--gloss-subtle);
      }

      .podium-pts {
        font-family: 'Fredoka', sans-serif;
        font-weight: 700;
        font-size: 1.05rem;
        color: #FFFFFF;
        background: var(--eco-blue);
        padding: 4px 12px;
        border-radius: 999px;
        border: 2.5px solid var(--ink);
        box-shadow: 0 3px 0 var(--ink), inset 0 2px 0 rgba(255, 255, 255, 0.35);
        text-shadow: 0 1.5px 0 var(--ink);
      }

      /* ==========================================================================
         5. ABAS (TABS) DO STREAMLIT & CARDS EDUCATIVOS (WIKI-CARD)
         ========================================================================== */
      div[data-baseweb="tab-list"] {
        gap: 8px !important;
        border-bottom: none !important;
      }

      button[data-baseweb="tab"] {
        font-family: 'Fredoka', sans-serif !important;
        font-weight: 700 !important;
        font-size: 0.98rem !important;
        background: #FFFFFF !important;
        color: var(--ink) !important;
        border: var(--border-ink) !important;
        border-radius: 999px !important;
        padding: 8px 18px !important;
        box-shadow: 0 4px 0 var(--ink) !important;
        transition: transform 0.15s ease !important;
      }

      button[data-baseweb="tab"][aria-selected="true"] {
        background: var(--eco-yellow) !important;
        color: var(--ink) !important;
        transform: translateY(-2px) !important;
        box-shadow: 0 6px 0 var(--ink), var(--gloss-subtle) !important;
      }

      .wiki-card {
        background: #FFFFFF;
        border: var(--border-ink);
        border-radius: 22px;
        padding: 18px;
        height: 100%;
        color: var(--ink);
        font-weight: 700;
        box-shadow: 0 6px 0 var(--ink), var(--gloss-subtle);
        transition: transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1);
      }

      .wiki-card:hover {
        transform: translateY(-4px);
        box-shadow: 0 9px 0 var(--ink), var(--gloss-subtle);
      }

      .wiki-card h4 {
        font-family: 'Fredoka', sans-serif;
        font-size: 1.2rem;
        color: var(--eco-green-dark);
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


# ==============================================================================
# ABAS PRINCIPAIS: JOGO + PÓDIO | ENCICLOPÉDIA "APRENDA JOGANDO"
# ==============================================================================
aba_jogar, aba_guia = st.tabs(["🎮 Jogar & Pódio Oficial", "📚 Enciclopédia: Aprenda Jogando"])

with aba_jogar:
    col_jogo, col_ranking = st.columns([1.75, 1], gap="large")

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

        # BLOCO 1: HTML DO JOGO ECOGUIA ARCADE
        html_template = """
        <!DOCTYPE html>
        <html lang="pt-BR">
        <head>
          <meta charset="utf-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
          <title>EcoGuia Arcade — Coleta Seletiva</title>

          <!-- Google Fonts: Fredoka (títulos/botões) e Nunito (textos) -->
          <link rel="preconnect" href="https://fonts.googleapis.com" />
          <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
          <link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@600;700&family=Nunito:wght@700;800;900&display=swap" rel="stylesheet" />

          <style>
            /* ==========================================================================
               DESIGN TOKENS — NEO-CARTOON / PLAYFUL UI (ECOGUIA)
               ========================================================================== */
            :root {
              --ink: #1E293B;
              --border-ink: 3px solid #1E293B;
              --border-ink-thick: 4px solid #1E293B;
              --gloss-top: inset 0 4px 0 rgba(255, 255, 255, 0.42);
              --sky-bg: #E0F2FE;
              --cream-bg: #FEFCE8;

              --eco-green: #22C55E;
              --eco-green-dark: #15803D;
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
              padding: 8px;
              background: transparent;
              display: flex;
              flex-direction: column;
              align-items: center;
              font-family: 'Nunito', sans-serif;
              color: var(--ink);
              touch-action: manipulation;
              overflow-x: hidden;
            }

            .game-wrapper {
              position: relative;
              width: 100%;
              max-width: 680px;
              display: flex;
              flex-direction: column;
              align-items: center;
              background: var(--cream-bg);
              border: var(--border-ink-thick);
              border-radius: 28px;
              padding: 12px;
              box-shadow: 0 9px 0 var(--ink), inset 0 4px 0 rgba(255, 255, 255, 0.7);
            }

            /* Moldura estilo Sticker / Cartão Cartoon para o Canvas */
            .canvas-frame {
              width: 100%;
              border: var(--border-ink-thick);
              border-radius: 22px;
              background: #7DD3FC;
              padding: 4px;
              box-shadow: 0 7px 0 var(--ink), inset 0 4px 0 rgba(255, 255, 255, 0.45);
              overflow: hidden;
            }

            canvas {
              width: 100%;
              height: auto;
              aspect-ratio: 4 / 3;
              background: #BAE6FD;
              border-radius: 16px;
              outline: none;
              touch-action: none;
              display: block;
            }

            /* Banner de Status / Pódio estilo Etiqueta Adesiva */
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
              box-shadow: 0 5px 0 var(--ink), var(--gloss-top);
              border: var(--border-ink);
              z-index: 20;
              white-space: nowrap;
            }

            /* Botões das 5 Lixeiras (CONAMA) */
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
              letter-spacing: 0.3px;
              color: #FFFFFF;
              text-shadow:
                -1.5px -1.5px 0 #1E293B,
                 1.5px -1.5px 0 #1E293B,
                -1.5px  1.5px 0 #1E293B,
                 1.5px  1.5px 0 #1E293B,
                 0px    2.5px 0 #1E293B;
              cursor: pointer;
              box-shadow: 0 5px 0 var(--ink), var(--gloss-top);
              transition: transform 0.16s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.12s ease, filter 0.15s ease;
              text-align: center;
              display: flex;
              flex-direction: column;
              align-items: center;
              gap: 2px;
            }

            .b1 { background: var(--eco-blue); }
            .b2 { background: var(--eco-red); }
            .b3 { background: var(--eco-green); }
            .b4 { background: var(--eco-yellow); }
            .b5 { background: var(--eco-brown); }

            .btn-lixeira:hover {
              transform: translateY(-2px) scale(1.03);
              filter: brightness(1.05);
            }

            .btn-lixeira:active {
              transform: translateY(3px) scale(0.97);
              box-shadow: 0 2px 0 var(--ink), inset 0 2px 0 rgba(255, 255, 255, 0.25);
            }

            .btn-lixeira.ativa {
              transform: translateY(-3px) scale(1.05);
              outline: 3.5px solid var(--eco-yellow);
              outline-offset: 2px;
              box-shadow: 0 7px 0 var(--ink), var(--gloss-top);
              filter: brightness(1.08);
            }

            /* Barra Inferior de Controle */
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
              color: var(--ink);
            }

            #status-foco {
              display: inline-flex;
              align-items: center;
              gap: 6px;
            }

            #status-foco::before {
              content: "";
              width: 9px;
              height: 9px;
              border-radius: 999px;
              background: var(--eco-green);
              border: 2px solid var(--ink);
              display: inline-block;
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
              box-shadow: 0 3px 0 var(--ink), inset 0 2px 0 rgba(255, 255, 255, 0.7);
              transition: transform 0.14s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 0.1s ease;
            }

            #btn-iniciar-top {
              background: var(--eco-green);
              color: #FFFFFF;
              text-shadow: 0 1.5px 0 var(--ink);
            }

            .btn-mini:hover {
              transform: translateY(-1.5px) scale(1.03);
            }

            .btn-mini:active {
              transform: translateY(2px);
              box-shadow: 0 1px 0 var(--ink);
            }

            /* Faixa de Conquistas / Medalhas estilo Sticker */
            @keyframes popBadge {
              0% { transform: scale(0.88); }
              60% { transform: scale(1.08); }
              100% { transform: scale(1); }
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
              padding: 5px 12px;
              border-radius: 999px;
              background: #E2E8F0;
              border: 2.5px dashed #64748B;
              color: #475569;
              transition: all 0.25s ease;
            }

            .badge-pill.unlocked {
              background: var(--eco-yellow);
              border: 2.5px solid var(--ink);
              color: var(--ink);
              font-weight: 700;
              box-shadow: 0 3px 0 var(--ink), inset 0 2px 0 rgba(255, 255, 255, 0.6);
              animation: popBadge 0.35s cubic-bezier(0.34, 1.56, 0.64, 1);
            }

            @media (max-width: 460px) {
              .btn-lixeira {
                font-size: 12px;
                padding: 9px 2px;
                border-radius: 13px;
              }
              .barra-inferior {
                justify-content: center;
              }
            }
          </style>
        </head>
        <body>
          <div class="game-wrapper">
            <div class="canvas-frame">
              <canvas id="game" width="480" height="360" tabindex="0"></canvas>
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

              // Configuração das 5 lixeiras CONAMA
              const LIXEIRAS = {
                1: { nome: 'PAPEL', cor: '#2563EB', clara: '#60A5FA', escura: '#1D4ED8' },
                2: { nome: 'PLÁSTICO', cor: '#EF4444', clara: '#F87171', escura: '#B91C1C' },
                3: { nome: 'VIDRO', cor: '#22C55E', clara: '#4ADE80', escura: '#15803D' },
                4: { nome: 'METAL', cor: '#FACC15', clara: '#FEF08A', escura: '#CA8A04' },
                5: { nome: 'ORGÂNICO', cor: '#92400E', clara: '#B45309', escura: '#451A03' }
              };

              // Catálogo de resíduos educativos
              const CATALOGO_RESIDUOS = [
                { tipo: 1, nome: 'Jornal', forma: 'jornal' },
                { tipo: 1, nome: 'Caixa Papelão', forma: 'caixa' },
                { tipo: 2, nome: 'Garrafa PET', forma: 'pet' },
                { tipo: 2, nome: 'Copo Plástico', forma: 'copo' },
                { tipo: 3, nome: 'Pote de Vidro', forma: 'pote' },
                { tipo: 3, nome: 'Garrafa Vidro', forma: 'garrafa_vidro' },
                { tipo: 4, nome: 'Latinha', forma: 'lata' },
                { tipo: 4, nome: 'Lata de Aço', forma: 'conserva' },
                { tipo: 5, nome: 'Casca Banana', forma: 'banana' },
                { tipo: 5, nome: 'Resto Maçã', forma: 'maca' }
              ];

              // Medalhas desbloqueáveis
              const BADGES_DEF = [
                { id: 'primeiro', label: '🌱 1ª Coleta', req: (s) => s.acertos >= 1 },
                { id: 'combo5', label: '⚡ Combo 5x', req: (s) => s.maxCombo >= 5 },
                { id: 'eco100', label: '🏆 100 Pontos', req: (s) => s.pontos >= 100 },
                { id: 'mestre250', label: '🌍 Guardião 250+', req: (s) => s.pontos >= 250 }
              ];

              const unlockedBadges = new Set();

              // Envio seguro de placar para o backend Python (Streamlit)
              function enviarPlacarSeguroParaPython(ptsFinal) {
                const pts = Math.max(0, Math.round(ptsFinal));
                if (pts <= 0) return;
                const faseAlcancada = Math.max(1, Math.min(5, Math.floor(pts / 60) + 1));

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

              // Áudio sintetizado leve (Web Audio API)
              let audioCtx = null;
              let muted = false;

              function playTone(freq, type = 'sine', duration = 0.12, gainVal = 0.12) {
                if (muted) return;
                try {
                  if (!audioCtx) {
                    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
                  }
                  if (audioCtx.state === 'suspended') audioCtx.resume();
                  const osc = audioCtx.createOscillator();
                  const gain = audioCtx.createGain();
                  osc.type = type;
                  osc.frequency.setValueAtTime(freq, audioCtx.currentTime);
                  gain.gain.setValueAtTime(gainVal, audioCtx.currentTime);
                  gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + duration);
                  osc.connect(gain);
                  gain.connect(audioCtx.destination);
                  osc.start();
                  osc.stop(audioCtx.currentTime + duration);
                } catch (_) {}
              }

              function somAcerto(combo) {
                const base = Math.min(880, 440 + combo * 35);
                playTone(base, 'triangle', 0.11, 0.14);
                setTimeout(() => playTone(base * 1.25, 'triangle', 0.14, 0.12), 55);
              }

              function somErro() {
                playTone(190, 'sawtooth', 0.18, 0.13);
                setTimeout(() => playTone(140, 'sawtooth', 0.22, 0.13), 80);
              }

              function somTroca() {
                playTone(520, 'sine', 0.06, 0.08);
              }

              // Estado do Jogo
              const state = {
                rodando: false,
                pausado: false,
                gameOver: false,
                tipoAtivo: 1,
                playerX: 240,
                targetX: 240,
                pontos: 0,
                recorde: Number(localStorage.getItem('ecoguia_arcade_best') || 0),
                vidas: 3,
                combo: 0,
                maxCombo: 0,
                acertos: 0,
                itens: [],
                particulas: [],
                popups: [],
                spawnTimer: 0,
                nuvemOffset: 0,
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
                    addPopup(state.playerX, 235, `Medalha: ${b.label}!`, '#FACC15');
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
                  somTroca();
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
                state.pontos = 0;
                state.vidas = 3;
                state.combo = 0;
                state.maxCombo = 0;
                state.acertos = 0;
                state.itens = [];
                state.particulas = [];
                state.popups = [];
                state.spawnTimer = 0.4;
                btnIniciar.textContent = '↻ Reiniciar';
                btnPausar.textContent = '⏸ Pausar';
                statusFoco.textContent = 'Teclas 1-5 mudam a cor • ← → ou toque movem';
                canvas.focus();
                spawnItem();
              }

              function alternarPausa() {
                if (!state.rodando || state.gameOver) return;
                state.pausado = !state.pausado;
                btnPausar.textContent = state.pausado ? '▶ Retomar' : '⏸ Pausar';
                statusFoco.textContent = state.pausado ? 'Jogo pausado' : 'Em andamento • Separe os resíduos!';
              }

              function spawnItem() {
                const modelo = CATALOGO_RESIDUOS[Math.floor(Math.random() * CATALOGO_RESIDUOS.length)];
                const nivel = Math.min(2.4, 1 + state.pontos / 180);
                state.itens.push({
                  ...modelo,
                  x: 56 + Math.random() * (canvas.width - 112),
                  y: -26,
                  vy: (82 + Math.random() * 28) * nivel,
                  rot: (Math.random() - 0.5) * 0.4,
                  vrot: (Math.random() - 0.5) * 1.8
                });
              }

              function addPopup(x, y, texto, cor = '#FFFFFF') {
                state.popups.push({ x, y, texto, cor, vida: 1.0 });
              }

              function addBurst(x, y, cor) {
                for (let i = 0; i < 12; i++) {
                  const ang = (Math.PI * 2 * i) / 12 + Math.random() * 0.3;
                  const vel = 45 + Math.random() * 85;
                  state.particulas.push({
                    x,
                    y,
                    vx: Math.cos(ang) * vel,
                    vy: Math.sin(ang) * vel - 30,
                    r: 4 + Math.random() * 3,
                    cor,
                    vida: 0.65
                  });
                }
              }

              // ========================================================================
              // DESENHO NEO-CARTOON NO CANVAS
              // ========================================================================
              function roundRectPath(x, y, w, h, r) {
                ctx.beginPath();
                ctx.roundRect(x, y, w, h, r);
              }

              function desenharCenario(dt) {
                const grad = ctx.createLinearGradient(0, 0, 0, canvas.height);
                grad.addColorStop(0, '#7DD3FC');
                grad.addColorStop(0.65, '#BAE6FD');
                grad.addColorStop(1, '#E0F2FE');
                ctx.fillStyle = grad;
                ctx.fillRect(0, 0, canvas.width, canvas.height);

                ctx.save();
                ctx.fillStyle = '#FACC15';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3;
                ctx.beginPath();
                ctx.arc(425, 52, 24, 0, Math.PI * 2);
                ctx.fill();
                ctx.stroke();
                ctx.restore();

                state.nuvemOffset = (state.nuvemOffset + dt * 12) % (canvas.width + 160);
                desenharNuvem(state.nuvemOffset - 80, 62, 0.85);
                desenharNuvem(((state.nuvemOffset + 240) % (canvas.width + 160)) - 80, 92, 0.65);

                ctx.save();
                ctx.fillStyle = '#4ADE80';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3.5;
                ctx.beginPath();
                ctx.moveTo(-10, 310);
                ctx.bezierCurveTo(130, 275, 250, 325, 490, 290);
                ctx.lineTo(490, 370);
                ctx.lineTo(-10, 370);
                ctx.closePath();
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = '#22C55E';
                ctx.beginPath();
                ctx.moveTo(-10, 326);
                ctx.bezierCurveTo(160, 314, 320, 336, 490, 322);
                ctx.lineTo(490, 370);
                ctx.lineTo(-10, 370);
                ctx.closePath();
                ctx.fill();
                ctx.stroke();
                ctx.restore();
              }

              function desenharNuvem(x, y, scale) {
                ctx.save();
                ctx.translate(x, y);
                ctx.scale(scale, scale);
                ctx.fillStyle = 'rgba(255, 255, 255, 0.9)';
                ctx.beginPath();
                ctx.arc(0, 0, 18, 0, Math.PI * 2);
                ctx.arc(18, -6, 22, 0, Math.PI * 2);
                ctx.arc(38, 0, 17, 0, Math.PI * 2);
                ctx.fill();
                ctx.restore();
              }

              function desenharLixeiraPlayer() {
                const info = LIXEIRAS[state.tipoAtivo];
                const x = state.playerX;
                const y = 286;
                const bounceScaleY = 1 + state.binBounce * 0.14;
                const bounceScaleX = 1 - state.binBounce * 0.08;

                ctx.save();
                ctx.translate(x, y + 36);
                ctx.scale(bounceScaleX, bounceScaleY);
                ctx.translate(0, -36);

                ctx.fillStyle = 'rgba(21, 128, 61, 0.45)';
                ctx.beginPath();
                ctx.ellipse(0, 44, 34, 7, 0, 0, Math.PI * 2);
                ctx.fill();

                ctx.fillStyle = info.cor;
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3.5;
                roundRectPath(-26, -12, 52, 54, 10);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = 'rgba(255,255,255,0.28)';
                roundRectPath(-20, -4, 8, 38, 4);
                ctx.fill();

                ctx.fillStyle = info.clara;
                roundRectPath(-31, -22, 62, 13, 6);
                ctx.fill();
                ctx.stroke();

                roundRectPath(-10, -28, 20, 7, 4);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = INK;
                ctx.beginPath();
                ctx.arc(-9, 10, 3.3, 0, Math.PI * 2);
                ctx.arc(9, 10, 3.3, 0, Math.PI * 2);
                ctx.fill();

                ctx.fillStyle = '#FFFFFF';
                ctx.beginPath();
                ctx.arc(-10, 9, 1.2, 0, Math.PI * 2);
                ctx.arc(8, 9, 1.2, 0, Math.PI * 2);
                ctx.fill();

                ctx.strokeStyle = INK;
                ctx.lineWidth = 2.5;
                ctx.lineCap = 'round';
                ctx.beginPath();
                ctx.arc(0, 14, 6, 0.15 * Math.PI, 0.85 * Math.PI);
                ctx.stroke();

                ctx.fillStyle = '#FFFFFF';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 2.5;
                roundRectPath(-29, 25, 58, 15, 7);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = INK;
                ctx.font = '800 9px Nunito, sans-serif';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(info.nome, 0, 33);

                ctx.restore();
              }

              function desenharItem(item) {
                const info = LIXEIRAS[item.tipo];
                ctx.save();
                ctx.translate(item.x, item.y);
                ctx.rotate(item.rot);

                ctx.fillStyle = '#FFFFFF';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3;
                ctx.beginPath();
                ctx.arc(0, 0, 22, 0, Math.PI * 2);
                ctx.fill();
                ctx.stroke();

                ctx.strokeStyle = info.cor;
                ctx.lineWidth = 3;
                ctx.beginPath();
                ctx.arc(0, 0, 18, 0, Math.PI * 2);
                ctx.stroke();

                ctx.strokeStyle = INK;
                ctx.lineWidth = 2.2;
                if (item.tipo === 1) {
                  ctx.fillStyle = '#93C5FD';
                  roundRectPath(-9, -10, 18, 20, 3);
                  ctx.fill();
                  ctx.stroke();
                  ctx.beginPath();
                  ctx.moveTo(-5, -4); ctx.lineTo(5, -4);
                  ctx.moveTo(-5, 1); ctx.lineTo(5, 1);
                  ctx.moveTo(-5, 6); ctx.lineTo(2, 6);
                  ctx.stroke();
                } else if (item.tipo === 2) {
                  ctx.fillStyle = '#FCA5A5';
                  roundRectPath(-7, -6, 14, 17, 4);
                  ctx.fill();
                  ctx.stroke();
                  ctx.fillStyle = '#EF4444';
                  roundRectPath(-4, -11, 8, 5, 2);
                  ctx.fill();
                  ctx.stroke();
                } else if (item.tipo === 3) {
                  ctx.fillStyle = '#86EFAC';
                  roundRectPath(-8, -7, 16, 18, 5);
                  ctx.fill();
                  ctx.stroke();
                  ctx.fillStyle = '#15803D';
                  roundRectPath(-6, -11, 12, 4, 2);
                  ctx.fill();
                  ctx.stroke();
                } else if (item.tipo === 4) {
                  ctx.fillStyle = '#FACC15';
                  roundRectPath(-7, -10, 14, 20, 4);
                  ctx.fill();
                  ctx.stroke();
                } else {
                  ctx.fillStyle = '#D97706';
                  ctx.beginPath();
                  ctx.arc(0, 2, 9, 0, Math.PI * 2);
                  ctx.fill();
                  ctx.stroke();
                  ctx.fillStyle = '#22C55E';
                  ctx.beginPath();
                  ctx.ellipse(4, -9, 5, 3, -0.4, 0, Math.PI * 2);
                  ctx.fill();
                  ctx.stroke();
                }

                ctx.restore();

                ctx.save();
                ctx.font = '800 10px Nunito, sans-serif';
                const w = ctx.measureText(item.nome).width + 12;
                ctx.fillStyle = '#FFFFFF';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 2;
                roundRectPath(item.x - w / 2, item.y + 23, w, 15, 7);
                ctx.fill();
                ctx.stroke();
                ctx.fillStyle = INK;
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(item.nome, item.x, item.y + 31);
                ctx.restore();
              }

              function desenharHUD() {
                ctx.save();
                ctx.fillStyle = '#FFFFFF';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3;
                roundRectPath(12, 12, 132, 34, 17);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = INK;
                ctx.font = '700 15px Fredoka, sans-serif';
                ctx.textAlign = 'left';
                ctx.textBaseline = 'middle';
                ctx.fillText(`⭐ ${state.pontos} pts`, 24, 29);

                roundRectPath(154, 12, 146, 34, 17);
                ctx.fill();
                ctx.stroke();

                const coracoes = '❤️'.repeat(Math.max(0, state.vidas)) + '🤍'.repeat(Math.max(0, 3 - state.vidas));
                ctx.font = '700 13px Nunito, sans-serif';
                ctx.textAlign = 'center';
                ctx.fillText(state.combo >= 2 ? `${coracoes}  🔥${state.combo}x` : coracoes, 227, 29);
                ctx.restore();
              }

              function desenharOverlayInicialOuFim() {
                ctx.save();
                ctx.fillStyle = 'rgba(30, 41, 59, 0.45)';
                ctx.fillRect(0, 0, canvas.width, canvas.height);

                ctx.fillStyle = '#FEFCE8';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 4;
                roundRectPath(54, 62, 372, 234, 24);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = state.gameOver ? '#EF4444' : '#22C55E';
                roundRectPath(78, 78, 324, 44, 14);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = '#FFFFFF';
                ctx.font = '700 22px Fredoka, sans-serif';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 4;
                const titulo = state.gameOver ? 'FIM DE JOGO!' : 'ECOGUIA ARCADE';
                ctx.strokeText(titulo, 240, 100);
                ctx.fillText(titulo, 240, 100);

                ctx.fillStyle = INK;
                ctx.font = '800 14px Nunito, sans-serif';
                if (state.gameOver) {
                  ctx.fillText(`Pontuação Final: ${state.pontos} pts  •  Recorde: ${state.recorde} pts`, 240, 148);
                  ctx.fillText(`Combo Máximo: ${state.maxCombo}x  •  Itens Reciclados: ${state.acertos}`, 240, 172);
                } else {
                  ctx.fillText('Combine a cor da lixeira (teclas 1 a 5)', 240, 146);
                  ctx.fillText('com cada resíduo antes que caia no chão!', 240, 168);
                  ctx.fillStyle = '#15803D';
                  ctx.fillText('1·Azul  2·Vermelho  3·Verde  4·Amarelo  5·Marrom', 240, 192);
                }

                ctx.fillStyle = '#FACC15';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3.5;
                roundRectPath(145, 218, 190, 50, 25);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = INK;
                ctx.font = '700 20px Fredoka, sans-serif';
                ctx.fillText(state.gameOver ? '↻ JOGAR NOVAMENTE' : '▶ COMEÇAR A JOGAR', 240, 244);
                ctx.restore();
              }

              // ========================================================================
              // LOOP DE ATUALIZAÇÃO E RENDERIZAÇÃO
              // ========================================================================
              let lastTime = performance.now();

              function update(dt) {
                if (state.binBounce > 0) {
                  state.binBounce = Math.max(0, state.binBounce - dt * 5);
                }
                if (state.shakeTimer > 0) {
                  state.shakeTimer = Math.max(0, state.shakeTimer - dt);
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

                state.spawnTimer -= dt;
                if (state.spawnTimer <= 0) {
                  spawnItem();
                  state.spawnTimer = Math.max(0.75, 1.85 - state.pontos / 240);
                }

                for (let i = state.itens.length - 1; i >= 0; i--) {
                  const item = state.itens[i];
                  item.y += item.vy * dt;
                  item.rot += item.vrot * dt;

                  const distX = Math.abs(item.x - state.playerX);
                  if (item.y >= 262 && item.y <= 305 && distX < 38) {
                    if (item.tipo === state.tipoAtivo) {
                      state.combo += 1;
                      state.maxCombo = Math.max(state.maxCombo, state.combo);
                      state.acertos += 1;
                      const ganho = 10 + Math.min(20, (state.combo - 1) * 2);
                      state.pontos += ganho;
                      if (state.pontos > state.recorde) {
                        state.recorde = state.pontos;
                        localStorage.setItem('ecoguia_arcade_best', String(state.recorde));
                      }
                      state.binBounce = 1;
                      somAcerto(state.combo);
                      addBurst(item.x, 268, LIXEIRAS[item.tipo].cor);
                      addPopup(item.x, 245, `+${ganho}`, '#15803D');
                      checkBadges();
                    } else {
                      state.combo = 0;
                      state.vidas -= 1;
                      state.shakeTimer = 0.25;
                      somErro();
                      addBurst(item.x, 268, '#EF4444');
                      addPopup(item.x, 245, `Era ${LIXEIRAS[item.tipo].nome}!`, '#B91C1C');
                    }
                    state.itens.splice(i, 1);
                    continue;
                  }

                  if (item.y > 335) {
                    state.combo = 0;
                    state.vidas -= 1;
                    state.shakeTimer = 0.25;
                    somErro();
                    addPopup(item.x, 310, 'Caiu no chão!', '#B91C1C');
                    state.itens.splice(i, 1);
                  }
                }

                if (state.vidas <= 0) {
                  state.gameOver = true;
                  state.rodando = false;
                  statusFoco.textContent = `Fim de jogo! Pontuação: ${state.pontos} pts`;
                  enviarPlacarSeguroParaPython(state.pontos);
                }
              }

              function render() {
                ctx.save();
                if (state.shakeTimer > 0) {
                  const dx = (Math.random() - 0.5) * 8;
                  const dy = (Math.random() - 0.5) * 8;
                  ctx.translate(dx, dy);
                }

                desenharCenario(0.016);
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
                  ctx.font = '700 15px Fredoka, sans-serif';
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
                  roundRectPath(130, 145, 220, 64, 20);
                  ctx.fill();
                  ctx.stroke();
                  ctx.fillStyle = INK;
                  ctx.font = '700 24px Fredoka, sans-serif';
                  ctx.textAlign = 'center';
                  ctx.textBaseline = 'middle';
                  ctx.fillText('⏸ JOGO PAUSADO', 240, 177);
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

              // ========================================================================
              // CONTROLES DE TECLADO, MOUSE E TOQUE
              // ========================================================================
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
                state.targetX = Math.max(42, Math.min(canvas.width - 42, relX));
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
                  state.targetX = Math.max(42, state.targetX - 38);
                } else if (e.key === 'ArrowRight' || e.key === 'd' || e.key === 'D') {
                  state.targetX = Math.min(canvas.width - 42, state.targetX + 38);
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

        html_final = html_template.replace(
            "__NOME_JOGADOR__", json.dumps(nome_seguro)
        ).replace(
            "__MODO_JOGO__", json.dumps(modo_codigo)
        )

        components.html(html_final, height=660, scrolling=False)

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
