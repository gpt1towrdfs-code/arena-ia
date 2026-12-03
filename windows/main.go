//go:build windows

// VR Mobile Bridge — app de PC (Windows)
//
// Função: capturar a imagem do PC e transmitir para o celular em VR,
// recebendo de volta pose de cabeça, mãos e comandos.
//
// Uso:
//
//	VRMobileBridge.exe                 (abre o painel no navegador)
//	VRMobileBridge.exe -fps 30 -quality 60 -width 1280
//	VRMobileBridge.exe -no-browser
package main

import (
	"bytes"
	"flag"
	"fmt"
	"image/jpeg"
	"log"
	"math/rand"
	"os"
	"os/exec"
	"os/signal"
	"sync/atomic"
	"time"
)

const version = "1.0.0"

func main() {
	var (
		port      = flag.Int("port", 8765, "porta TCP para o celular")
		webPort   = flag.Int("web", 8730, "porta do painel de controle")
		fps       = flag.Int("fps", 30, "quadros por segundo alvo")
		quality   = flag.Int("quality", 60, "qualidade JPEG (30-90)")
		width     = flag.Int("width", 1280, "largura do vídeo enviado (0 = nativo)")
		pin       = flag.String("pin", "", "PIN fixo de pareamento (vazio = aleatório)")
		noBrowser = flag.Bool("no-browser", false, "não abrir o painel automaticamente")
		showVer   = flag.Bool("version", false, "mostrar versão")
	)
	flag.Parse()

	if *showVer {
		fmt.Printf("VR Mobile Bridge (PC) v%s\n", version)
		return
	}

	log.SetFlags(log.Ltime)
	setupLogFile()
	log.Printf("VR Mobile Bridge (PC) v%s", version)

	if *pin == "" {
		*pin = fmt.Sprintf("%04d", rand.Intn(10000))
	}

	cap, err := NewCapturer()
	if err != nil {
		fatal("não foi possível inicializar a captura de tela: %v", err)
	}
	defer cap.Close()
	cw, ch := cap.Size()
	log.Printf("tela detectada: %dx%d", cw, ch)

	srv, err := NewServer(fmt.Sprintf("0.0.0.0:%d", *port), *pin)
	if err != nil {
		fatal("não foi possível abrir a porta %d: %v", *port, err)
	}
	srv.fps.Store(int32(*fps))
	srv.quality.Store(int32(*quality))
	srv.width.Store(int32(*width))
	go srv.Accept()

	log.Printf("pareamento: PIN %s  |  porta %d", srv.PIN(), *port)

	var stop atomic.Bool
	go captureLoop(cap, srv, &stop)

	ui := NewUI(srv, version, cw, ch, &stop)
	url := fmt.Sprintf("http://127.0.0.1:%d/", *webPort)
	go func() {
		if err := ui.Serve(*webPort); err != nil {
			log.Printf("painel web encerrado: %v", err)
		}
	}()
	if !*noBrowser {
		time.Sleep(300 * time.Millisecond)
		openBrowser(url)
	}
	log.Printf("painel: %s", url)

	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt)
	<-sig
	stop.Store(true)
	srv.Stop()
	log.Printf("encerrado")
}

// captureLoop captura, comprime e transmite. Só gasta CPU quando há celular conectado.
func captureLoop(cap *Capturer, srv *Server, stop *atomic.Bool) {
	var (
		buf     bytes.Buffer
		frames  int
		bytesIn int
		t0      = time.Now()
		lastFPS = 30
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
			lastFPS = target
			frames, bytesIn, t0 = 0, 0, time.Now()
			srv.UpdateFPS(0, 0)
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
			log.Printf("erro ao comprimir frame: %v", err)
			continue
		}
		frame := make([]byte, buf.Len())
		copy(frame, buf.Bytes())
		srv.Broadcast(frame)

		frames++
		bytesIn += len(frame)
		if el := time.Since(t0); el >= time.Second {
			fpsNow := float64(frames) / el.Seconds()
			kbps := float64(bytesIn) * 8 / 1000 / el.Seconds()
			srv.UpdateFPS(fpsNow, kbps)
			lastFPS = int(fpsNow)
			frames, bytesIn, t0 = 0, 0, time.Now()
		}
		_ = lastFPS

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

func openBrowser(url string) {
	_ = exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start()
}

func fatal(format string, args ...any) {
	log.Printf(format, args...)
	os.Exit(1)
}
