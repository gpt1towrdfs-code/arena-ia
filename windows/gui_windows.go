//go:build windows

// Interface nativa do app de PC — janela Win32 desenhada com GDI.
//
// Escolha de projeto: NÃO usamos controles filhos (BUTTON/EDIT/STATIC). Uma janela
// única, pintada em WM_PAINT, com os cliques resolvidos por retângulos. Isso evita
// toda a classe de problemas de criação/sincronização de controles, mantém o .exe
// pequeno e é rápido até em máquinas antigas.
package main

import (
	"fmt"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
	"unsafe"
)

var (
	procRegisterClassExW    = user32.NewProc("RegisterClassExW")
	procCreateWindowExW     = user32.NewProc("CreateWindowExW")
	procDefWindowProcW      = user32.NewProc("DefWindowProcW")
	procShowWindow          = user32.NewProc("ShowWindow")
	procUpdateWindow        = user32.NewProc("UpdateWindow")
	procGetMessageW         = user32.NewProc("GetMessageW")
	procTranslateMessage    = user32.NewProc("TranslateMessage")
	procDispatchMessageW    = user32.NewProc("DispatchMessageW")
	procPostQuitMessage     = user32.NewProc("PostQuitMessage")
	procSendMessageW        = user32.NewProc("SendMessageW")
	procSetTimer            = user32.NewProc("SetTimer")
	procKillTimer           = user32.NewProc("KillTimer")
	procGetModuleHandleW    = kernel32.NewProc("GetModuleHandleW")
	procLoadCursorW         = user32.NewProc("LoadCursorW")
	procLoadIconW           = user32.NewProc("LoadIconW")
	procDestroyWindow       = user32.NewProc("DestroyWindow")
	procSetForegroundWindow = user32.NewProc("SetForegroundWindow")
	procPostMessageW        = user32.NewProc("PostMessageW")
	procInvalidateRect      = user32.NewProc("InvalidateRect")
	procMessageBoxW         = user32.NewProc("MessageBoxW")
	procBeginPaint          = user32.NewProc("BeginPaint")
	procEndPaint            = user32.NewProc("EndPaint")
	procGetClientRect       = user32.NewProc("GetClientRect")
	procDrawTextW           = user32.NewProc("DrawTextW")
	procSetCursor           = user32.NewProc("SetCursor")

	procCreateSolidBrush = gdi32.NewProc("CreateSolidBrush")
	procSetTextColor     = gdi32.NewProc("SetTextColor")
	procSetBkMode        = gdi32.NewProc("SetBkMode")
	procRectangle        = gdi32.NewProc("Rectangle")
	procRoundRect        = gdi32.NewProc("RoundRect")
	procGetStockObject   = gdi32.NewProc("GetStockObject")
	procClientToScreen   = user32.NewProc("ClientToScreen")
	procSetBkColor       = gdi32.NewProc("SetBkColor")
)

var kernel32 = syscall.NewLazyDLL("kernel32.dll")

const (
	wsOverlappedWindow = 0x00CF0000
	wsVisible          = 0x10000000

	swShow = 5

	wmDestroy     = 0x0002
	wmPaint       = 0x000F
	wmClose       = 0x0010
	wmTimer       = 0x0113
	wmMouseMove   = 0x0200
	wmLButtonDown = 0x0201
	wmLButtonUp   = 0x0202
	wmSetCursor   = 0x0020
	wmKeyDown     = 0x0100
	vkUp          = 0x26
	vkDown        = 0x28

	idcArrow       = 32512
	idiApplication = 32512
	idTimer        = 1
	wmUser         = 0x0400

	// GDI
	defaultGuiFont = 17 // GetStockObject(DEFAULT_GUI_FONT)
	systemFont     = 13 // GetStockObject(SYSTEM_FONT) — maior, em negrito
	transparent    = 1

	// DrawText
	dtLeft       = 0x0000
	dtCenter     = 0x0001
	dtVCenter    = 0x0004
	dtSingleLine = 0x0020
	dtNoPrefix   = 0x0800
	dtWordBreak  = 0x0010
)

