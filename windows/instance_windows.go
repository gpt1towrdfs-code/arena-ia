//go:build windows

// Instância única: abrir o .exe duas vezes não pode virar "porta 8765 em uso".
// Se já existe uma janela do app, o segundo processo apenas traz ela para a
// frente e sai.
package main

import (
	"syscall"
	"unsafe"
)

var (
	procCreateMutexW    = kernel32.NewProc("CreateMutexW")
	procFindWindowW     = user32.NewProc("FindWindowW")
	procIsIconic        = user32.NewProc("IsIconic")
	procShowWindowAsync = user32.NewProc("ShowWindowAsync")
)

const (
	errAlreadyExists = 183
	mutexName        = "Local\\VRMobileBridgePC"

	swRestore = 9
)

var (
	instanceMutex uintptr
	windowClass   = "VRMobileBridgeWnd"
)

// claimSingleInstance devolve true quando este é o único processo do app.
// Se já houver outro aberto, tenta trazer a janela dele para a frente.
func claimSingleInstance() bool {
	h, _, err := procCreateMutexW.Call(0, 0, uintptr(unsafe.Pointer(utf16ptr(mutexName))))
	if h == 0 {
		// não deu para criar o mutex: não bloqueia o usuário
		return true
	}
	sysErr, _ := err.(syscall.Errno)
	if sysErr == errAlreadyExists {
		if hwnd := findExistingWindow(); hwnd != 0 {
			if icon, _, _ := procIsIconic.Call(hwnd); icon != 0 {
				procShowWindowAsync.Call(hwnd, swRestore)
			}
			procSetForegroundWindow.Call(hwnd)
		}
		return false
	}
	instanceMutex = h
	return true
}

// findExistingWindow procura a janela do app já em execução.
func findExistingWindow() uintptr {
	if h, _, _ := procFindWindowW.Call(
		uintptr(unsafe.Pointer(utf16ptr(windowClass))), 0); h != 0 {
		return h
	}
	// reserva: procura pelo título (caso a classe mude em versões futuras)
	return 0
}

// releaseInstance solta o mutex no encerramento.
func releaseInstance() {
	if instanceMutex != 0 {
		procReleaseMutex.Call(instanceMutex)
		procCloseHandle.Call(instanceMutex)
		instanceMutex = 0
	}
}

var (
	procReleaseMutex = kernel32.NewProc("ReleaseMutex")
	procCloseHandle  = kernel32.NewProc("CloseHandle")
)
