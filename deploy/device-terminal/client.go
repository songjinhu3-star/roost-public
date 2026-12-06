//go:build js && wasm

// This client runs in the user's browser. The relay carries SSH protocol bytes only.
package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"syscall/js"
	"time"

	"github.com/coder/websocket"
	"golang.org/x/crypto/ssh"
)

func callback(name string, value any) { js.Global().Call(name, value) }

type terminalOutput struct{}

func (terminalOutput) Write(p []byte) (int, error) {
	b := js.Global().Get("Uint8Array").New(len(p))
	js.CopyBytesToJS(b, p)
	callback("writeTerminal", b)
	return len(p), nil
}

type resize struct{ cols, rows int }
type controls struct {
	input chan string
	size  chan resize
	stop  context.CancelFunc
}

var active *controls

func connect(ctx context.Context, keys, password []byte, private, pins js.Value, c *controls, cols, rows int) error {
	defer clear(keys)
	defer clear(password)
	var signer ssh.Signer
	var err error
	if private.Truthy() {
		signer, err = storedSigner(keys, private)
	} else {
		signer, err = ssh.ParsePrivateKey(keys)
	}
	var encrypted *ssh.PassphraseMissingError
	if errors.As(err, &encrypted) {
		if len(password) == 0 {
			return errors.New("이 키의 암호를 입력해 주세요.")
		}
		signer, err = ssh.ParsePrivateKeyWithPassphrase(keys, password)
	}
	if err != nil {
		return errors.New("SSH 개인 키 형식이나 키 암호를 확인해 주세요.")
	}
	clear(keys)
	clear(password)
	location := js.Global().Get("location")
	dial, cancel := context.WithTimeout(ctx, 15*time.Second)
	ws, _, err := websocket.Dial(dial, "wss://"+location.Get("host").String()+"/ssh-stream", nil)
	cancel()
	if err != nil {
		return errors.New("Tailscale 터미널 중계기에 연결하지 못했어요.")
	}
	defer ws.CloseNow()
	transport := websocket.NetConn(ctx, ws, websocket.MessageBinary)
	defer transport.Close()
	config := &ssh.ClientConfig{
		User: js.Global().Get("deviceTerminalConfig").Get("sshUser").String(), Auth: []ssh.AuthMethod{ssh.PublicKeys(signer)},
		HostKeyCallback: func(_ string, _ net.Addr, key ssh.PublicKey) error {
			for i := 0; i < pins.Length(); i++ {
				if pins.Index(i).String() == ssh.FingerprintSHA256(key) {
					return nil
				}
			}
			return errors.New("서버 SSH 호스트 키가 설치 시 확인한 값과 다릅니다.")
		},
	}
	callback("showStatus", "Windows SSH 인증 중…")
	handshakeTimeout := time.AfterFunc(20*time.Second, func() { transport.Close() })
	conn, chans, requests, err := ssh.NewClientConn(transport, "lecture-windows:22", config)
	handshakeTimeout.Stop()
	if err != nil {
		return fmt.Errorf("Windows SSH 인증 실패: %w", err)
	}
	client := ssh.NewClient(conn, chans, requests)
	defer client.Close()
	session, err := client.NewSession()
	if err != nil {
		return err
	}
	defer session.Close()
	session.Stdout = terminalOutput{}
	session.Stderr = terminalOutput{}
	stdin, err := session.StdinPipe()
	if err != nil {
		return err
	}
	if err = session.RequestPty("xterm-256color", rows, cols, ssh.TerminalModes{}); err != nil {
		return err
	}
	if err = session.Start("powershell.exe -NoLogo -NoExit"); err != nil {
		return err
	}
	callback("sessionOpened", true)
	go func() {
		for {
			select {
			case text := <-c.input:
				if _, err := io.WriteString(stdin, text); err != nil {
					c.stop()
					return
				}
			case size := <-c.size:
				session.WindowChange(size.rows, size.cols)
			case <-ctx.Done():
				return
			}
		}
	}()
	return session.Wait()
}

func main() {
	api := js.Global()
	api.Set("openDeviceSession", js.FuncOf(func(_ js.Value, args []js.Value) any {
		if active != nil || (len(args) != 5 && len(args) != 6) {
			return nil
		}
		p := make([]byte, args[0].Length())
		js.CopyBytesToGo(p, args[0])
		private := js.Undefined()
		if len(args) == 6 {
			private = args[5]
		}
		pass := []byte(args[1].String())
		pins := args[2]
		cols, rows := args[3].Int(), args[4].Int()
		ctx, stop := context.WithCancel(context.Background())
		c := &controls{make(chan string, 128), make(chan resize, 1), stop}
		active = c
		go func() {
			err := connect(ctx, p, pass, private, pins, c, cols, rows)
			cancelled := ctx.Err() != nil
			stop()
			active = nil
			msg := "세션이 종료됐어요."
			if err != nil && !cancelled {
				msg = err.Error()
			}
			callback("sessionClosed", msg)
		}()
		return nil
	}))
	api.Set("sendDeviceInput", js.FuncOf(func(_ js.Value, args []js.Value) any {
		if active != nil {
			select {
			case active.input <- args[0].String():
			default:
				active.stop()
			}
		}
		return nil
	}))
	api.Set("resizeDeviceSession", js.FuncOf(func(_ js.Value, args []js.Value) any {
		if active != nil {
			select {
			case <-active.size:
			default:
			}
			active.size <- resize{args[0].Int(), args[1].Int()}
		}
		return nil
	}))
	api.Set("disconnectDevice", js.FuncOf(func(_ js.Value, _ []js.Value) any {
		if active != nil {
			active.stop()
		}
		return nil
	}))
	api.Call("deviceClientReady")
	select {}
}
