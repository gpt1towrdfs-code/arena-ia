//go:build windows

package main

import (
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"sync/atomic"
	"time"
)

// UI é o painel local: status da conexão + botão de pareamento.
type UI struct {
	srv     *Server
	version string
	screenW int
	screenH int
	stop    *atomic.Bool
}

func NewUI(srv *Server, version string, w, h int, stop *atomic.Bool) *UI {
	return &UI{srv: srv, version: version, screenW: w, screenH: h, stop: stop}
}

func (u *UI) Serve(port int) error {
	mux := http.NewServeMux()

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		fmt.Fprint(w, panelHTML)
	})

	mux.HandleFunc("/api/status", func(w http.ResponseWriter, r *http.Request) {
		st := u.srv.stats.snapshot()
		st["pin"] = u.srv.PIN()
		st["clients"] = u.srv.Clients()
		st["version"] = u.version
		st["fps_target"] = u.srv.fps.Load()
		st["quality"] = u.srv.quality.Load()
		st["width"] = u.srv.width.Load()
		st["mouse"] = u.srv.mouse.Load()
		st["screen"] = fmt.Sprintf("%dx%d", u.screenW, u.screenH)
		st["ips"] = localIPs()
		st["port"] = u.srv.Addr()
		writeJSON(w, st)
	})

	mux.HandleFunc("/api/config", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "use POST", http.StatusMethodNotAllowed)
			return
		}
		var cfg struct {
			FPS     *int  `json:"fps"`
			Quality *int  `json:"quality"`
			Width   *int  `json:"width"`
			Mouse   *bool `json:"mouse"`
		}
		if err := json.NewDecoder(r.Body).Decode(&cfg); err != nil {
			http.Error(w, err.Error(), http.StatusBadRequest)
			return
		}
		if cfg.FPS != nil {
			u.srv.fps.Store(int32(clampInt(*cfg.FPS, 5, 60)))
		}
		if cfg.Quality != nil {
			u.srv.quality.Store(int32(clampInt(*cfg.Quality, 20, 95)))
		}
		if cfg.Width != nil {
			u.srv.width.Store(int32(clampInt(*cfg.Width, 480, 2560)))
		}
		if cfg.Mouse != nil {
			u.srv.mouse.Store(*cfg.Mouse)
		}
		writeJSON(w, map[string]any{"ok": true})
	})

	mux.HandleFunc("/api/pin", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, map[string]any{"pin": u.srv.NewPIN()})
	})

	mux.HandleFunc("/api/quit", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, map[string]any{"ok": true})
		go func() {
			time.Sleep(200 * time.Millisecond)
			u.stop.Store(true)
			u.srv.Stop()
		}()
	})

	return http.ListenAndServe(fmt.Sprintf("127.0.0.1:%d", port), mux)
}

func writeJSON(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Access-Control-Allow-Origin", "*")
	_ = json.NewEncoder(w).Encode(v)
}

func clampInt(v, lo, hi int) int {
	if v < lo {
		return lo
	}
	if v > hi {
		return hi
	}
	return v
}

// localIPs lista os IPv4 da máquina — é o endereço que o celular vai digitar.
func localIPs() []string {
	var out []string
	ifaces, err := net.Interfaces()
	if err != nil {
		return out
	}
	for _, ifc := range ifaces {
		if ifc.Flags&net.FlagUp == 0 || ifc.Flags&net.FlagLoopback != 0 {
			continue
		}
		addrs, err := ifc.Addrs()
		if err != nil {
			continue
		}
		for _, a := range addrs {
			if ipn, ok := a.(*net.IPNet); ok {
				if v4 := ipn.IP.To4(); v4 != nil {
					out = append(out, v4.String())
				}
			}
		}
	}
	return out
}

