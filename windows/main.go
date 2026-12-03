//go:build windows

// VR Mobile Bridge — app de PC (Windows)
//
// Janela nativa (Win32). Não abre navegador, não instala driver, não pede admin.
// Função: capturar a tela do PC, transmitir para o celular e receber de volta
// pose da cabeça, mãos e comandos.
//
// Uso:
//
//	VRMobileBridge.exe                       janela normal
//	VRMobileBridge.exe -fps 30 -quality 60   ajustes iniciais
//	VRMobileBridge.exe -pin 1234             PIN fixo
package main

import (
	"bytes"
	"flag"
	"fmt"
	"image/jpeg"
	"log"
	"math/rand"
	"os"
	"sync/atomic"
	"time"
)

const version = "1.1.1"

const tcpPort = 8765

func main() {
	var (
		port    = flag.Int("port", tcpPort, "porta TCP para o celular")
		fps     = flag.Int("fps", 30, "quadros por segundo alvo")
		quality = flag.Int("quality", 60, "qualidade JPEG (25-90)")
		width   = flag.Int("width", 1280, "largura do vídeo enviado (0 = nativo)")
		pin     = flag.String("pin", "", "PIN fixo de pareamento (vazio = aleatório)")
		showVer = flag.Bool("version", false, "mostrar versão e sair")
	)
	flag.Parse()

	if *showVer {
		fmt.Printf("VR Mobile Bridge (PC) v%s\n", version)
		return
	}

	log.SetFlags(log.Ltime)
	setupLogFile()

	// uma instância só: se o app já está aberto, traz aquela janela e sai
	if !claimSingleInstance() {
		log.Printf("instância já em execução; apenas trouxe a janela para frente")
		return
	}
	defer releaseInstance()
	log.Printf("VR Mobile Bridge (PC) v%s", version)

	if *pin == "" {
		*pin = fmt.Sprintf("%04d", rand.Intn(10000))
	}

	cap, err := NewCapturer()
	if err != nil {
		messageBox("Não foi possível capturar a tela.\n\n"+err.Error(),
			"VR Mobile Bridge")
		log.Printf("erro na captura: %v", err)
		os.Exit(1)
	}
	defer cap.Close()
	cw, ch := cap.Size()

	srv, err := NewServer(fmt.Sprintf("0.0.0.0:%d", *port), *pin)
	if err != nil {
		messageBox(fmt.Sprintf("Não foi possível abrir a porta %d.\n\n"+
			"Ela está em uso por outro programa.\n\n"+
			"• Se o VR Mobile Bridge já está aberto, use a janela que já existe.\n"+
			"• Se for outro programa, feche-o ou abra com:  VRMobileBridge.exe -port %d\n"+
			"  (nesse caso o celular precisa usar a mesma porta).", *port, *port+1),
			"VR Mobile Bridge")
		log.Printf("erro na porta: %v", err)
		os.Exit(1)
	}
	srv.fps.Store(int32(*fps))
	srv.quality.Store(int32(*quality))
	srv.width.Store(int32(*width))
	go srv.Accept()

	var stop atomic.Bool
	go captureLoop(cap, srv, &stop)

	// janela nativa: bloqueia até o usuário fechar
	guiRun(srv, version, cw, ch, &stop)

	stop.Store(true)
	srv.Stop()
	log.Printf("encerrado")
}

// captureLoop captura, comprime e transmite. Só gasta CPU quando há celular conectado.
var noCapture = os.Getenv("VRMB_NOCAP") != ""

func captureLoop(cap *Capturer, srv *Server, stop *atomic.Bool) {
	var (
		buf     bytes.Buffer
		frames  int
		bytesIn int
		t0      = time.Now()
	)
	for !stop.Load() {
		target := int(srv.fps.Load())
		if target < 5 {
			target = 5
		}
		interval := time.Second / time.Duration(target)
		start := time.Now()

		if srv.Clients() == 0 {
			time.Sleep(120 * time.Millisecond)
			frames, bytesIn, t0 = 0, 0, time.Now()
			srv.UpdateFPS(0, 0)
			continue
		}

		if noCapture {
			// modo de diagnóstico: não captura a tela (também serve para
			// máquinas onde o BitBlt não funciona, ex.: sessão RDP antiga)
			time.Sleep(interval)
			continue
		}
		img := cap.Grab()
		img = Downscale(img, int(srv.width.Load()))

		buf.Reset()
		q := int(srv.quality.Load())
		if q < 20 {
			q = 20
		}
		if q > 95 {
			q = 95
		}
		if err := jpeg.Encode(&buf, img, &jpeg.Options{Quality: q}); err != nil {
			continue
		}
		frame := make([]byte, buf.Len())
		copy(frame, buf.Bytes())
		srv.Broadcast(frame)

		frames++
		bytesIn += len(frame)
		if el := time.Since(t0); el >= time.Second {
			srv.UpdateFPS(float64(frames)/el.Seconds(),
				float64(bytesIn)*8/1000/el.Seconds())
			frames, bytesIn, t0 = 0, 0, time.Now()
		}

		if sleep := interval - time.Since(start); sleep > 0 {
			time.Sleep(sleep)
		}
	}
}

// setupLogFile duplica os logs em arquivo — o .exe roda sem console.
func setupLogFile() {
	dir, err := os.UserConfigDir()
	if err != nil {
		return
	}
	dir = dir + string(os.PathSeparator) + "VRMobileBridge"
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return
	}
	f, err := os.OpenFile(dir+string(os.PathSeparator)+"log.txt",
		os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		return
	}
	log.SetOutput(multiWriter{os.Stdout, f})
}

type multiWriter struct{ a, b *os.File }

func (m multiWriter) Write(p []byte) (int, error) {
	_, _ = m.a.Write(p)
	return m.b.Write(p)
}
