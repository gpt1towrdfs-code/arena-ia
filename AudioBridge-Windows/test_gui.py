"""Teste da interface (precisa de ambiente gráfico; rode com xvfb-run no Linux).
Verifica: clique em Conectar muda a cor imediatamente, fica verde com o celular
conectado, e erro de captura aparece em vermelho com a mensagem na janela."""
import socket, threading, time, sys
import engine, app
from audio_sources import SineSource

def fake_phone(stop):
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((engine.HOST, engine.PORT)); srv.listen(1); srv.settimeout(stop)
    try:
        c, _ = srv.accept(); c.recv(12)
        while True:
            if not c.recv(8192): break
    except Exception:
        pass
    finally:
        srv.close()

def run(factory, label):
    app.make_loopback_source = factory
    w = app.App()
    result = {}
    def driver():
        time.sleep(1.0)
        w.btn_connect.invoke()
        time.sleep(0.05)
        result["imediato"] = w.canvas.itemcget(w.indicator, "fill")
        time.sleep(3.5)
        result["final"] = (w.canvas.itemcget(w.indicator, "fill"), w.status.cget("text"),
                           str(w.btn_connect.cget("state")))
        w.after(0, w.destroy)
    threading.Thread(target=driver, daemon=True).start()
    threading.Thread(target=fake_phone, args=(8,), daemon=True).start()
    w.mainloop()
    if w.engine: w.engine.stop(); w.engine.join(3)
    print(label, result, flush=True)
    return result

r1 = run(lambda: SineSource(48000), "CAPTURA OK   ")
assert r1["imediato"] != app.COLOR_GRAY, r1
assert r1["final"][0] == app.COLOR_GREEN, r1
def broken(): raise RuntimeError("dispositivo de áudio não encontrado")
r2 = run(broken, "ERRO CAPTURA  ")
assert r2["final"][0] == app.COLOR_RED and "não encontrado" in r2["final"][1], r2
print("TESTES DE INTERFACE PASSARAM")