// ---- estruturas Win32 -------------------------------------------------
type wndClassExW struct {
	cbSize        uint32
	style         uint32
	lpfnWndProc   uintptr
	cbClsExtra    int32
	cbWndExtra    int32
	hInstance     uintptr
	hIcon         uintptr
	hCursor       uintptr
	hbrBackground uintptr
	lpszMenuName  *uint16
	lpszClassName *uint16
	hIconSm       uintptr
}

type msgT struct {
	hwnd     uintptr
	message  uint32
	wParam   uintptr
	lParam   uintptr
	time     uint32
	ptX      int32
	ptY      int32
	lPrivate uint32
}

type rectT struct {
	left, top, right, bottom int32
}

type paintStruct struct {
	hdc         uintptr
	fErase      int32
	rcPaint     rectT
	fRestore    int32
	fIncUpdate  int32
	rgbReserved [32]byte
}

func utf16ptr(s string) *uint16 {
	p, err := syscall.UTF16PtrFromString(s)
	if err != nil {
		return nil
	}
	return p
}

func rgb(r, g, b uint32) uintptr { return uintptr(r | g<<8 | b<<16) }

// ---- estado da UI -----------------------------------------------------
type hitArea struct {
	r      rectT
	action func()
}

type guiState struct {
	srv     *Server
	version string
	scrW    int
	scrH    int
	logs    []string

	badge   string
	pin     string
	ipLine  string
	port    string
	usbLine string
	stats   string
	fps     int32
	quality int32
	width   int32
	mouse   bool

	areas []hitArea
}

var (
	g        guiState
	hwndMain uintptr
	guiStop  *atomic.Bool
	guiReady int32
	guiClose int32
	usbOn    int32

	ipCache    atomic.Value // string — atualizado em segundo plano
	logMu      sync.Mutex
	logPending []string
)

// guiRun abre a janela e entra no laço de mensagens (bloqueia até fechar).
func guiRun(srv *Server, version string, screenW, screenH int, stop *atomic.Bool) {
	// O laço de mensagens do Windows pertence a UMA thread: sem prender a
	// goroutine aqui, o Go pode migrá-la e as mensagens (WM_PAINT, WM_TIMER,
	// mensagens postadas) deixam de chegar à janela.
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()

	g.srv = srv
	g.version = version
	g.scrW = screenW
	g.scrH = screenH
	guiStop = stop

	hInst, _, _ := procGetModuleHandleW.Call(0)
	className := utf16ptr("VRMobileBridgeWnd")

	var wc wndClassExW
	wc.cbSize = uint32(unsafe.Sizeof(wc))
	wc.style = 0x0002 | 0x0001
	wc.lpfnWndProc = syscall.NewCallback(wndProc)
	wc.hInstance = hInst
	wc.hCursor, _, _ = procLoadCursorW.Call(0, idcArrow)
	wc.hIcon, _, _ = procLoadIconW.Call(hInst, 1)
	if wc.hIcon == 0 {
		wc.hIcon, _, _ = procLoadIconW.Call(0, idiApplication)
	}
	wc.hbrBackground, _, _ = procCreateSolidBrush.Call(rgb(15, 19, 26))
	wc.lpszClassName = className
	procRegisterClassExW.Call(uintptr(unsafe.Pointer(&wc)))

	title := fmt.Sprintf("VR Mobile Bridge  —  PC  v%s", version)
	hwndMain, _, _ = procCreateWindowExW.Call(
		0,
		uintptr(unsafe.Pointer(className)),
		uintptr(unsafe.Pointer(utf16ptr(title))),
		uintptr(wsOverlappedWindow|wsVisible),
		240, 120, 660, 700,
		0, 0, hInst, 0)
	if hwndMain == 0 {
		messageBox("Não foi possível criar a janela.", "VR Mobile Bridge")
		return
	}

	srv.OnEvent = addLog
	addLog(fmt.Sprintf("Tela detectada: %dx%d", screenW, screenH))
	addLog("Aguardando conexão do celular (Wi-Fi ou USB).")

	uiSnapBox.Store(buildSnap(srv))
	procShowWindow.Call(hwndMain, swShow)
	procUpdateWindow.Call(hwndMain)

	// IPs: uma consulta em segundo plano, repetida a cada 15 s
	refreshIPs()
	go func() {
		t := time.NewTicker(15 * time.Second)
		defer t.Stop()
		for range t.C {
			if atomic.LoadInt32(&guiClose) == 1 {
				return
			}
			refreshIPs()
		}
	}()

	// atualiza a tela 4x por segundo; o trabalho gráfico fica na thread da UI
	procSetTimer.Call(hwndMain, idTimer, 250, 0)
	go func() {
		t := time.NewTicker(400 * time.Millisecond)
		defer t.Stop()
		for range t.C {
			if atomic.LoadInt32(&guiClose) == 1 {
				return
			}
			uiSnapBox.Store(buildSnap(srv))
			procPostMessageW.Call(hwndMain, wmUser+2, 0, 0)
		}
	}()
	atomic.StoreInt32(&guiReady, 1)
	procPostMessageW.Call(hwndMain, wmUser+4, 0, 0)

	// gancho interno de teste: clica em um dos botões via mouse_event do próprio
	// Windows, para validar o caminho de clique sem depender do ambiente X.
	if os.Getenv("VRMB_UITEST") != "" {
		go func() {
			time.Sleep(2500 * time.Millisecond)
			clickClient(400, 92) // "Novo PIN"
			time.Sleep(700 * time.Millisecond)
			clickClient(40, 338) // caixa "cabeça controla o mouse"
			time.Sleep(500 * time.Millisecond)
			addLog("UITEST: concluído")
		}()
	}

	var msg msgT
	for {
		r, _, _ := procGetMessageW.Call(uintptr(unsafe.Pointer(&msg)), 0, 0, 0)
		if int32(r) <= 0 {
			break
		}
		procTranslateMessage.Call(uintptr(unsafe.Pointer(&msg)))
		procDispatchMessageW.Call(uintptr(unsafe.Pointer(&msg)))
	}
}

