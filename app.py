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
# DESIGN SYSTEM NEO-CARTOON / PLAYFUL UI (ALINHADO E COM CORES CORRIGIDAS)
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
        --sky-mid: #BAE6FD;
        --cream-soft: #FEFCE8;

        --eco-green: #22C55E;
        --eco-green-dark: #15803D;
        --eco-blue: #2563EB;
        --eco-red: #EF4444;
        --eco-yellow: #FACC15;
        --eco-brown: #92400E;
      }

      /* Oculta a barra superior preta padrão do Streamlit para não cortar o topo */
      header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0px !important;
      }
      #MainMenu, footer {
        visibility: hidden;
      }

      /* Fundo principal */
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

      /* Força textos e labels do Streamlit a ficarem escuros sobre o fundo claro */
      .stApp label, .stApp p, .stApp span, .stMarkdown {
        color: var(--ink) !important;
      }

      /* Cabeçalho HUD alinhado com a largura total do container */
      .hud-header {
        width: 100%;
        margin: 0 auto 14px auto;
        background: var(--eco-green);
        border: var(--border-ink-thick);
        border-radius: 24px;
        padding: 16px 24px;
        text-align: center;
        box-shadow: 0 7px 0 var(--ink), var(--gloss-top);
        box-sizing: border-box;
      }

      .hud-header h1 {
        font-family: 'Fredoka', sans-serif;
        font-weight: 700;
        letter-spacing: 0.5px;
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
        box-shadow: 0 2px 0 var(--ink), inset 0 1.5px 0 rgba(255, 255, 255, 0.55);
      }

      /* Grade das 5 Lixeiras alinhada com a largura total */
      .bin-legend-grid {
        width: 100%;
        margin: 0 auto 18px auto;
        display: grid;
        grid-template-columns: repeat(5, 1fr);
        gap: 10px;
        box-sizing: border-box;
      }

      .bin-pill {
        font-family: 'Fredoka', sans-serif;
        font-weight: 700;
        font-size: 0.9rem;
        letter-spacing: 0.4px;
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

      /* Painel de Ranking */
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

      /* Alertas internos do Streamlit (info/warning/success) no estilo Cartoon */
      div[data-testid="stAlert"] {
        background-color: #FFFFFF !important;
        border: var(--border-ink) !important;
        border-radius: 14px !important;
        box-shadow: 0 4px 0 var(--ink) !important;
        color: var(--ink) !important;
      }

      /* Botão Atualizar */
      .st-key-btn_refresh_rank button {
        font-family: 'Fredoka', sans-serif !important;
        font-weight: 700 !important;
        background: var(--eco-green) !important;
        border: var(--border-ink) !important;
        color: #FFFFFF !important;
        border-radius: 999px !important;
        box-shadow: 0 4px 0 var(--ink), var(--gloss-top) !important;
      }
      .st-key-btn_refresh_rank button p {
        color: #FFFFFF !important;
        text-shadow: 0 1.5px 0 var(--ink) !important;
      }

      /* Inputs */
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
      .st-key-select_modo span {
        color: var(--ink) !important;
      }

      /* Linhas do Pódio */
      .podium-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 11px 14px;
        border-radius: 16px;
        margin-bottom: 10px;
        background: #FFFFFF;
        border: var(--border-ink);
        color: var(--ink) !important;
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
        box-shadow: 0 3px 0 var(--ink), inset 0 2px 0 rgba(255, 255, 255, 0.35);
        text-shadow: 0 1.5px 0 var(--ink);
      }

      /* Abas */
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
        color: var(--ink) !important;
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

      /* Cards da Enciclopédia */
      .wiki-card {
        background: #FFFFFF;
        border: var(--border-ink);
        border-radius: 22px;
        padding: 18px;
        height: 100%;
        color: var(--ink) !important;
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


# ==============================================================================
# CARREGAMENTO DAS IMAGENS E SONS DA PASTA "dependencias" EM BASE64
# ==============================================================================
arquivos_em_falta = []


def asset_to_data_uri(nome_arquivo):
    caminho = os.path.join(PASTA_ASSETS, nome_arquivo)
    if not os.path.exists(caminho):
        arquivos_em_falta.append(nome_arquivo)
        return ""
    mime, _ = mimetypes.guess_type(caminho)
    if nome_arquivo.lower().endswith(".svg"):
        mime = "image/svg+xml"
    elif nome_arquivo.lower().endswith(".png"):
        mime = "image/png"
    elif nome_arquivo.lower().endswith(".wav"):
        mime = "audio/wav"
    elif not mime:
        mime = "application/octet-stream"

    with open(caminho, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime};base64,{b64}"


cenario_jogo_nome = (
    "693507866d39d7257377845b34fa7426.png"
    if os.path.exists(os.path.join(PASTA_ASSETS, "693507866d39d7257377845b34fa7426.png"))
    else "693507866d39d7257377845b34fa7426.jpg"
)

assets_uri = {
    "bg_instrucoes": asset_to_data_uri("49c8433626dd2759e7cea2697335b886.svg"),
    "bg_jogo": asset_to_data_uri(cenario_jogo_nome),
    "bg_fim": asset_to_data_uri("1c3010490bfc4f7d96f7f1756c21f9de.svg"),
    "bg_vitoria": asset_to_data_uri("7e15832ed1b37bd73d3418030b27bc8e.svg"),
    "botao_iniciar": asset_to_data_uri("83289741ad14f2292187479156d68b15.svg"),
    "lixeira": [
        asset_to_data_uri("e0abe584a75ba6c8c5dbff995d9be90a.svg"),  # 1 Papel
        asset_to_data_uri("4bfcb0e25246a5ac747ae14778b9e751.svg"),  # 2 Plástico
        asset_to_data_uri("d610b30c19b7e082ed98d0597592531b.svg"),  # 3 Vidro
        asset_to_data_uri("d388958fbb03f3ac73d464126f2b11f8.svg"),  # 4 Metal
        asset_to_data_uri("506b5e3fb9f22601584dd04468c217c7.svg"),  # 5 Orgânico
    ],
    "lixo": [
        asset_to_data_uri("750b6d248d55e43f035febc2ee61b693.svg"),  # 0 Papel
        asset_to_data_uri("b2946c689f98c56cc2ada16de60018b6.svg"),  # 1 Papel
        asset_to_data_uri("b5ac32ca01d749ce3b57e19b1ebcf8b0.svg"),  # 2 Plástico
        asset_to_data_uri("9e6a1febff68f2f7427c406b27a378c8.svg"),  # 3 Plástico
        asset_to_data_uri("d08c060f34f414e5d4274a1fe74c57c3.svg"),  # 4 Vidro
        asset_to_data_uri("a380e70730f191243ddb989d1be972ea.svg"),  # 5 Vidro
        asset_to_data_uri("c4f8588495bad0fb9cf808597db39fc3.svg"),  # 6 Metal
        asset_to_data_uri("e78af7aec183657375aff54ad57fefa9.svg"),  # 7 Metal
        asset_to_data_uri("80a6400b5fd9929c929a52b0aba67957.svg"),  # 8 Orgânico
        asset_to_data_uri("b8b976c0e35ef9fe7d816751c09aabc5.svg"),  # 9 Orgânico
    ],
    "extras": {
        "coringa": asset_to_data_uri("coringa.png"),
        "vida": asset_to_data_uri("kit_restauracao.png"),
        "ima": asset_to_data_uri("ima_seletivo.png"),
        "escudo": asset_to_data_uri("escudo_ambiental.png"),
        "freeze": asset_to_data_uri("eco_freeze.png"),
        "pizza": asset_to_data_uri("caixa_pizza_realista.png"),
        "saco": asset_to_data_uri("saco_reciclagem.png"),
    },
    "som_acerto": asset_to_data_uri("cfc50a412483f6aadb83adeff596052e.wav"),
    "som_erro": asset_to_data_uri("768bd6a764ab62a6a6764e4147c3e615.wav"),
    "som_fim": asset_to_data_uri("e3635ab50a93193e53cd16f047446add.wav"),
    "som_vitoria": asset_to_data_uri("b8251bb11c300af3582aba1239082d41.wav"),
}

if not os.path.isdir(PASTA_ASSETS):
    st.error(f"Pasta 'dependencias' não encontrada em: {PASTA_ASSETS}")
elif arquivos_em_falta:
    st.warning(f"Arquivos ausentes ({len(arquivos_em_falta)}): " + ", ".join(arquivos_em_falta))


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

        # HTML DO JOGO COM A MOLDURA NEO-CARTOON + IMAGENS E SONS DE "dependencias"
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
              max-width: 100%;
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
              box-shadow: 0 6px 0 var(--ink), inset 0 4px 0 rgba(255, 255, 255, 0.45);
              overflow: hidden;
            }

            canvas {
              width: 100%;
              height: auto;
              aspect-ratio: 4 / 3;
              background: #1b2a1e;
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
              box-shadow: 0 5px 0 var(--ink), var(--gloss-top);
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
              box-shadow: 0 2px 0 var(--ink);
            }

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
              transition: transform 0.14s cubic-bezier(0.34, 1.56, 0.64, 1);
            }

            #btn-iniciar-top {
              background: var(--eco-green);
              color: #FFFFFF;
              text-shadow: 0 1.5px 0 var(--ink);
            }

            .btn-mini:active {
              transform: translateY(2px);
              box-shadow: 0 1px 0 var(--ink);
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

              // Carregamento das imagens e sons originais da pasta "dependencias"
              function loadImg(src) {
                const img = new Image();
                if (src) img.src = src;
                return img;
              }
              function loadAudio(src) {
                return src ? new Audio(src) : null;
              }

              const imgs = {
                bg: {
                  instrucoes: loadImg(URIS.bg_instrucoes),
                  jogo: loadImg(URIS.bg_jogo),
                  fim: loadImg(URIS.bg_fim),
                  vitoria: loadImg(URIS.bg_vitoria),
                },
                botao: loadImg(URIS.botao_iniciar),
                lixeira: (URIS.lixeira || []).map(loadImg),
                lixo: (URIS.lixo || []).map(loadImg),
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

              // Configuração das 5 lixeiras CONAMA
              const LIXEIRAS = {
                1: { nome: 'PAPEL', cor: '#2563EB', idx: 0 },
                2: { nome: 'PLÁSTICO', cor: '#EF4444', idx: 1 },
                3: { nome: 'VIDRO', cor: '#22C55E', idx: 2 },
                4: { nome: 'METAL', cor: '#FACC15', idx: 3 },
                5: { nome: 'ORGÂNICO', cor: '#92400E', idx: 4 }
              };

              // Catálogo usando os sprites reais da pasta "dependencias"
              const CATALOGO_RESIDUOS = [
                { tipo: 1, nome: 'Papel', sprite: imgs.lixo[0] },
                { tipo: 1, nome: 'Papelão', sprite: imgs.lixo[1] },
                { tipo: 2, nome: 'Plástico', sprite: imgs.lixo[2] },
                { tipo: 2, nome: 'Embalagem', sprite: imgs.lixo[3] },
                { tipo: 3, nome: 'Vidro', sprite: imgs.lixo[4] },
                { tipo: 3, nome: 'Garrafa Vidro', sprite: imgs.lixo[5] },
                { tipo: 4, nome: 'Metal', sprite: imgs.lixo[6] },
                { tipo: 4, nome: 'Latinha', sprite: imgs.lixo[7] },
                { tipo: 5, nome: 'Orgânico', sprite: imgs.lixo[8] },
                { tipo: 5, nome: 'Resto Alimento', sprite: imgs.lixo[9] },
                { tipo: 5, nome: 'Pizza Suja', sprite: imgs.extras.pizza },
                { tipo: 0, nome: 'Coringa ♻️', sprite: imgs.extras.coringa, especial: 'coringa' },
                { tipo: 0, nome: 'Vida +1 ❤️', sprite: imgs.extras.vida, especial: 'vida' }
              ];

              const BADGES_DEF = [
                { id: 'primeiro', label: '🌱 1ª Coleta', req: (s) => s.acertos >= 1 },
                { id: 'combo5', label: '⚡ Combo 5x', req: (s) => s.maxCombo >= 5 },
                { id: 'eco100', label: '🏆 100 Pontos', req: (s) => s.pontos >= 100 },
                { id: 'mestre250', label: '🌍 Guardião 250+', req: (s) => s.pontos >= 250 }
              ];

              const unlockedBadges = new Set();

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

              const state = {
                rodando: false,
                pausado: false,
                gameOver: false,
                vitoria: false,
                tipoAtivo: 1,
                playerX: 240,
                targetX: 240,
                pontos: 0,
                recorde: Number(localStorage.getItem('ecoguia_arcade_best') || 0),
                vidas: 3,
                combo: 0,
                maxCombo: 0,
                acertos: 0,
                tempoRestante: 60,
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
                    addPopup(state.playerX, 230, `Medalha: ${b.label}!`, '#FACC15');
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
                state.itens = [];
                state.particulas = [];
                state.popups = [];
                state.spawnTimer = 0.4;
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
                  rot: (Math.random() - 0.5) * 0.35,
                  vrot: (Math.random() - 0.5) * 1.4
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
                const bg = imgs.bg.jogo;
                if (bg && bg.complete && bg.naturalWidth > 0) {
                  ctx.drawImage(bg, 0, 0, canvas.width, canvas.height);
                } else {
                  ctx.fillStyle = '#BAE6FD';
                  ctx.fillRect(0, 0, canvas.width, canvas.height);
                }
              }

              function desenharLixeiraPlayer() {
                const info = LIXEIRAS[state.tipoAtivo];
                const sprite = imgs.lixeira[info.idx];
                const x = state.playerX;
                const y = 292;
                const bounceScaleY = 1 + state.binBounce * 0.14;
                const bounceScaleX = 1 - state.binBounce * 0.08;

                ctx.save();
                ctx.translate(x, y + 36);
                ctx.scale(bounceScaleX, bounceScaleY);
                ctx.translate(0, -36);

                // Sombra no chão
                ctx.fillStyle = 'rgba(0, 0, 0, 0.28)';
                ctx.beginPath();
                ctx.ellipse(0, 44, 34, 7, 0, 0, Math.PI * 2);
                ctx.fill();

                // Desenha o SVG da lixeira da pasta dependencias
                if (sprite && sprite.complete && sprite.naturalWidth > 0) {
                  ctx.drawImage(sprite, -34, -36, 68, 82);
                } else {
                  ctx.fillStyle = info.cor;
                  ctx.strokeStyle = INK;
                  ctx.lineWidth = 3.5;
                  roundRectPath(-26, -12, 52, 54, 10);
                  ctx.fill();
                  ctx.stroke();
                }

                // Etiqueta de identificação abaixo da lixeira
                ctx.fillStyle = '#FFFFFF';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 2.5;
                roundRectPath(-30, 34, 60, 16, 8);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = INK;
                ctx.font = '800 9.5px Nunito, sans-serif';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(info.nome, 0, 42);

                ctx.restore();
              }

              function desenharItem(item) {
                const info = LIXEIRAS[item.tipo] || { cor: '#FACC15' };
                ctx.save();
                ctx.translate(item.x, item.y);
                ctx.rotate(item.rot);

                // Sticker circular branco de destaque para contraste no cenário
                ctx.fillStyle = 'rgba(255, 255, 255, 0.92)';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 3;
                ctx.beginPath();
                ctx.arc(0, 0, 24, 0, Math.PI * 2);
                ctx.fill();
                ctx.stroke();

                ctx.strokeStyle = info.cor;
                ctx.lineWidth = 2.5;
                ctx.beginPath();
                ctx.arc(0, 0, 20, 0, Math.PI * 2);
                ctx.stroke();

                // Desenha o sprite SVG/PNG do resíduo
                if (item.sprite && item.sprite.complete && item.sprite.naturalWidth > 0) {
                  ctx.drawImage(item.sprite, -18, -18, 36, 36);
                }

                ctx.restore();

                // Tag com o nome do item
                ctx.save();
                ctx.font = '800 10px Nunito, sans-serif';
                const w = ctx.measureText(item.nome).width + 12;
                ctx.fillStyle = '#FFFFFF';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 2;
                roundRectPath(item.x - w / 2, item.y + 25, w, 15, 7);
                ctx.fill();
                ctx.stroke();
                ctx.fillStyle = INK;
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(item.nome, item.x, item.y + 33);
                ctx.restore();
              }

              function desenharHUD() {
                ctx.save();
                // Pílula de Pontos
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

                // Pílula de Vidas / Tempo e Combo
                roundRectPath(154, 12, 156, 34, 17);
                ctx.fill();
                ctx.stroke();

                const coracoes = '❤️'.repeat(Math.max(0, state.vidas)) + '🤍'.repeat(Math.max(0, 3 - state.vidas));
                ctx.font = '700 13px Nunito, sans-serif';
                ctx.textAlign = 'center';
                if (MODO_JOGO === 'tempo') {
                  ctx.fillText(`⏱️ ${Math.ceil(state.tempoRestante)}s  🔥${state.combo}x`, 232, 29);
                } else {
                  ctx.fillText(state.combo >= 2 ? `${coracoes}  🔥${state.combo}x` : coracoes, 232, 29);
                }
                ctx.restore();
              }

              function desenharOverlayInicialOuFim() {
                ctx.save();
                // Tenta usar as telas de fundo originais (instruções / fim / vitória)
                const telaImg = state.gameOver
                  ? (state.vitoria ? imgs.bg.vitoria : imgs.bg.fim)
                  : imgs.bg.instrucoes;

                if (telaImg && telaImg.complete && telaImg.naturalWidth > 0) {
                  ctx.drawImage(telaImg, 0, 0, canvas.width, canvas.height);
                }

                ctx.fillStyle = 'rgba(30, 41, 59, 0.42)';
                ctx.fillRect(0, 0, canvas.width, canvas.height);

                // Cartão Central Estilo Sticker EcoGuia
                ctx.fillStyle = '#FEFCE8';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 4;
                roundRectPath(54, 62, 372, 234, 24);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = state.gameOver ? (state.vitoria ? '#22C55E' : '#EF4444') : '#22C55E';
                roundRectPath(78, 78, 324, 44, 14);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = '#FFFFFF';
                ctx.font = '700 22px Fredoka, sans-serif';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.strokeStyle = INK;
                ctx.lineWidth = 4;
                const titulo = state.gameOver
                  ? (state.vitoria ? 'PARABÉNS, VOCÊ VENCEU!' : 'FIM DE JOGO!')
                  : 'ECOGUIA ARCADE';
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
                roundRectPath(135, 218, 210, 50, 25);
                ctx.fill();
                ctx.stroke();

                ctx.fillStyle = INK;
                ctx.font = '700 19px Fredoka, sans-serif';
                ctx.fillText(state.gameOver ? '↻ JOGAR NOVAMENTE' : '▶ COMEÇAR A JOGAR', 240, 244);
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

              function update(dt) {
                if (state.binBounce > 0) state.binBounce = Math.max(0, state.binBounce - dt * 5);
                if (state.shakeTimer > 0) state.shakeTimer = Math.max(0, state.shakeTimer - dt);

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
                  state.spawnTimer = Math.max(0.75, 1.85 - state.pontos / 240);
                }

                for (let i = state.itens.length - 1; i >= 0; i--) {
                  const item = state.itens[i];
                  item.y += item.vy * dt;
                  item.rot += item.vrot * dt;

                  const distX = Math.abs(item.x - state.playerX);
                  if (item.y >= 262 && item.y <= 305 && distX < 38) {
                    if (item.especial === 'vida') {
                      state.vidas = Math.min(5, state.vidas + 1);
                      playSound(sons.acerto);
                      addBurst(item.x, 268, '#22C55E');
                      addPopup(item.x, 245, '+1 Vida ❤️', '#15803D');
                    } else if (item.especial === 'coringa' || item.tipo === state.tipoAtivo) {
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
                      playSound(sons.acerto);
                      addBurst(item.x, 268, LIXEIRAS[state.tipoAtivo].cor);
                      addPopup(item.x, 245, `+${ganho}`, '#15803D');
                      checkBadges();

                      if (MODO_JOGO === 'campanha' && state.acertos >= 40) {
                        state.itens.splice(i, 1);
                        encerrarPartida(true);
                        return;
                      }
                    } else {
                      state.combo = 0;
                      if (MODO_JOGO !== 'tempo') state.vidas -= 1;
                      state.shakeTimer = 0.25;
                      playSound(sons.erro);
                      addBurst(item.x, 268, '#EF4444');
                      addPopup(item.x, 245, `Era ${LIXEIRAS[item.tipo].nome}!`, '#B91C1C');
                    }
                    state.itens.splice(i, 1);
                    continue;
                  }

                  if (item.y > 335) {
                    if (!item.especial) {
                      state.combo = 0;
                      if (MODO_JOGO !== 'tempo') state.vidas -= 1;
                      state.shakeTimer = 0.25;
                      playSound(sons.erro);
                      addPopup(item.x, 310, 'Caiu no chão!', '#B91C1C');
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

        html_final = (
            html_template.replace("__ASSETS_URI__", json.dumps(assets_uri))
            .replace("__NOME_JOGADOR__", json.dumps(nome_seguro))
            .replace("__MODO_JOGO__", json.dumps(modo_codigo))
        )

        components.html(html_final, height=690, scrolling=False)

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