const panelHTML = `<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VR Mobile Bridge — PC</title>
<style>
  :root{--bg:#0b0f16;--card:#141c28;--line:#22303f;--txt:#e8eef7;--dim:#8fa3ba;--ok:#25d07d;--warn:#ffb020;--acc:#3d8bff}
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:radial-gradient(1200px 600px at 50% -200px,#16283f,var(--bg));color:var(--txt);min-height:100vh;padding:28px 18px}
  .wrap{max-width:760px;margin:0 auto}
  h1{font-size:20px;margin:0 0 4px;letter-spacing:.3px}
  .sub{color:var(--dim);font-size:13px;margin-bottom:22px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;margin-bottom:14px}
  .row{display:flex;justify-content:space-between;align-items:center;padding:7px 0;font-size:14px;border-bottom:1px solid rgba(255,255,255,.04)}
  .row:last-child{border-bottom:0}
  .k{color:var(--dim)}
  .v{font-variant-numeric:tabular-nums;font-weight:600}
  .pin{font-size:34px;letter-spacing:10px;font-weight:800;text-align:center;padding:10px 0;color:#fff}
  .badge{display:inline-block;padding:4px 10px;border-radius:99px;font-size:12px;font-weight:700}
  .on{background:rgba(37,208,125,.15);color:var(--ok)}
  .off{background:rgba(255,176,32,.15);color:var(--warn)}
  button{background:var(--acc);color:#fff;border:0;border-radius:10px;padding:10px 16px;font-size:14px;font-weight:600;cursor:pointer}
  button.ghost{background:transparent;border:1px solid var(--line);color:var(--txt)}
  button:active{transform:translateY(1px)}
  input[type=range]{width:100%}
  label{font-size:13px;color:var(--dim);display:flex;justify-content:space-between;margin:12px 0 4px}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
  .hint{font-size:12px;color:var(--dim);line-height:1.5}
  code{background:#0a1119;padding:2px 6px;border-radius:6px;font-size:12px}
</style></head><body><div class="wrap">
  <h1>VR Mobile Bridge <span style="color:var(--dim);font-weight:400">· PC</span></h1>
  <div class="sub" id="ver">v—</div>

  <div class="card">
    <div class="row"><span class="k">Status</span><span id="status" class="badge off">aguardando celular</span></div>
    <div class="pin" id="pin">----</div>
    <div class="row"><span class="k">Endereços IP</span><span class="v" id="ips">—</span></div>
    <div class="row"><span class="k">Porta</span><span class="v" id="port">—</span></div>
    <div style="display:flex;gap:10px;margin-top:14px">
      <button onclick="newPin()">Novo PIN de pareamento</button>
      <button class="ghost" onclick="quit()">Encerrar</button>
    </div>
    <div class="hint" style="margin-top:12px">No celular: <code>VR Mobile Bridge</code> → <b>Receptor</b> → digite o IP acima e o PIN.</div>
  </div>

  <div class="card">
    <div class="row"><span class="k">FPS transmitido</span><span class="v" id="fps">0</span></div>
    <div class="row"><span class="k">Banda</span><span class="v" id="kbps">0 kb/s</span></div>
    <div class="row"><span class="k">Quadros enviados</span><span class="v" id="frames">0</span></div>
    <div class="row"><span class="k">Quadros descartados</span><span class="v" id="drop">0</span></div>
    <div class="row"><span class="k">Tela do PC</span><span class="v" id="screen">—</span></div>
  </div>

  <div class="card">
    <div class="grid">
      <div>
        <label>FPS alvo <span id="fpsv">30</span></label>
        <input type="range" id="fpsr" min="10" max="60" step="1" value="30" oninput="fpsv.textContent=this.value">
      </div>
      <div>
        <label>Qualidade JPEG <span id="qv">60</span></label>
        <input type="range" id="qr" min="30" max="90" step="5" value="60" oninput="qv.textContent=this.value">
      </div>
    </div>
    <label>Largura do vídeo (menor = mais leve) <span id="wv">1280</span></label>
    <input type="range" id="wr" min="640" max="2560" step="160" value="1280" oninput="wv.textContent=this.value">
    <label style="display:flex;gap:10px;align-items:center;justify-content:flex-start;margin-top:16px;color:var(--txt)">
      <input type="checkbox" id="mouse" checked> Cabeça/mão do celular controla o mouse do PC
    </label>
    <div style="margin-top:14px"><button onclick="save()">Aplicar</button></div>
  </div>

  <div class="hint">Dica: mantenha o jogo em janela sem borda ou em tela cheia no monitor principal — a captura é do monitor inteiro.</div>
</div>
<script>
async function status(){
  try{
    const r = await fetch('/api/status'); const d = await r.json();
    ver.textContent = 'v' + d.version + ' · atividade há ' + d.last_seen_s + 's';
    pin.textContent = d.pin;
    const conn = d.clients > 0;
    status_.className = 'badge ' + (conn?'on':'off');
    status_.textContent = conn ? (d.clients + ' celular(es) conectado(s)') : 'aguardando celular';
    ips.textContent = (d.ips||[]).join('  ·  ') || 'sem rede';
    port.textContent = d.port;
    fps.textContent = d.fps.toFixed(1);
    kbps.textContent = Math.round(d.kbps) + ' kb/s';
    frames.textContent = d.frames;
    drop.textContent = d.dropped;
    screen.textContent = d.screen;
    mouse.checked = d.mouse;
  }catch(e){}
}
const status_ = document.getElementById('status');
async function save(){
  await fetch('/api/config',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({fps:+fpsr.value, quality:+qr.value, width:+wr.value, mouse:mouse.checked})});
  save_btn_feedback();
}
function save_btn_feedback(){ document.querySelectorAll('button')[2].textContent='Aplicado ✓'; setTimeout(()=>{document.querySelectorAll('button')[2].textContent='Aplicar'},1200); }
async function newPin(){ const r = await fetch('/api/pin',{method:'POST'}); const d = await r.json(); pin.textContent = d.pin; }
async function quit(){ if(confirm('Encerrar o VR Mobile Bridge no PC?')){ await fetch('/api/quit',{method:'POST'}); document.body.innerHTML='<div style="padding:40px;text-align:center;font-family:system-ui">Servidor encerrado. Você pode fechar esta aba.</div>'; } }
setInterval(status, 700); status();
</script></body></html>`