// ---- log --------------------------------------------------------------
func addLog(line string) {
	logMu.Lock()
	logPending = append(logPending, time.Now().Format("15:04:05")+"  "+line)
	logMu.Unlock()
	// a janela se atualiza sozinha a cada 400 ms; não há chamada entre threads
}

func drainLog() []string {
	logMu.Lock()
	defer logMu.Unlock()
	if len(logPending) > 0 {
		g.logs = append(g.logs, logPending...)
		logPending = nil
	}
	if len(g.logs) > 7 {
		g.logs = g.logs[len(g.logs)-7:]
	}
	out := make([]string, len(g.logs))
	copy(out, g.logs)
	return out
}

// ---- retrato da interface --------------------------------------------
// Tudo que a janela mostra é calculado FORA da thread de desenho e guardado
// pronto aqui. O WM_PAINT só lê este valor: nada de locks, rede ou chamadas ao
// servidor durante a pintura.
type uiSnap struct {
	badge     string
	badgeOn   bool
	pin       string
	ip        string
	usb       string
	usbOn     bool
	fpsV      int32
	qualV     int32
	widthV    int32
	mouse     bool
	statsLine string
	logs      []string
}

var uiSnapBox atomic.Value

func buildSnap(s *Server) uiSnap {
	var v uiSnap
	v.pin = s.PIN()
	n := s.Clients()
	if n > 0 {
		v.badge = fmt.Sprintf("%d celular(es) conectado(s)", n)
		v.badgeOn = true
	} else {
		v.badge = "aguardando celular"
	}
	v.ip = ipLine()
	v.usbOn = atomic.LoadInt32(&usbOn) == 1
	if v.usbOn {
		v.usb = "ativo — use 127.0.0.1 no celular"
	} else {
		v.usb = "não configurado"
	}
	v.fpsV = s.fps.Load()
	v.qualV = s.quality.Load()
	v.widthV = s.width.Load()
	v.mouse = s.mouse.Load()
	st := s.stats.snapshot()
	v.statsLine = fmt.Sprintf("FPS %.1f   ·   %d kb/s   ·   %d quadros   ·   %d descartados",
		toF(st["fps"]), toI(st["kbps"]), toI(st["frames"]), toI(st["dropped"]))
	v.logs = drainLog()
	return v
}

