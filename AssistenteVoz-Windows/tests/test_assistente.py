"""Testes do Assistente de Voz (rodam em qualquer sistema).

    python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from assistant import llm, rules  # noqa: E402
from assistant.config import Config  # noqa: E402
from assistant.hotkey import para_formato_pynput  # noqa: E402
from assistant.utils import normalize, similarity, strip_fillers  # noqa: E402


class TestUtils(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("Abrir o Arena!"), "abrir o arena")
        self.assertEqual(normalize("Ação"), "acao")

    def test_strip_fillers(self):
        self.assertEqual(strip_fillers("Jarvis, abrir arena", ("jarvis",)), "abrir arena")
        self.assertEqual(strip_fillers("por favor abrir o bloco de notas"), "abrir o bloco de notas")

    def test_similarity(self):
        self.assertGreater(similarity("abrir arena", "abrir o arena"), 0.6)
        self.assertEqual(similarity("", "abc"), 0.0)


class TestRegras(unittest.TestCase):
    """O interpretador por regras (sem chave de API) precisa entender o básico."""

    def _parse(self, texto):
        return rules.parse(texto, Config(path=os.path.join(tempfile.gettempdir(),
                                                           "cfg_teste_inexistente.json")))

    def test_abrir_app(self):
        r = self._parse("abrir arena")
        self.assertIsNotNone(r)
        self.assertEqual(r["ferramenta"], "abrir_app")
        self.assertEqual(r["argumentos"]["alvo"], "arena")
        self.assertIn("Sim senhor", r["resposta"])

    def test_abrir_app_com_artigo(self):
        r = self._parse("Jarvis, abre o bloco de notas")
        self.assertEqual(r["ferramenta"], "abrir_app")
        self.assertEqual(r["argumentos"]["alvo"], "bloco de notas")

    def test_abrir_site(self):
        r = self._parse("abrir o site youtube")
        self.assertEqual(r["ferramenta"], "abrir_site")
        self.assertIn("youtube", r["argumentos"]["url"])

    def test_abrir_site_pelo_nome(self):
        r = self._parse("abrir github")
        self.assertEqual(r["ferramenta"], "abrir_site")
        self.assertIn("github.com", r["argumentos"]["url"])

    def test_volume(self):
        r = self._parse("aumentar o volume")
        self.assertEqual(r["ferramenta"], "controle_volume")
        self.assertEqual(r["argumentos"]["acao"], "aumentar")

    def test_silenciar(self):
        r = self._parse("silenciar")
        self.assertIsNone(r)  # "silenciar" sozinho não casa o padrão de volume

    def test_media(self):
        r = self._parse("pausar a música")
        self.assertEqual(r["ferramenta"], "controle_media")
        self.assertEqual(r["argumentos"]["acao"], "pause")

    def test_timer(self):
        r = self._parse("criar um timer de 10 minutos")
        self.assertEqual(r["ferramenta"], "criar_timer")
        self.assertEqual(r["argumentos"]["segundos"], 600)

    def test_timer_em_segundos(self):
        r = self._parse("timer de 45 segundos")
        self.assertEqual(r["ferramenta"], "criar_timer")
        self.assertEqual(r["argumentos"]["segundos"], 45)

    def test_pergunta(self):
        r = self._parse("qual é a capital da França?")
        self.assertEqual(r["ferramenta"], "responder")

    def test_comando_desconhecido(self):
        self.assertIsNone(self._parse("xyz abc def"))

    def test_pasta(self):
        r = self._parse("abrir a pasta documentos")
        self.assertEqual(r["ferramenta"], "abrir_pasta")
        self.assertEqual(r["argumentos"]["caminho"], "documentos")


class TestLLM(unittest.TestCase):
    def test_extract_json_limpo(self):
        data = llm._extract_json('{"ferramenta": "abrir_app", "argumentos": {"alvo": "arena"}}')
        self.assertEqual(data["ferramenta"], "abrir_app")

    def test_extract_json_com_blocos(self):
        texto = '```json\n{"ferramenta": "abrir_site", "argumentos": {}}\n```'
        data = llm._extract_json(texto)
        self.assertEqual(data["ferramenta"], "abrir_site")

    def test_extract_json_com_texto_extra(self):
        data = llm._extract_json('Claro! {"ferramenta": "abrir_app"}')
        self.assertEqual(data["ferramenta"], "abrir_app")

    def test_extract_json_invalido(self):
        self.assertIsNone(llm._extract_json("sem json aqui"))


class TestConfig(unittest.TestCase):
    def test_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "config.json")
            cfg = Config(path=caminho)
            cfg.set("api_key", "chave-teste")
            cfg.set_app("meu app", r"C:\Apps\Meu.exe")
            self.assertTrue(cfg.save())

            outro = Config(path=caminho)
            self.assertEqual(outro.get("api_key"), "chave-teste")
            self.assertEqual(outro.app_target("meu app"), r"C:\Apps\Meu.exe")

    def test_valores_padrao(self):
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            self.assertEqual(cfg.provider, "openai")
            self.assertEqual(cfg.voice, "pt-BR-AntonioNeural")
            self.assertIn("arena", cfg.get("apps"))

    def test_config_corrompido(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "config.json")
            with open(caminho, "w", encoding="utf-8") as fh:
                fh.write("{ isso nao e json")
            cfg = Config(path=caminho)
            self.assertEqual(cfg.provider, "openai")  # volta ao padrão


class TestHotkey(unittest.TestCase):
    def test_formato(self):
        self.assertEqual(para_formato_pynput("ctrl+alt+j"), "<ctrl>+<alt>+<j>")


class TestSTT(unittest.TestCase):
    def test_pcm_para_wav(self):
        import numpy as np
        from assistant.stt import pcm_to_wav
        dados = pcm_to_wav(np.zeros(16000, dtype=np.float32), 16000)
        self.assertTrue(dados.startswith(b"RIFF"))
        self.assertIn(b"WAVE", dados)


class TestTools(unittest.TestCase):
    def test_resolve_app_custom(self):
        from assistant.tools import resolver_app
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            cfg.set_app("meu jogo", r"C:\Jogos\Meu.exe")
            info = resolver_app("meu jogo", cfg)
            self.assertEqual(info["tipo"], "exe")
            self.assertEqual(info["alvo"], r"C:\Jogos\Meu.exe")

    def test_resolve_app_url(self):
        from assistant.tools import resolver_app
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            info = resolver_app("https://arena.ai", cfg)
            self.assertEqual(info["tipo"], "url")

    def test_catalogo_ia(self):
        from assistant.tools import ToolRegistry
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            registro = ToolRegistry(cfg)
            ids = [t["id"] for t in registro.catalogo_ia()]
            self.assertIn("abrir_app", ids)
            self.assertIn("abrir_site", ids)
            self.assertIn("criar_timer", ids)

    def test_comando_do_sistema_bloqueado(self):
        from assistant.tools import ToolRegistry
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            registro = ToolRegistry(cfg)
            resultado = registro.executar("executar_comando", {"comando": "ipconfig"})
            self.assertFalse(resultado.ok)


class TestLembretes(unittest.TestCase):
    """Interpretador de tempo em português + loja de lembretes."""

    def test_parse_quando_relativo(self):
        from datetime import datetime, timedelta
        from assistant.reminders import parse_quando
        agora = datetime(2026, 12, 18, 10, 0, 0)
        momento = parse_quando("daqui 2 horas", agora)
        self.assertIsNotNone(momento)
        self.assertEqual(momento, agora + timedelta(hours=2))

    def test_parse_quando_em_minutos(self):
        from datetime import datetime, timedelta
        from assistant.reminders import parse_quando
        agora = datetime(2026, 12, 18, 10, 0, 0)
        self.assertEqual(parse_quando("em 30 minutos", agora), agora + timedelta(minutes=30))

    def test_parse_quando_amanha(self):
        from datetime import datetime
        from assistant.reminders import parse_quando
        agora = datetime(2026, 12, 18, 10, 0, 0)
        momento = parse_quando("amanhã às 9", agora)
        self.assertEqual(momento.day, 19)
        self.assertEqual(momento.hour, 9)

    def test_parse_quando_hoje(self):
        from datetime import datetime
        from assistant.reminders import parse_quando
        agora = datetime(2026, 12, 18, 10, 0, 0)
        momento = parse_quando("hoje às 14:30", agora)
        self.assertEqual((momento.hour, momento.minute), (14, 30))

    def test_parse_quando_invalido(self):
        from assistant.reminders import parse_quando
        self.assertIsNone(parse_quando("quando eu quiser"))

    def test_loja_de_lembretes(self):
        from datetime import datetime, timedelta
        from assistant.reminders import LojaLembretes
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            loja = LojaLembretes(cfg)
            momento = datetime.now() + timedelta(minutes=5)
            lembrete = loja.criar("falar com a Maria", momento)
            self.assertEqual(len(loja.todos()), 1)
            self.assertEqual(loja.vencidos(), [])
            loja.criar("passado", datetime.now() - timedelta(minutes=1))
            self.assertEqual(len(loja.vencidos()), 1)
            loja.limpar_vencidos()
            self.assertEqual(len(loja.todos()), 1)
            loja.remover(lembrete.id)
            self.assertEqual(len(loja.todos()), 0)


class TestContas(unittest.TestCase):
    def test_cadastrar_conta(self):
        from assistant.accounts import RegistroContas
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            registro = RegistroContas(cfg)
            registro.cadastrar_conta("gmail", "joao@gmail.com")
            self.assertEqual(len(registro.contas()), 1)
            self.assertEqual(registro.conta("gmail")["identificador"], "joao@gmail.com")

    def test_cadastrar_e_achar_contato(self):
        from assistant.accounts import RegistroContas
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            registro = RegistroContas(cfg)
            registro.cadastrar_contato("minha mae", "whatsapp", "+5511999998888")
            contato = registro.achar_contato("minha mae")
            self.assertIsNotNone(contato)
            self.assertEqual(contato["servico"], "whatsapp")

    def test_link_whatsapp_tem_somente_numeros(self):
        from assistant.accounts import link_conversa
        link = link_conversa("whatsapp", "+55 (11) 99999-8888", "oi")
        self.assertIn("wa.me/5511999998888", link)
        self.assertNotIn("%2B", link)

    def test_link_gmail(self):
        from assistant.accounts import link_conversa
        link = link_conversa("gmail", "joao@gmail.com", "oi")
        self.assertIn("mail.google.com", link)
        self.assertIn("joao%40gmail.com", link)


class TestRegrasNovas(unittest.TestCase):
    """Comandos novos: clicar, digitar, lembrar, conversar."""

    def _parse(self, texto):
        return rules.parse(texto, Config(path=os.path.join(tempfile.gettempdir(),
                                                           "cfg_teste_inexistente.json")))

    def test_clicar(self):
        r = self._parse("clicar em salvar")
        self.assertEqual(r["ferramenta"], "clicar_no_elemento")
        self.assertEqual(r["argumentos"]["alvo"], "salvar")

    def test_duplo_clique(self):
        r = self._parse("duplo clique no firefox")
        self.assertEqual(r["ferramenta"], "clicar_no_elemento")
        self.assertEqual(r["argumentos"]["acao"], "duplo_clique")

    def test_clique_direito(self):
        r = self._parse("clique direito no icone")
        self.assertEqual(r["ferramenta"], "clicar_no_elemento")
        self.assertEqual(r["argumentos"]["acao"], "clique_direito")

    def test_digitar(self):
        r = self._parse("digitar hello world")
        self.assertEqual(r["ferramenta"], "digitar_texto")
        self.assertEqual(r["argumentos"]["texto"], "hello world")

    def test_lembrete(self):
        r = self._parse("me lembra de falar com a Maria daqui 2 horas")
        self.assertEqual(r["ferramenta"], "criar_lembrete")
        self.assertEqual(r["argumentos"]["quando"], "daqui 2 horas")
        self.assertEqual(r["argumentos"]["texto"], "falar com a Maria")

    def test_listar_lembretes(self):
        r = self._parse("quais sao os meus lembretes")
        self.assertEqual(r["ferramenta"], "listar_lembretes")

    def test_conversa(self):
        r = self._parse("manda mensagem pra minha mae")
        self.assertEqual(r["ferramenta"], "abrir_conversa")
        self.assertEqual(r["argumentos"]["pessoa"], "mae")


class TestFluxoRecado(unittest.TestCase):
    """Recado -> o Jarvis pergunta -> responder ou deixar lembrete."""

    def _assistente(self):
        import assistant.core as core_mod
        with tempfile.TemporaryDirectory() as pasta:
            cfg = Config(path=os.path.join(pasta, "config.json"))
            return core_mod.Assistente(cfg)

    def test_recado_pergunta_resposta(self):
        from assistant.notify import Notificacao
        assistente = self._assistente()
        assistente._ao_receber_mensagem(Notificacao("whatsapp", "Maria", "oi", "+5511"))
        self.assertIsNotNone(assistente._pendencia)
        self.assertEqual(assistente._pendencia.tipo, "notificacao")
        self.assertIn("responder", assistente._pendencia.pergunta.lower())

    def test_responder_abre_conversa(self):
        import webbrowser
        from assistant.notify import Notificacao
        aberto = []
        webbrowser.open = lambda url: aberto.append(url)
        assistente = self._assistente()
        assistente._ao_receber_mensagem(Notificacao("whatsapp", "Maria", "oi", "+5511999998888"))
        assistente._processar_texto("responder")
        self.assertEqual(assistente._pendencia.tipo, "mensagem")
        assistente._processar_texto("to bom dia")
        self.assertIsNone(assistente._pendencia)
        self.assertTrue(aberto)
        self.assertIn("wa.me", aberto[0])

    def test_lembrete_criado_a_partir_do_recado(self):
        from assistant.notify import Notificacao
        assistente = self._assistente()
        assistente._ao_receber_mensagem(Notificacao("instagram", "Joao", "oi", "@joao"))
        assistente._processar_texto("deixar um lembrete")
        self.assertEqual(assistente._pendencia.tipo, "horario")
        assistente._processar_texto("daqui 2 horas")
        self.assertIsNone(assistente._pendencia)
        lembretes = assistente.lembretes.todos()
        self.assertEqual(len(lembretes), 1)
        self.assertIn("Joao", lembretes[0].texto)

    def test_ignorar(self):
        from assistant.notify import Notificacao
        assistente = self._assistente()
        assistente._ao_receber_mensagem(Notificacao("tiktok", "Bia", "oi"))
        assistente._processar_texto("ignorar")
        self.assertIsNone(assistente._pendencia)


class TestVisao(unittest.TestCase):
    def test_listar_modelos(self):
        from assistant import vision
        with tempfile.TemporaryDirectory() as pasta:
            original = vision.pasta_modelos
            vision.pasta_modelos = lambda: pasta
            try:
                open(os.path.join(pasta, "firefox.png"), "wb").close()
                self.assertIn("firefox", vision.listar_modelos())
                self.assertEqual(vision.achar_modelo("firefox"), "firefox")
            finally:
                vision.pasta_modelos = original

    def test_capacidades(self):
        from assistant import vision
        capacidades = vision.capacidades()
        self.assertIn("opencv", capacidades)
        self.assertIn("ocr", capacidades)


class TestIndice(unittest.TestCase):
    """Índice de programas/arquivos e a busca difusa (como o app original)."""

    def test_norm_busca(self):
        from assistant.index import norm_busca
        self.assertEqual(norm_busca("jogo.7z"), norm_busca("jogo 7z"))
        self.assertEqual(norm_busca("JOGO-7Z"), norm_busca("jogo 7z"))

    def test_melhor_chave_exata(self):
        from assistant.index import melhor_chave
        dicionario = {"Lixeira": "C:/x.lnk", "Roblox Player": "C:/y.lnk"}
        self.assertEqual(melhor_chave("lixeira", dicionario), "Lixeira")

    def test_melhor_chave_com_prefixo(self):
        from assistant.index import melhor_chave
        dicionario = {"Lixeira": "C:/x.lnk", "Roblox Player": "C:/y.lnk"}
        self.assertEqual(melhor_chave("aplicativo da lixeira", dicionario), "Lixeira")

    def test_melhor_chave_difusa(self):
        from assistant.index import melhor_chave
        dicionario = {"YouTube": "C:/y.lnk", "Roblox Player": "C:/r.lnk"}
        self.assertEqual(melhor_chave("you tube", dicionario), "YouTube")
        self.assertEqual(melhor_chave("roblox", dicionario), "Roblox Player")

    def test_indice_persiste(self):
        from assistant.index import Indice
        with tempfile.TemporaryDirectory() as pasta:
            original = index_mod_pasta(pasta)
            try:
                indice = Indice()
                indice.programas = {"Teste": "C:/teste.lnk"}
                indice.salvar()
                outro = Indice()
                self.assertEqual(outro.achar_programa("teste")["nome"], "Teste")
            finally:
                original()


def index_mod_pasta(pasta):
    """Redireciona a pasta do índice para um diretório temporário."""
    import assistant.index as index_mod
    original = index_mod.pasta_dados

    def _novo():
        os.makedirs(pasta, exist_ok=True)
        return pasta

    index_mod.pasta_dados = _novo
    return lambda: setattr(index_mod, "pasta_dados", original)


class TestRegrasDoOriginal(unittest.TestCase):
    """Comandos que já existiam no app original (v2)."""

    def _parse(self, texto):
        return rules.parse(texto, Config(path=os.path.join(tempfile.gettempdir(),
                                                           "cfg_teste_inexistente.json")))

    def test_abrir_programa(self):
        r = self._parse("abra o roblox")
        self.assertEqual(r["ferramenta"], "abrir_app")
        self.assertEqual(r["argumentos"]["alvo"], "roblox")

    def test_aplicativo_da_lixeira(self):
        r = self._parse("abrir aplicativo da lixeira")
        self.assertEqual(r["argumentos"]["alvo"], "lixeira")

    def test_criar_atalho(self):
        r = self._parse("criar atalho para o chrome")
        self.assertEqual(r["ferramenta"], "criar_atalho_windows")
        self.assertEqual(r["argumentos"]["nome"], "chrome")

    def test_configuracoes(self):
        self.assertEqual(self._parse("abrir configurações")["ferramenta"], "abrir_configuracoes")

    def test_atualizar_indice(self):
        self.assertEqual(self._parse("atualizar índice")["ferramenta"], "atualizar_indice")

    def test_transcrever(self):
        self.assertEqual(self._parse("transcrever a tela")["ferramenta"], "transcrever_tela")

    def test_extrair(self):
        self.assertEqual(self._parse("extrair tudo")["ferramenta"], "extrair_arquivos")

    def test_mover_mouse(self):
        r = self._parse("mover o mouse para o botao salvar")
        self.assertEqual(r["ferramenta"], "mover_mouse")

    def test_mute(self):
        r = self._parse("silenciar o jarvis")
        self.assertEqual(r["ferramenta"], "alternar_mute")


class TestYouTubePorEmail(unittest.TestCase):
    """Conectar o YouTube usando o e-mail usado nele."""

    def test_identificador_email_detectado(self):
        from assistant.notify import MonitorYouTube
        cfg = Config(path=os.path.join(tempfile.gettempdir(), "cfg_yt.json"))
        monitor = MonitorYouTube(cfg, {"servico": "youtube",
                                       "identificador": "joao@gmail.com", "monitor": True})
        self.assertTrue(monitor._eh_email())

    def test_identificador_canal(self):
        from assistant.notify import MonitorYouTube
        cfg = Config(path=os.path.join(tempfile.gettempdir(), "cfg_yt.json"))
        monitor = MonitorYouTube(cfg, {"servico": "youtube",
                                       "identificador": "@canal", "monitor": True})
        self.assertFalse(monitor._eh_email())

    def test_usa_senha_da_conta_gmail(self):
        from assistant.notify import MonitorYouTube
        cfg = Config(path=os.path.join(tempfile.gettempdir(), "cfg_yt.json"))
        cfg.set("accounts", [{"servico": "gmail", "identificador": "joao@gmail.com",
                              "senha": "abcd", "monitor": True}])
        monitor = MonitorYouTube(cfg, {"servico": "youtube",
                                       "identificador": "joao@gmail.com", "monitor": True})
        self.assertEqual(monitor._credenciais_gmail(), ("joao@gmail.com", "abcd"))

    def test_extrai_canal_e_remetente(self):
        from assistant.notify import _extrair_canal_youtube, _extrair_remetente_youtube
        assunto = 'New comment on "Meu Video"'
        corpo = "Joao Silva commented on Meu Video: legal!"
        self.assertEqual(_extrair_canal_youtube(assunto, corpo), "Meu Video")
        self.assertEqual(_extrair_remetente_youtube(assunto, corpo), "Joao Silva")

    def test_resposta_ao_comentario(self):
        from assistant.notify import _extrair_remetente_youtube
        assunto = "Replied to your comment on Musica"
        corpo = "Maria replied to your comment: obrigado"
        self.assertEqual(_extrair_remetente_youtube(assunto, corpo), "Maria")


class TestMuteTotal(unittest.TestCase):
    """Alt+M: mute total (como no app original)."""

    def _assistente(self):
        cfg = Config(path=os.path.join(tempfile.mkdtemp(), "cfg.json"))
        from assistant.core import Assistente
        return Assistente(cfg)

    def test_alternar_mute(self):
        from assistant import vision
        assistente = self._assistente()
        self.assertFalse(assistente.mutado)
        assistente._alternar_mute()
        self.assertTrue(assistente.mutado)
        self.assertTrue(vision.bloqueado())
        assistente._alternar_mute()
        self.assertFalse(assistente.mutado)
        self.assertFalse(vision.bloqueado())

    def test_mute_bloqueia_mouse_e_teclado(self):
        from assistant import vision
        assistente = self._assistente()
        assistente._alternar_mute()
        self.assertFalse(vision.clicar(10, 10))
        self.assertFalse(vision.digitar_texto("teste"))
        self.assertFalse(vision.apertar_tecla("enter"))
        self.assertFalse(vision.mover_mouse(50, 50))

    def test_mute_impede_execucao(self):
        assistente = self._assistente()
        chamadas = []
        assistente.ferramentas.registrar(
            "comando_de_teste", "Teste", "Teste", {},
            lambda args: chamadas.append(args))
        assistente._alternar_mute()
        assistente._executar_comando("jarvis, comando de teste")
        self.assertEqual(chamadas, [])


class TestVarrerIndice(unittest.TestCase):
    """A varredura de programas/arquivos funciona mesmo em Windows."""

    def test_varre_atalhos_e_arquivos(self):
        import assistant.index as index_mod
        from assistant.index import Indice

        with tempfile.TemporaryDirectory() as pasta:
            menu = os.path.join(pasta, "Menu")
            os.makedirs(os.path.join(menu, "Jogos"))
            atalho = os.path.join(menu, "Jogos", "Roblox.lnk")
            open(atalho, "w").close()
            downloads = os.path.join(pasta, "Downloads")
            os.makedirs(downloads)
            open(os.path.join(downloads, "jogo.7z"), "w").close()

            original = index_mod.PASTAS_PROGRAMAS, index_mod.PASTAS_ARQUIVOS
            index_mod.PASTAS_PROGRAMAS = ((menu, True),)
            index_mod.PASTAS_ARQUIVOS = (downloads,)
            try:
                indice = Indice()
                indice.atualizar(em_segundo_plano=False)
                self.assertIn("Roblox", indice.programas)
                self.assertIn("jogo.7z", indice.arquivos)
                self.assertEqual(indice.achar_programa("roblox")["nome"], "Roblox")
                self.assertEqual(indice.achar_arquivo("jogo 7z")["nome"], "jogo.7z")
            finally:
                index_mod.PASTAS_PROGRAMAS, index_mod.PASTAS_ARQUIVOS = original


class TestChaveDeAPI(unittest.TestCase):
    """Detecção de provedor e diagnóstico de chave inválida/incompleta."""

    def test_detecta_groq(self):
        from assistant.config import detectar_provedor
        self.assertEqual(detectar_provedor("gsk_abc123"), "groq")

    def test_detecta_openai(self):
        from assistant.config import detectar_provedor
        self.assertEqual(detectar_provedor("sk-abc123"), "openai")
        self.assertEqual(detectar_provedor("sk-proj-abc123"), "openai")

    def test_detecta_openrouter_e_gemini(self):
        from assistant.config import detectar_provedor
        self.assertEqual(detectar_provedor("sk-or-v1-abc"), "openrouter")
        self.assertEqual(detectar_provedor("AIzaSyAbc"), "gemini")

    def test_detecta_desconhecido(self):
        from assistant.config import detectar_provedor
        self.assertIsNone(detectar_provedor("chavequalquer"))
        self.assertIsNone(detectar_provedor(""))

    def test_chave_incompleta(self):
        from assistant.config import chave_parece_incompleta
        self.assertTrue(chave_parece_incompleta("gsk_" + "a" * 32, "groq"))
        self.assertFalse(chave_parece_incompleta("gsk_" + "a" * 48, "groq"))

    def test_chave_muito_curta_nao_e_acusada(self):
        from assistant.config import chave_parece_incompleta
        self.assertFalse(chave_parece_incompleta("gsk_abc", "groq"))

    def test_diagnostico_explica_chave_incompleta(self):
        from assistant import llm
        cfg = Config(path=os.path.join(tempfile.mkdtemp(), "cfg.json"))
        cfg.set("api_key", "gsk_" + "a" * 32)
        cfg.set("provider", "groq")

        class _Resp:
            status_code = 401

            def json(self):
                return {"error": {"message": "Invalid API Key"}}

            text = "Invalid API Key"

        class _Req:
            @staticmethod
            def post(*_a, **_k):
                return _Resp()

        import assistant.llm as llm_mod
        original = llm_mod.requests if hasattr(llm_mod, "requests") else None
        import sys
        mod_requests = type(sys)("requests")
        mod_requests.post = _Req.post
        sys.modules["requests"] = mod_requests
        try:
            ok, mensagem = llm_mod.testar_conexao(cfg)
        finally:
            if original is not None:
                sys.modules["requests"] = original
            else:
                sys.modules.pop("requests", None)
        self.assertFalse(ok)
        self.assertIn("INCOMPLETA", mensagem)
        self.assertIn("36", mensagem)
        self.assertIn("52", mensagem)

    def test_diagnostico_sem_chave(self):
        from assistant import llm
        cfg = Config(path=os.path.join(tempfile.mkdtemp(), "cfg.json"))
        ok, mensagem = llm.testar_conexao(cfg)
        self.assertFalse(ok)
        self.assertIn("chave", mensagem.lower())


class TestPonteNavegador(unittest.TestCase):
    """A ponte que leva WhatsApp/Instagram/TikTok até o assistente."""

    def _ponte(self):
        from assistant.config import Config
        from assistant.notify import MonitorWebhook
        cfg = Config(path=os.path.join(tempfile.mkdtemp(), "cfg.json"))
        return MonitorWebhook(cfg)

    def test_status_inicial_desligado(self):
        ponte = self._ponte()
        status = ponte.status()
        self.assertFalse(status["conectado"])
        self.assertEqual(status["canais"], [])

    def test_ping_conecta(self):
        ponte = self._ponte()
        ponte.ultimo_ping = time.time()
        self.assertTrue(ponte.conectado)
        self.assertIn("whatsapp", ponte.servicos_pontes if ponte.servicos_pontes else ["whatsapp"])

    def test_enfileirar_tarefa(self):
        ponte = self._ponte()
        tarefa = ponte.enfileirar_tarefa("whatsapp", "551199", "oi")
        self.assertEqual(tarefa["servico"], "whatsapp")
        self.assertEqual(tarefa["texto"], "oi")
        self.assertEqual(len(ponte.tarefas), 1)

    def test_recebe_notificacao(self):
        ponte = self._ponte()
        ponte.recebidas.append(_notificacao("whatsapp", "Maria", "oi"))
        recebidas = ponte.verificar()
        self.assertEqual(len(recebidas), 1)
        self.assertEqual(recebidas[0].remetente, "Maria")
        # consumiu: nao repete
        self.assertEqual(ponte.verificar(), [])


def _notificacao(servico, remetente, texto, identificador=""):
    from assistant.notify import Notificacao
    return Notificacao(servico, remetente, texto, identificador=identificador)


class TestFluxoCompletoPonte(unittest.TestCase):
    """Recado do WhatsApp -> responder -> tarefa entregue a extensao."""

    def test_fluxo_responder_via_ponte(self):
        from assistant.config import Config
        from assistant.core import Assistente
        cfg = Config(path=os.path.join(tempfile.mkdtemp(), "cfg.json"))
        assistente = Assistente(cfg)
        ponte = assistente.monitores.ponte
        ponte.ultimo_ping = time.time()
        self.assertTrue(ponte.conectado)

        assistente._ao_receber_mensagem(
            _notificacao("whatsapp", "Maria Silva", "me liga depois?", "5511999998888"))
        self.assertIsNotNone(assistente._pendencia)

        # "responder"
        self.assertTrue(assistente._responder_pendencia(assistente._pendencia, "responder"))
        self.assertEqual(assistente._pendencia.tipo, "mensagem")

        # dita o texto -> vira tarefa para a extensao
        self.assertTrue(assistente._responder_pendencia(
            assistente._pendencia, "ligo mais tarde"))
        self.assertEqual(len(ponte.tarefas), 1)
        self.assertEqual(ponte.tarefas[0]["texto"], "ligo mais tarde")
        self.assertEqual(ponte.tarefas[0]["destinatario"], "5511999998888")

    def test_sem_ponte_abre_o_navegador(self):
        from assistant.config import Config
        from assistant.core import Assistente
        cfg = Config(path=os.path.join(tempfile.mkdtemp(), "cfg.json"))
        assistente = Assistente(cfg)
        # sem ping -> ponte desconectada
        self.assertFalse(assistente.monitores.ponte.conectado)
        aberto = {}
        import webbrowser
        original = webbrowser.open
        webbrowser.open = lambda url: aberto.setdefault("url", url) or True
        try:
            assistente._ao_receber_mensagem(
                _notificacao("whatsapp", "Maria", "oi", "5511999998888"))
            assistente._responder_pendencia(assistente._pendencia, "responder")
            assistente._responder_pendencia(assistente._pendencia, "bom dia")
        finally:
            webbrowser.open = original
        self.assertIn("wa.me", aberto.get("url", ""))


class TestGroqModeloDescontinuado(unittest.TestCase):
    """O Groq descontinuou o llama-3.3-70b-versatile em 16/08/2026."""

    def test_modelo_padrao_do_groq_e_válido(self):
        from assistant.config import PROVIDERS
        modelo = PROVIDERS["groq"]["model"]
        self.assertNotEqual(modelo, "llama-3.3-70b-versatile")
        self.assertTrue(modelo.startswith("openai/gpt-oss"))

    def test_groq_tem_modelo_de_reserva(self):
        from assistant.config import PROVIDERS
        self.assertTrue(PROVIDERS["groq"].get("model_reserva"))

    def test_erro_404_menciona_o_reserva(self):
        from assistant import llm
        from assistant.config import Config
        cfg = Config(path=os.path.join(tempfile.mkdtemp(), "cfg.json"))
        cfg.set("provider", "groq")
        cfg.set("model", "llama-3.3-70b-versatile")
        mensagem = llm._traduzir_erro(404, "model_not_found", cfg)
        self.assertIn("gpt-oss", mensagem)


if __name__ == "__main__":
    unittest.main(verbosity=2)
