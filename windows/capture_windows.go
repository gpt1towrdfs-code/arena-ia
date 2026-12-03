//go:build windows

// Captura de tela via GDI (BitBlt + GetDIBits), sem dependências externas.
// Funciona em qualquer Windows 8+ com desktop ativo; não hooks em jogos
// exclusivos (para isso seria necessário DXGI Desktop Duplication).
package main

import (
	"image"
	"syscall"
	"unsafe"
)

var (
	user32 = syscall.NewLazyDLL("user32.dll")
	gdi32  = syscall.NewLazyDLL("gdi32.dll")

	procGetDC               = user32.NewProc("GetDC")
	procReleaseDC           = user32.NewProc("ReleaseDC")
	procGetSystemMetrics    = user32.NewProc("GetSystemMetrics")
	procSetProcessDPIAware  = user32.NewProc("SetProcessDPIAware")
	procCreateCompatibleDC  = gdi32.NewProc("CreateCompatibleDC")
	procCreateCompatibleBmp = gdi32.NewProc("CreateCompatibleBitmap")
	procSelectObject        = gdi32.NewProc("SelectObject")
	procBitBlt              = gdi32.NewProc("BitBlt")
	procDeleteObject        = gdi32.NewProc("DeleteObject")
	procDeleteDC            = gdi32.NewProc("DeleteDC")
	procGetDIBits           = gdi32.NewProc("GetDIBits")
)

const (
	smCXScreen = 0
	smCYScreen = 1

	biRGB      = 0
	dibRGBCols = 0

	srcCopy      = 0x00CC0020
	capBits      = 0x40000000
)

type bitmapInfoHeader struct {
	biSize          uint32
	biWidth         int32
	biHeight        int32
	biPlanes        uint16
	biBitCount      uint16
	biCompression   uint32
	biSizeImage     uint32
	biXPelsPerMeter int32
	biYPelsPerMeter int32
	biClrUsed       uint32
	biClrImportant  uint32
}

// Capturer mantém os handles GDI vivos entre frames (evita alocar por frame).
type Capturer struct {
	hdcScreen uintptr
	hdcMem    uintptr
	hBitmap   uintptr
	oldObj    uintptr

	width  int
	height int
	buf    []byte
	bi     bitmapInfoHeader
	img    *image.RGBA
	// frame RGB final pronto para JPEG (possivelmente reduzido)
	out *image.RGBA
}

func enableDPIAware() {
	// Evita captura em resolução "esticada" em telas com escala > 100%.
	_ = procSetProcessDPIAware.Find()
	if err := procSetProcessDPIAware.Find(); err == nil {
		procSetProcessDPIAware.Call()
	}
}

func NewCapturer() (*Capturer, error) {
	enableDPIAware()

	c := &Capturer{}
	c.hdcScreen, _, _ = procGetDC.Call(0)
	if c.hdcScreen == 0 {
		return nil, syscall.GetLastError()
	}
	c.hdcMem, _, _ = procCreateCompatibleDC.Call(c.hdcScreen)
	if c.hdcMem == 0 {
		return nil, syscall.GetLastError()
	}

	w, _, _ := procGetSystemMetrics.Call(smCXScreen)
	h, _, _ := procGetSystemMetrics.Call(smCYScreen)
	if w == 0 || h == 0 {
		return nil, syscall.GetLastError()
	}
	c.width, c.height = int(w), int(h)

	c.hBitmap, _, _ = procCreateCompatibleBmp.Call(c.hdcScreen, w, h)
	if c.hBitmap == 0 {
		return nil, syscall.GetLastError()
	}
	c.oldObj, _, _ = procSelectObject.Call(c.hdcMem, c.hBitmap)

	c.bi = bitmapInfoHeader{
		biSize:        uint32(unsafe.Sizeof(bitmapInfoHeader{})),
		biWidth:       int32(c.width),
		biHeight:      -int32(c.height), // negativo = top-down
		biPlanes:      1,
		biBitCount:    32,
		biCompression: biRGB,
	}
	c.buf = make([]byte, c.width*c.height*4)
	c.img = &image.RGBA{Pix: c.buf, Stride: c.width * 4, Rect: image.Rect(0, 0, c.width, c.height)}
	return c, nil
}

func (c *Capturer) Size() (int, int) { return c.width, c.height }

// Grab captura um frame e devolve a imagem em RGB (buffer reutilizado).
func (c *Capturer) Grab() *image.RGBA {
	procBitBlt.Call(c.hdcMem, 0, 0, uintptr(c.width), uintptr(c.height),
		c.hdcScreen, 0, 0, srcCopy)

	procGetDIBits.Call(c.hdcMem, c.hBitmap, 0, uintptr(c.height),
		uintptr(unsafe.Pointer(&c.buf[0])),
		uintptr(unsafe.Pointer(&c.bi)), dibRGBCols)

	// GDI entrega BGRA: troca B<->R no lugar (A fica 255).
	p := c.buf
	for i := 0; i+3 < len(p); i += 4 {
		p[i], p[i+2] = p[i+2], p[i]
		p[i+3] = 255
	}
	return c.img
}

func (c *Capturer) Close() {
	if c.oldObj != 0 {
		procSelectObject.Call(c.hdcMem, c.oldObj)
	}
	if c.hBitmap != 0 {
		procDeleteObject.Call(c.hBitmap)
	}
	if c.hdcMem != 0 {
		procDeleteDC.Call(c.hdcMem)
	}
	if c.hdcScreen != 0 {
		procReleaseDC.Call(0, c.hdcScreen)
	}
}

// Downscale reduz a imagem por vizinho-mais-próximo (rápido, sem dependências).
// targetW <= 0 mantém o tamanho original.
func Downscale(src *image.RGBA, targetW int) *image.RGBA {
	sw := src.Rect.Dx()
	sh := src.Rect.Dy()
	if targetW <= 0 || targetW >= sw {
		return src
	}
	dw := targetW
	dh := sh * dw / sw
	if dh < 2 {
		dh = 2
	}
	dst := image.NewRGBA(image.Rect(0, 0, dw, dh))
	// passo em ponto fixo para evitar float na busca
	xStep := (sw << 16) / dw
	yStep := (sh << 16) / dh
	for y := 0; y < dh; y++ {
		sy := (y * yStep) >> 16
		srcRow := sy * src.Stride
		dstRow := y * dst.Stride
		x := 0
		for dx := 0; dx < dw; dx++ {
			si := srcRow + ((x >> 16) * 4)
			di := dstRow + dx*4
			dst.Pix[di] = src.Pix[si]
			dst.Pix[di+1] = src.Pix[si+1]
			dst.Pix[di+2] = src.Pix[si+2]
			dst.Pix[di+3] = src.Pix[si+3]
			x += xStep
		}
	}
	return dst
}