// ---- pintura ----------------------------------------------------------
func wndProc(hwnd uintptr, msg uint32, wParam, lParam uintptr) uintptr {
	switch msg {
	case wmPaint:
		paint(hwnd)
		return 0

	case wmTimer, wmUser + 2:
		if g.srv != nil {
			uiSnapBox.Store(buildSnap(g.srv))
		}
		redrawNow(hwnd)
		return 0

	case wmUser + 4:
		// traz a janela para frente sem bloquear a thread se o sistema recusar
		procSetForegroundWindow.Call(hwnd)
		return 0

	case wmUser + 1:
		redrawNow(hwnd)
		return 0

	case wmLButtonDown:
		x := int32(lParam & 0xFFFF)
		y := int32((lParam >> 16) & 0xFFFF)
		for _, a := range g.areas {
			if x >= a.r.left && x <= a.r.right && y >= a.r.top && y <= a.r.bottom && a.action != nil {
				a.action()
				break
			}
		}
		procInvalidateRect.Call(hwnd, 0, 0)
		return 0

	case wmKeyDown:
		// atalhos de teclado: rede de segurança caso o clique do mouse não chegue
		switch wParam {
		case vkEscape:
			procDestroyWindow.Call(hwnd)
			return 0
		case 'N':
			p := g.srv.NewPIN()
			addLog("Novo PIN gerado: " + p)
		case 'U':
			go setupUsb()
		case 'W', vkUp:
			g.srv.fps.Store(clamp32(g.srv.fps.Load()+5, 5, 60))
		case 'S', vkDown:
			g.srv.fps.Store(clamp32(g.srv.fps.Load()-5, 5, 60))
		case 'M':
			g.srv.mouse.Store(!g.srv.mouse.Load())
		case 'L':
			openLogFolder()
		}
		procInvalidateRect.Call(hwnd, 0, 0)
		return 0

	case wmClose:
		procDestroyWindow.Call(hwnd)
		return 0

	case wmDestroy:
		atomic.StoreInt32(&guiClose, 1)
		guiStop.Store(true)
		if g.srv != nil {
			g.srv.Stop()
		}
		procKillTimer.Call(hwnd, idTimer)
		procPostQuitMessage.Call(0)
		return 0
	}
	r, _, _ := procDefWindowProcW.Call(hwnd, uintptr(msg), wParam, lParam)
	return r
}

// buffer de pintura reaproveitado entre frames (evita piscar e reduz o número
// de operações no DC da janela — que é o recurso mais caro)
var (
	bufDC      uintptr
	bufBitmap  uintptr
	bufW, bufH int
)

func ensureBuffer(hdc uintptr, w, h int) uintptr {
	if bufDC != 0 && bufW == w && bufH == h {
		return bufDC
	}
	if bufDC != 0 {
		procDeleteDC.Call(bufDC)
		bufDC = 0
	}
	if bufBitmap != 0 {
		procDeleteObject.Call(bufBitmap)
		bufBitmap = 0
	}
	bufDC, _, _ = procCreateCompatibleDC.Call(hdc)
	bufBitmap, _, _ = procCreateCompatibleBmp.Call(hdc, uintptr(w), uintptr(h))
	procSelectObject.Call(bufDC, bufBitmap)
	bufW, bufH = w, h
	return bufDC
}

var paintCount int64

// repinta agora, direto no DC da janela. Não usa a região de invalidação do
// sistema (WM_PAINT), que em alguns ambientes deixa de chegar — desenhar no DC
// é determinístico e simples.
func redrawNow(hwnd uintptr) {
	hdc, _, _ := procGetDC.Call(hwnd)
	if hdc == 0 {
		return
	}
	render(hwnd, hdc)
	procReleaseDC.Call(hwnd, hdc)
}

