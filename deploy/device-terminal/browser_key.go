//go:build js && wasm

package main

import (
	"crypto/ed25519"
	"errors"
	"io"
	"syscall/js"

	"golang.org/x/crypto/ssh"
)

// The browser holds the non-extractable private key. Only the SSH signature
// crosses the WebCrypto boundary.
type browserSigner struct {
	public  ssh.PublicKey
	private js.Value
}

func (s *browserSigner) PublicKey() ssh.PublicKey { return s.public }
func (s *browserSigner) Sign(_ io.Reader, payload []byte) (*ssh.Signature, error) {
	b := js.Global().Get("Uint8Array").New(len(payload))
	js.CopyBytesToJS(b, payload)
	ready := make(chan []byte, 1)
	success := js.FuncOf(func(_ js.Value, args []js.Value) any {
		bytes := js.Global().Get("Uint8Array").New(args[0])
		signature := make([]byte, bytes.Length())
		js.CopyBytesToGo(signature, bytes)
		ready <- signature
		return nil
	})
	failure := js.FuncOf(func(_ js.Value, _ []js.Value) any { ready <- nil; return nil })
	defer success.Release()
	defer failure.Release()
	js.Global().Get("crypto").Get("subtle").Call("sign", "Ed25519", s.private, b).Call("then", success, failure)
	signature := <-ready
	if len(signature) != ed25519.SignatureSize {
		return nil, errors.New("이 브라우저의 기기 키로 서명할 수 없어요.")
	}
	return &ssh.Signature{Format: ssh.KeyAlgoED25519, Blob: signature}, nil
}
func storedSigner(raw []byte, private js.Value) (ssh.Signer, error) {
	if len(raw) != ed25519.PublicKeySize {
		return nil, errors.New("기기 공개 키가 올바르지 않아요.")
	}
	pk, err := ssh.NewPublicKey(ed25519.PublicKey(raw))
	if err != nil {
		return nil, err
	}
	return &browserSigner{public: pk, private: private}, nil
}
