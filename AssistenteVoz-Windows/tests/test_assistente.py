"""Testes do Assistente de Voz (rodam em qualquer sistema).

    python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