func paint(hwnd uintptr) {
	var ps paintStruct
	winDC, _, _ := procBeginPaint.Call(hwnd, uintptr(unsafe.Pointer(&ps)))
	if winDC == 0 {
		return
	}
	render(hwnd, winDC)
	procEndPaint.Call(hwnd, uintptr(unsafe.Pointer(&ps)))
}

func render(hwnd uintptr, winDC uintptr) {
	atomic.AddInt64(&paintCount, 1)

	var cr rectT
	procGetClientRect.Call(hwnd, uintptr(unsafe.Pointer(&cr)))
	W := int(cr.right)
	H := int(cr.bottom)
	if W <= 0 || H <= 0 {
		return
	}

	// desenha tudo no DC de memória e copia de uma vez só
	hdc := ensureBuffer(winDC, W, H)
	if hdc == 0 {
		hdc = winDC
	}
	defer func() {
		if hdc != winDC {
			procBitBlt.Call(winDC, 0, 0, uintptr(W), uintptr(H), hdc, 0, 0, srcCopy)
		}
	}()

	g.areas = g.areas[:0]
	font := stockFont(defaultGuiFont)
	oldFont, _, _ := procSelectObject.Call(hdc, font)
	defer procSelectObject.Call(hdc, oldFont)
	procSetBkMode.Call(hdc, transparent)

	// fundo
	fill(hdc, 0, 0, W, H, rgb(15, 19, 26))

	// cabeçalho
	text(hdc, "VR Mobile Bridge", 18, 14, 400, 22, rgb(232, 238, 247), dtLeft)
	text(hdc, "Ponte de imagem para o celular · pareamento por PIN ou cabo USB",
		18, 36, 600, 18, rgb(120, 140, 165), dtLeft)

	snap, _ := uiSnapBox.Load().(uiSnap)

	// ---- cartão de conexão ----
	card(hdc, 14, 64, W-28, 128)
	badgeColor := rgb(255, 176, 32)
	if snap.badgeOn {
		badgeColor = rgb(37, 208, 125)
	}
	dot(hdc, 32, 84, badgeColor)
	text(hdc, snap.badge, 46, 74, 300, 22, rgb(232, 238, 247), dtLeft)

	text(hdc, "PIN", 32, 106, 40, 20, rgb(140, 160, 185), dtLeft)
	bigFont := stockFont(systemFont)
	old2, _, _ := procSelectObject.Call(hdc, bigFont)
	text(hdc, snap.pin, 76, 100, 220, 40, rgb(255, 255, 255), dtLeft)
	procSelectObject.Call(hdc, old2)

	text(hdc, "IP na rede", 32, 146, 80, 20, rgb(140, 160, 185), dtLeft)
	text(hdc, snap.ip, 120, 146, 300, 20, rgb(232, 238, 247), dtLeft)
	text(hdc, "Porta TCP", 32, 168, 80, 20, rgb(140, 160, 185), dtLeft)
	text(hdc, fmt.Sprintf("%d", tcpPort), 120, 168, 120, 20, rgb(232, 238, 247), dtLeft)

	button(hdc, "Novo PIN", W-330, 76, 140, 32, false, func() {
		p := g.srv.NewPIN()
		addLog("Novo PIN gerado: " + p)
	})
	button(hdc, "Sair", W-180, 76, 140, 32, false, func() {
		procDestroyWindow.Call(hwndMain)
	})

	// ---- USB ----
	y := 204
	section(hdc, "CONEXÃO POR CABO USB", 18, y, W-36)
	y += 26
	usbColor := rgb(140, 160, 185)
	if snap.usbOn {
		usbColor = rgb(37, 208, 125)
	}
	dot(hdc, 34, y+10, usbColor)
	text(hdc, snap.usb, 48, y, 340, 20, rgb(232, 238, 247), dtLeft)
	button(hdc, "Ativar USB (adb reverse)", W-260, y-6, 230, 30, true, func() {
		go setupUsb()
	})
	text(hdc, "Cabo plugado + Depuração USB ligada: o celular conecta em 127.0.0.1 (sem gastar Wi-Fi).",
		32, y+30, W-60, 18, rgb(120, 140, 165), dtLeft)
	text(hdc, "Sem adb? Ligue \"Compartilhamento de rede por USB\" e use o IP 192.168.42.x mostrado acima.",
		32, y+48, W-60, 18, rgb(120, 140, 165), dtLeft)

	// ---- desempenho ----
	y = 300
	section(hdc, "DESEMPENHO", 18, y, W-36)
	y += 26
	fps := snap.fpsV
	qual := snap.qualV
	width := snap.widthV

	text(hdc, "FPS", 32, y+4, 34, 20, rgb(140, 160, 185), dtLeft)
	stepper(hdc, 68, y-2, fmt.Sprintf("%d", fps),
		func() { g.srv.fps.Store(clamp32(g.srv.fps.Load()-5, 5, 60)) },
		func() { g.srv.fps.Store(clamp32(g.srv.fps.Load()+5, 5, 60)) })

	text(hdc, "Qualidade", 196, y+4, 76, 20, rgb(140, 160, 185), dtLeft)
	stepper(hdc, 272, y-2, fmt.Sprintf("%d", qual),
		func() { g.srv.quality.Store(clamp32(g.srv.quality.Load()-5, 25, 90)) },
		func() { g.srv.quality.Store(clamp32(g.srv.quality.Load()+5, 25, 90)) })

	text(hdc, "Largura", 396, y+4, 62, 20, rgb(140, 160, 185), dtLeft)
	stepperWide(hdc, 458, y-2, fmt.Sprintf("%d", width),
		func() { g.srv.width.Store(clamp32(g.srv.width.Load()-160, 640, 2560)) },
		func() { g.srv.width.Store(clamp32(g.srv.width.Load()+160, 640, 2560)) })

	y += 34
	// caixa de seleção "cabeça controla o mouse"
	box := rectT{32, int32(y - 2), 32 + 16, int32(y + 14)}
	fillRect(hdc, box, rgb(61, 139, 255))
	if !snap.mouse {
		fillRect(hdc, box, rgb(40, 50, 65))
	}
	if snap.mouse {
		text(hdc, "✓", 33, y-2, 16, 16, rgb(255, 255, 255), dtCenter)
	}
	g.areas = append(g.areas, hitArea{r: rectT{28, int32(y - 6), 420, int32(y + 20)}, action: func() {
		g.srv.mouse.Store(!g.srv.mouse.Load())
	}})
	text(hdc, "Cabeça/mão do celular controla o mouse do PC", 56, y-2, 380, 20,
		rgb(232, 238, 247), dtLeft)

	button(hdc, "Abrir pasta do log", W-200, y-6, 170, 30, false, openLogFolder)

	// ---- estatísticas ----
	y += 30
	text(hdc, snap.statsLine, 32, y, W-64, 20, rgb(140, 160, 185), dtLeft)

	text(hdc, "Atalhos: N novo PIN · U USB · M mouse do PC · W/S FPS · L log · Esc sair",
		32, y+18, W-64, 18, rgb(90, 105, 125), dtLeft)

	// ---- log ----
	y += 40
	logBox := rectT{18, int32(y), int32(W - 18), int32(H - 14)}
	fillRect(hdc, logBox, rgb(8, 12, 18))
	ly := y + 6
	for _, line := range snap.logs {
		text(hdc, line, 26, ly, W-52, 18, rgb(150, 170, 195), dtLeft)
		ly += 18
	}
	if len(snap.logs) == 0 {
		text(hdc, "sem eventos ainda", 26, ly, W-52, 18, rgb(90, 105, 125), dtLeft)
	}
}

