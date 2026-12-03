//go:build windows

// Injeção de entrada no Windows para o modo "cabeça controla o PC".
// Usa mouse_event (compatível com Windows XP -> 11) e não requer driver.
package main

import (
	"unsafe"
)

var (
	procMouseEvent = user32.NewProc("mouse_event")
	procGetCursor  = user32.NewProc("GetCursorPos")

	procKeybdEvent = user32.NewProc("keybd_event")
)

const (
	mouseEventMove      = 0x0001
	mouseEventLeftDown  = 0x0002
	mouseEventLeftUp    = 0x0004
	mouseEventRightDown = 0x0008
	mouseEventRightUp   = 0x0010
	mouseEventWheel     = 0x0800
	keyEventKeyUp       = 0x0002
	vkEscape            = 0x1B
)

type point struct {
	X, Y int32
}

// MoveMouse move o cursor em pixels relativos.
func MoveMouse(dx, dy int32) {
	if dx == 0 && dy == 0 {
		return
	}
	procMouseEvent.Call(mouseEventMove, uintptr(dx), uintptr(dy), 0, 0)
}

func ClickLeft() {
	procMouseEvent.Call(mouseEventLeftDown, 0, 0, 0, 0)
	procMouseEvent.Call(mouseEventLeftUp, 0, 0, 0, 0)
}

func LeftDown() { procMouseEvent.Call(mouseEventLeftDown, 0, 0, 0, 0) }
func LeftUp()   { procMouseEvent.Call(mouseEventLeftUp, 0, 0, 0, 0) }

func Scroll(n int32) {
	// cada "clique" de roda = 120 unidades
	procMouseEvent.Call(mouseEventWheel, 0, 0, uintptr(n*120), 0)
}

// PressEscape serve como atalho de "abortar" vindo do celular.
func PressEscape() {
	procKeybdEvent.Call(vkEscape, 0, 0, 0)
	procKeybdEvent.Call(vkEscape, 0, keyEventKeyUp, 0)
}

// CursorPos devolve a posição atual do cursor (para debug/telemetria).
func CursorPos() (int32, int32) {
	var p point
	procGetCursor.Call(uintptr(unsafe.Pointer(&p)))
	return p.X, p.Y
}