// ---- primitivas de desenho -------------------------------------------
func fill(hdc uintptr, x, y, w, h int, color uintptr) {
	br, _, _ := procCreateSolidBrush.Call(color)
	old, _, _ := procSelectObject.Call(hdc, br)
	procSetBkColor.Call(hdc, color)
	procRectangle.Call(hdc, uintptr(x), uintptr(y), uintptr(x+w+1), uintptr(y+h+1))
	procSelectObject.Call(hdc, old)
	procDeleteObject.Call(br)
}

func fillRect(hdc uintptr, r rectT, color uintptr) {
	fill(hdc, int(r.left), int(r.top), int(r.right-r.left), int(r.bottom-r.top), color)
}

func stockFont(which uintptr) uintptr {
	f, _, _ := procGetStockObject.Call(which)
	return f
}

func text(hdc uintptr, s string, x, y, w, h int, color uintptr, align uint32) {
	p := utf16ptr(s)
	if p == nil {
		return
	}
	procSetTextColor.Call(hdc, color)
	r := rectT{int32(x), int32(y), int32(x + w), int32(y + h)}
	flags := uintptr(align | dtVCenter | dtSingleLine | dtNoPrefix)
	procDrawTextW.Call(hdc, uintptr(unsafe.Pointer(p)), uintptr(len([]rune(s))),
		uintptr(unsafe.Pointer(&r)), flags)
}

func dot(hdc uintptr, cx, cy int, color uintptr) {
	fill(hdc, cx, cy, 8, 8, color)
}

func card(hdc uintptr, x, y, w, h int) {
	br, _, _ := procCreateSolidBrush.Call(rgb(20, 28, 40))
	old, _, _ := procSelectObject.Call(hdc, br)
	pen, _, _ := procCreateSolidBrush.Call(rgb(34, 48, 63))
	_ = pen
	procRoundRect.Call(hdc, uintptr(x), uintptr(y), uintptr(x+w), uintptr(y+h), 14, 14)
	procSelectObject.Call(hdc, old)
	procDeleteObject.Call(br)
}

func section(hdc uintptr, title string, x, y, w int) {
	text(hdc, title, x, y, w, 18, rgb(120, 145, 175), dtLeft)
	fill(hdc, x, y+20, w, 1, rgb(32, 44, 58))
}

// button desenha um botão e registra a área clicável.
func button(hdc uintptr, label string, x, y, w, h int, primary bool, action func()) {
	bg := rgb(32, 42, 58)
	fg := rgb(232, 238, 247)
	if primary {
		bg = rgb(30, 110, 72)
	}
	r := rectT{int32(x), int32(y), int32(x + w), int32(y + h)}
	fillRect(hdc, r, bg)
	text(hdc, label, x, y, w, h, fg, dtCenter)
	g.areas = append(g.areas, hitArea{r: r, action: action})
}

func stepper(hdc uintptr, x, y int, value string, dec, inc func()) {
	button(hdc, "−", x, y, 28, 26, false, dec)
	text(hdc, value, x+28, y, 44, 26, rgb(232, 238, 247), dtCenter)
	button(hdc, "+", x+72, y, 28, 26, false, inc)
}

func stepperWide(hdc uintptr, x, y int, value string, dec, inc func()) {
	button(hdc, "−", x, y, 28, 26, false, dec)
	text(hdc, value, x+28, y, 56, 26, rgb(232, 238, 247), dtCenter)
	button(hdc, "+", x+84, y, 28, 26, false, inc)
}

// clickClient injeta um clique em coordenadas de cliente da janela principal.
func clickClient(cx, cy int) {
	var pt struct{ x, y int32 }
	pt.x, pt.y = int32(cx), int32(cy)
	procClientToScreen.Call(hwndMain, uintptr(unsafe.Pointer(&pt)))
	sw, _, _ := procGetSystemMetrics.Call(0)
	sh, _, _ := procGetSystemMetrics.Call(1)
	ax := uintptr(int32(pt.x) * 65535 / int32(sw))
	ay := uintptr(int32(pt.y) * 65535 / int32(sh))
	procMouseEvent.Call(mouseEventMove|0x8000 /* MOUSEEVENTF_ABSOLUTE */, ax, ay, 0, 0)
	time.Sleep(120 * time.Millisecond)
	LeftDown()
	time.Sleep(90 * time.Millisecond)
	LeftUp()
}

// ---- auxiliares -------------------------------------------------------
func clamp32(v, lo, hi int32) int32 {
	if v < lo {
		return lo
	}
	if v > hi {
		return hi
	}
	return v
}

func toF(v any) float64 {
	if f, ok := v.(float64); ok {
		return f
	}
	return 0
}

func toI(v any) int64 {
	switch x := v.(type) {
	case float64:
		return int64(x)
	case int64:
		return x
	case int:
		return int64(x)
	}
	return 0
}

// ipLine devolve a linha de IPs já formatada, sem tocar na rede:
// enumerar interfaces dentro do WM_PAINT travou a interface em teste.
func ipLine() string {
	if v := ipCache.Load(); v != nil {
		return v.(string)
	}
	return "consultando…"
}

func refreshIPs() {
	var wifi, usb []string
	for _, ip := range localIPs() {
		if isUsbTetherIP(ip) {
			usb = append(usb, ip)
		} else {
			wifi = append(wifi, ip)
		}
	}
	line := strings.Join(wifi, "  ·  ")
	if line == "" {
		line = "sem Wi-Fi detectado"
	}
	if len(usb) > 0 {
		line += "   |   USB: " + strings.Join(usb, ", ")
	}
	ipCache.Store(line)
}

// localIPs lista os IPv4 úteis da máquina.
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

// isUsbTetherIP reconhece a faixa típica do compartilhamento de rede por USB (RNDIS).
func isUsbTetherIP(ip string) bool {
	return strings.HasPrefix(ip, "192.168.42.") ||
		strings.HasPrefix(ip, "192.168.137.") ||
		strings.HasPrefix(ip, "10.42.")
}

// ---- USB --------------------------------------------------------------
func setupUsb() {
	atomic.StoreInt32(&usbOn, 0)
	addLog("USB: procurando adb…")
	adb := findAdb()
	if adb == "" {
		addLog("USB: adb.exe não encontrado.")
		addLog("USB: ligue o compartilhamento de rede por USB e use o IP 192.168.42.x.")
		return
	}
	addLog("USB: usando " + adb)
	out, err := runCmd(adb, "devices")
	if err != nil {
		addLog("USB: falha ao executar adb: " + err.Error())
		return
	}
	if !strings.Contains(out, "\tdevice") {
		addLog("USB: nenhum celular autorizado (aceite a depuração USB no aparelho).")
		return
	}
	if _, err := runCmd(adb, "reverse", "tcp:8765", "tcp:8765"); err != nil {
		addLog("USB: falha no adb reverse: " + err.Error())
		return
	}
	atomic.StoreInt32(&usbOn, 1)
	addLog("USB: pronto — no celular use 127.0.0.1 na porta 8765.")
}

func findAdb() string {
	if exe, err := os.Executable(); err == nil {
		cand := filepath.Join(filepath.Dir(exe), "adb.exe")
		if _, err := os.Stat(cand); err == nil {
			return cand
		}
	}
	if p, err := exec.LookPath("adb.exe"); err == nil {
		return p
	}
	if p, err := exec.LookPath("adb"); err == nil {
		return p
	}
	home, _ := os.UserHomeDir()
	cands := []string{
		filepath.Join(home, "AppData", "Local", "Android", "Sdk", "platform-tools", "adb.exe"),
		filepath.Join(os.Getenv("LOCALAPPDATA"), "Android", "Sdk", "platform-tools", "adb.exe"),
		filepath.Join(os.Getenv("PROGRAMFILES"), "Android", "platform-tools", "adb.exe"),
	}
	for _, c := range cands {
		if c == "" {
			continue
		}
		if _, err := os.Stat(c); err == nil {
			return c
		}
	}
	return ""
}

func runCmd(bin string, args ...string) (string, error) {
	cmd := exec.Command(bin, args...)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	out, err := cmd.CombinedOutput()
	return string(out), err
}

func openLogFolder() {
	dir, err := os.UserConfigDir()
	if err != nil {
		return
	}
	dir = filepath.Join(dir, "VRMobileBridge")
	cmd := exec.Command("explorer.exe", dir)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	_ = cmd.Start()
}

func messageBox(text, title string) {
	procMessageBoxW.Call(0,
		uintptr(unsafe.Pointer(utf16ptr(text))),
		uintptr(unsafe.Pointer(utf16ptr(title))), 0x40)
}
